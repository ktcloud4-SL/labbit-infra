#!/usr/bin/env python3
"""Prepare pinned GitOps + optional read-only Argo/Kubernetes inputs, always HOLD.

No sync/apply/exec, Secret read, kubeconfig update or Lambda deployment.
This is input preparation, not a DELIVERY_CONFIG runtime adapter/attestation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws/lambda"))
from dr_precheck import contract as c
from dr_precheck.delivery_adapter import context, INPUT_SCHEMA

ROLES = ("backend", "web")
REPO_URLS = ("git@github.com:ktcloud4-SL/labbit-gitops.git", "https://github.com/ktcloud4-SL/labbit-gitops.git")
LIMIT = 1024 * 1024


def bounded(command, *, cwd=None):
    with tempfile.TemporaryFile() as output:
        result = subprocess.run(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=output,
                                stderr=subprocess.DEVNULL, timeout=25, check=False)
        output.seek(0); raw = output.read(LIMIT + 1)
    if result.returncode != 0 or len(raw) > LIMIT:
        raise RuntimeError("READ_FAILED_OR_TOO_LARGE")
    return raw


def scalar(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_./:@-]{1,300}", value) else None


def references(spec):
    """Reference names only; never Secret values or container env."""
    names = [x.get("name") for x in spec.get("imagePullSecrets", []) if isinstance(x, dict)]
    for volume in spec.get("volumes", []):
        if not isinstance(volume, dict):continue
        names += [volume.get("secret", {}).get("secretName"),
                  volume.get("csi", {}).get("volumeAttributes", {}).get("secretProviderClass")]
    return sorted({x for x in names if scalar(x)})


def prepare(repo, request, *, reader=None, clock=c.utcnow):
    if (not isinstance(request, dict) or set(request) != {"run_id", "target", "plan_ref"}
            or not c.valid_run_id(request.get("run_id")) or not c.valid_target(request.get("target"))
            or not isinstance(request.get("plan_ref"), str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", request["plan_ref"]) is None):
        raise ValueError("INVALID_DELIVERY_REQUEST")
    target = request["target"]; commit = target["gitops_revision"]
    expected = {}; sources = {}; specs = {}
    for role in ROLES:
        files = {}
        for path in (f"environments/aws-osaka/apps/{role}-values.yaml", f"apps/aws-osaka/{role}.yaml"):
            raw = bounded(["git", "show", f"{commit}:{path}"], cwd=repo)
            files[path] = yaml.safe_load(raw); sources[path] = hashlib.sha256(raw).hexdigest()
        values, app = files.values()
        source = app["spec"]["source"]
        if (app["metadata"]["name"] != role or app["metadata"]["namespace"] != "argocd"
                or app["spec"]["destination"] != {"server": "https://kubernetes.default.svc", "namespace": "labbit"}
                or source.get("repoURL") not in REPO_URLS or source.get("path") != "charts/common-app"
                or source.get("helm", {}).get("valueFiles") != [f"../../environments/aws-osaka/apps/{role}-values.yaml"]
                or set(source.get("helm", {})) - {"releaseName", "valueFiles"}
                or source.get("helm", {}).get("releaseName", role) != role):
            raise ValueError("UNSUPPORTED_GITOPS_APPLICATION_PROFILE")
        image = values.get("image", {}); replicas = values.get("replicaCount")
        tag = image.get("tag"); repository = image.get("repository")
        if (not isinstance(tag, str) or not re.fullmatch(r"sha-[a-f0-9]{7,40}", tag)
                or not scalar(repository) or type(replicas) is not int or replicas < 0
                or (target["stage"] == "prepared" and replicas != 0)
                or (target["stage"] == "active" and replicas < 1)
                or values.get("nameOverride") not in (None, "", role)):
            raise ValueError("GITOPS_PROFILE_REQUIRES_EXPLICIT_PLAN")
        mounts = values.get("secretFileMounts", [])
        refs = references({"imagePullSecrets": values.get("imagePullSecrets", []),
                           "volumes": [{"secret": {"secretName": x.get("secretName")}, "csi": x.get("csi", {})} for x in mounts]})
        expected[role] = {"image_tag": tag, "image_repository": repository, "replicas": replicas, "secret_refs": refs}
        specs[role] = source
    plan = {"account_id": target["account_id"], "region": target["region"], "gitops_revision": commit,
            "stage": target["stage"], "workloads": expected}
    observations = {"gitops": {"revision": commit}, "apps": {}}
    queries = []
    for role in ROLES:
        objects = {}
        for resource, namespace, name in (("applications.argoproj.io", "argocd", role), ("deployment", "labbit", role),
                                           ("pods", "labbit", f"app.kubernetes.io/instance={role}")):
            entry = {"resource": resource, "namespace": namespace, "name_or_selector": name,
                     "observed_at_utc": None, "query_state": "NOT_QUERIED", "reason_code": "LIVE_READ_NOT_REQUESTED"}
            if reader is not None:
                try:
                    obj = reader(resource, namespace, name)
                    if not isinstance(obj, dict):raise ValueError()
                    if resource != "pods" and (obj.get("metadata", {}).get("name") != name
                                                or obj.get("metadata", {}).get("namespace") != namespace):raise ValueError()
                    objects[resource] = obj
                    entry.update(observed_at_utc=c.stamp(clock()), query_state="OBSERVED", reason_code="QUERY_SUCCEEDED")
                except Exception:
                    entry.update(query_state="QUERY_FAILED", reason_code="LIVE_READ_FAILED")
            queries.append(entry)
        app = objects.get("applications.argoproj.io", {})
        deployment = objects.get("deployment", {})
        if not app and not deployment:continue
        observed = {}
        if app:
            actual_source = app.get("spec", {}).get("source", {})
            status = app.get("status", {})
            observed.update(revision=scalar(status.get("sync", {}).get("revision")),
                            sync_status=scalar(status.get("sync", {}).get("status")),
                            health_status=scalar(status.get("health", {}).get("status")),
                            source_matches_pinned=actual_source == specs[role])
        if deployment:
            metadata = deployment.get("metadata", {}); status = deployment.get("status", {})
            spec = deployment.get("spec", {}); podspec = spec.get("template", {}).get("spec", {})
            containers = [x for x in podspec.get("containers", []) if x.get("name") == "common-app"]
            if len(containers) == 1:
                image = scalar(containers[0].get("image"))
                if image and ":" in image:observed.update(image_tag=image.rsplit(":", 1)[1], image_repository=image.rsplit(":", 1)[0])
            observed.update(spec_replicas=spec.get("replicas") if type(spec.get("replicas")) is int else None,
                            ready_replicas=status.get("readyReplicas", 0) if type(status.get("observedGeneration")) is int
                                and type(metadata.get("generation")) is int and status["observedGeneration"] >= metadata["generation"] else None,
                            secret_refs=references(podspec), secret_mount_verified=False)
        pods = objects.get("pods", {}).get("items", [])
        digests = []
        for pod in pods if isinstance(pods, list) else []:
            if pod.get("metadata", {}).get("namespace") != "labbit":continue
            for container in pod.get("status", {}).get("containerStatuses", []):
                image_id = container.get("imageID", "")
                if container.get("name") == "common-app" and isinstance(image_id, str):
                    match = re.fullmatch(r"(?:docker-pullable://)?" + re.escape(expected[role]["image_repository"]) + r"@(sha256:[a-f0-9]{64})", image_id)
                    if match:digests.append(match.group(1))
        observed["running_image_digests"] = sorted(set(digests))
        observations["apps"][role] = observed
    return {**request, "schema_version": INPUT_SCHEMA, "requested_context": context(target),
            "delivery_plan": plan, "observations": observations, "queries": queries, "git_source_sha256": sources,
            "collected_at_utc": c.stamp(clock()), "execution_gate": "HOLD", "recovery_authorized": False,
            "runtime_adapter_connected": False, "secret_mount_verified": False}


def kubectl_reader(executable, target):
    context = f"arn:aws:eks:ap-northeast-3:{target['account_id']}:cluster/{target['eks_cluster_name']}"
    def read(resource, namespace, name):
        args = [str(executable), "--context", context, "--request-timeout=15s", "-n", namespace, "get", resource]
        args += ["-l", name] if resource == "pods" else [name]
        return json.loads(bounded(args + ["-o", "json"]))
    return read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True); parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True); parser.add_argument("--kubectl", type=Path)
    args = parser.parse_args()
    try:
        if args.request.stat().st_size > c.MAX_BYTES:raise ValueError()
        request = json.loads(args.request.read_bytes())
        destination = args.output.resolve()
        if not destination.is_relative_to((ROOT / ".local").resolve()):raise ValueError()
        reader = kubectl_reader(args.kubectl, request["target"]) if args.kubectl else None
        result = prepare(args.repo, request, reader=reader)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as output:output.write(c.encoded(result))
        print(json.dumps({"execution_gate": "HOLD", "runtime_adapter_connected": False}))
        return 0
    except Exception:
        print("DELIVERY_INPUT_PREPARATION_FAILED", file=sys.stderr); return 2


if __name__ == "__main__":raise SystemExit(main())
