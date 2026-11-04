"""Generate separate, manual EKS Migration/seed/verify Jobs. Never applies them."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import ssl
import uuid

import osaka_dr_ledger as ledger
import dr_product_baseline as product


SEED_SCRIPT = '''#!/bin/sh
set -eu
umask 077
export PGSERVICEFILE=/private/pg_service.conf PGPASSFILE=/private/pgpass
set +e
psql -X -qAt -w 'service=lbt57' \\
  -v "expected_host=$EXPECTED_HOST" -v "expected_database=$EXPECTED_DATABASE" \\
  -v "expected_user=$EXPECTED_USER" -v "confirmed_app_revision=$APP_REVISION" \\
  -v "confirm=$SQL_CONFIRMATION" -f "/config/$SQL_FILE" \\
  > /evidence/private-raw.txt 2>/dev/null
result=$?
set -e
if [ "$result" -ne 0 ]; then
  printf '{"status":"FAILED_OR_UNKNOWN","automatic_retry":false}\\n'
  exit "$result"
fi
# Export only our canonical synthetic snapshot; set_config also emits private target metadata.
awk '/^\\{"kind" *: *"PERSISTED_FIXTURE_READBACK",/ { print; count++ }
     END { exit count == 1 ? 0 : 1 }' /evidence/private-raw.txt > /evidence/readback.jsonl
cat /evidence/readback.jsonl
printf '{"status":"SQL_AND_READBACK_SUCCEEDED","evidence":"filtered_job_log"}\\n'
'''
MIGRATE_SCRIPT = '''#!/bin/sh
set -eu
set +e
/app/labbit-migrate up >/dev/null 2>&1
result=$?
set -e
printf '{"migration_exit":%s,"automatic_retry":false}\\n' "$result"
exit "$result"
'''


def pinned(image, prefix):
    if not re.fullmatch(re.escape(prefix) + r"@sha256:[0-9a-f]{64}", image):
        raise ValueError("An immutable image from the reviewed repository/tag is required")
    return image


def generate(fixture_dir, output, expected_host, ca_path, python_image, postgres_image,
             product_baseline=product.DEFAULT_BASELINE):
    folder, output = Path(fixture_dir), Path(output)
    document = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    ledger.validate_fixture(document)
    candidate, baseline_sha = product.load(product_baseline)
    product.match(candidate, document["app_revision"], document.get("backend_digest"), document["migrations"])
    if document.get("product_baseline_sha256") != baseline_sha:
        raise ValueError("Regenerate the fixture using the reviewed product candidate bytes")
    backend = pinned(document.get("backend_digest") or "", "ghcr.io/ktcloud4-sl/backend")
    python_image = pinned(python_image, "docker.io/library/python:3.12-alpine")
    postgres_image = pinned(postgres_image, "docker.io/library/postgres:16-alpine")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.ap-northeast-2\.rds\.amazonaws\.com", expected_host):
        raise ValueError("Use the actual, directly verified Seoul RDS hostname")
    ca = Path(ca_path)
    ssl.create_default_context(cafile=str(ca))
    ca_text = ca.read_text(encoding="ascii")
    scripts = {}
    for action in ("seed", "verify"):
        name = action + ".sql"
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != document["sql_sha256"][name]:
            raise ValueError("Fixture SQL bytes differ from the source manifest")
        # Also bind the manifest to the canonical SQL producer, not a self-consistent arbitrary script.
        producer_document = {key: value for key, value in document.items() if key != "sql_sha256"}
        if data != ledger.synthetic.sql_package(producer_document, action).encode("utf-8"):
            raise ValueError("Fixture SQL is not this generator's canonical output")
        scripts[name] = data.decode("utf-8")
    stem = "dr57-" + uuid.UUID(document["run_id"]).hex
    config_name = stem + "-config"
    scripts.update({"prepare.py": Path(__file__).with_name("prepare_eks_db_connection.py").read_text(encoding="utf-8"),
                    "sql.sh": SEED_SCRIPT, "migrate.sh": MIGRATE_SCRIPT, "global-bundle.pem": ca_text})
    config = {"apiVersion": "v1", "kind": "ConfigMap", "immutable": True,
              "metadata": {"name": config_name, "namespace": "labbit"}, "data": scripts}
    if len(json.dumps(config).encode("utf-8")) > 900_000:
        raise ValueError("Job ConfigMap exceeds the reviewed safe size")
    common_env = [{"name": name, "value": value} for name, value in {
        "EXPECTED_HOST": expected_host, "EXPECTED_DATABASE": "labbit_db", "EXPECTED_USER": "labbit_user",
        "APP_REVISION": document["app_revision"]}.items()]
    secure = {"runAsNonRoot": True, "runAsUser": 100, "runAsGroup": 101,
              "allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True,
              "capabilities": {"drop": ["ALL"]}, "seccompProfile": {"type": "RuntimeDefault"}}
    config_mount = {"name": "config", "mountPath": "/config", "readOnly": True}
    private_mount = {"name": "private", "mountPath": "/private"}
    evidence_mount = {"name": "evidence", "mountPath": "/evidence"}
    jobs = {}
    for action in ("migration", "seed", "verify"):
        init = {"name": "connection", "image": python_image, "imagePullPolicy": "IfNotPresent",
                "command": ["python", "-B", "/config/prepare.py", "--dsn-file", "/csi/db-dsn",
                            "--output", "/private", "--ca", "/config/global-bundle.pem",
                            "--host", expected_host, "--database", "labbit_db", "--user", "labbit_user"],
                "securityContext": secure,
                "resources": {"requests": {"cpu": "50m", "memory": "64Mi"},
                              "limits": {"cpu": "250m", "memory": "128Mi"}},
                "volumeMounts": [config_mount, private_mount,
                                 {"name": "csi", "mountPath": "/csi", "readOnly": True}]}
        main = {"name": action, "image": backend if action == "migration" else postgres_image,
                "imagePullPolicy": "IfNotPresent", "securityContext": secure,
                "command": ["/bin/sh", "/config/migrate.sh" if action == "migration" else "/config/sql.sh"],
                "env": common_env + ([{"name": "LABBIT_ENVIRONMENT", "value": "production"},
                                      {"name": "LABBIT_DATABASE_DSN_FILE", "value": "/private/migration-dsn"}]
                                     if action == "migration" else [
                                         {"name": "SQL_FILE", "value": action + ".sql"},
                                         {"name": "SQL_CONFIRMATION", "value": "LBT57_SYNTHETIC_" + action.upper()}]),
                "resources": {"requests": {"cpu": "100m", "memory": "128Mi"},
                              "limits": {"cpu": "500m", "memory": "256Mi"}},
                "volumeMounts": [config_mount, {**private_mount, "readOnly": True}, evidence_mount]}
        spec = {"serviceAccountName": "backend", "automountServiceAccountToken": False,
                "restartPolicy": "Never", "nodeSelector": {"labbit.io/node-role": "service"},
                "securityContext": {"runAsNonRoot": True, "fsGroup": 101,
                                    "seccompProfile": {"type": "RuntimeDefault"}},
                "imagePullSecrets": [{"name": "ghcr-secret"}], "initContainers": [init], "containers": [main],
                "volumes": [{"name": "config", "configMap": {"name": config_name}},
                            {"name": "private", "emptyDir": {"medium": "Memory", "sizeLimit": "8Mi"}},
                            {"name": "evidence", "emptyDir": {"sizeLimit": "8Mi"}},
                            {"name": "csi", "csi": {"driver": "secrets-store.csi.k8s.io", "readOnly": True,
                             "volumeAttributes": {"secretProviderClass": "labbit-db-secret-provider"}}}]}
        jobs[action] = {"apiVersion": "batch/v1", "kind": "Job",
            "metadata": {"name": stem + "-" + action, "namespace": "labbit",
                         "annotations": {"labbit.io/app-revision": document["app_revision"],
                                         "labbit.io/run-id": document["run_id"],
                                         "labbit.io/product-baseline-sha256": baseline_sha}},
            "spec": {"backoffLimit": 0, "parallelism": 1, "completions": 1, "activeDeadlineSeconds": 600,
                     "template": {"metadata": {"labels": {"app.kubernetes.io/name": "dr-db-job",
                                                            "labbit.io/run-id": document["run_id"]},
                                               "annotations": {"sidecar.istio.io/inject": "false"}}, "spec": spec}}}
    record = {"run_id": document["run_id"], "app_revision": document["app_revision"], "backend_digest": backend,
              "product_baseline_sha256": baseline_sha, "baseline_status": candidate["status"],
              "migrations": candidate["migrations"], "migration_command": candidate["migration_command"],
              "python_image": python_image, "postgres_image": postgres_image,
              "ca_sha256": hashlib.sha256(ca.read_bytes()).hexdigest(),
              "expected_host": expected_host, "execution_authorized": False,
              "database_contacted": False, "actual_cluster_verified": False,
              "order": ["ConfigMap", "migration Job -> Complete", "seed Job -> readback export", "verify Job if required"],
              "warning": "Do not bulk apply this directory; no Job recreation/retry after UNKNOWN. Not a fencing admin path."}
    payloads = {"00-config.json": config, "10-migration-job.json": jobs["migration"],
                "20-seed-job.json": jobs["seed"], "30-verify-job.json": jobs["verify"], "package.json": record}
    output.mkdir(parents=True, exist_ok=False)
    for name, value in payloads.items():
        (output / name).write_text(json.dumps(value, ensure_ascii=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--expected-host", required=True)
    parser.add_argument("--rds-ca", required=True)
    parser.add_argument("--python-image", required=True)
    parser.add_argument("--postgres-image", required=True)
    parser.add_argument("--product-baseline", type=Path, default=product.DEFAULT_BASELINE)
    args = parser.parse_args()
    try:
        result = generate(args.fixture_dir, args.output, args.expected_host, args.rds_ca,
                          args.python_image, args.postgres_image, args.product_baseline)
    except (ValueError, KeyError, TypeError, OSError, ssl.SSLError):
        parser.exit(1, "Job preparation failed; no resources were applied.\n")
    print(json.dumps({key: result[key] for key in ("run_id", "database_contacted", "actual_cluster_verified")}))


if __name__ == "__main__":
    main()
