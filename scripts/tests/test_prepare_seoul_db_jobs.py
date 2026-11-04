import hashlib
import copy
import importlib.util
import json
import os
import shutil
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import prepare_seoul_db_jobs as jobs
import prepare_eks_db_connection as connection

HOST = "labbit-seoul-rds.fixture.ap-northeast-2.rds.amazonaws.com"
PYTHON = "docker.io/library/python:3.12-alpine@sha256:" + "b" * 64
POSTGRES = "docker.io/library/postgres:16-alpine@sha256:" + "c" * 64


class JobPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.fixture = self.folder / "fixture"
        self.fixture.mkdir()
        self.ca = self.folder / "ca.pem"
        self.ca.write_text("fixture CA; certificate parsing is mocked in these unit cases")
        self.document = jobs.ledger.synthetic.fixture(str(uuid.uuid4()), 3, "2026-11-05T00:00:00Z")
        self.document.update(app_revision="d" * 40,
                             migrations=[{"version": 1, "name": "000001_test.sql", "checksum": "e" * 64}],
                             backend_digest="ghcr.io/ktcloud4-sl/backend@sha256:" + "a" * 64,
                             baseline_status="CANDIDATE_REQUIRES_DEPLOYMENT_FREEZE")
        self.baseline = self.folder / "candidate.json"
        self.candidate = {key: self.document[key] for key in ("app_revision", "backend_digest", "migrations")}
        self.candidate.update(schema_version=1, status="CANDIDATE_REQUIRES_DEPLOYMENT_FREEZE",
                              execution_authorized=False, migration_command=["/app/labbit-migrate", "up"])
        self.baseline.write_text(json.dumps(self.candidate))
        self.document["product_baseline_sha256"] = hashlib.sha256(self.baseline.read_bytes()).hexdigest()
        self.write_fixture()

    def write_fixture(self):
        producer = {key: value for key, value in self.document.items() if key != "sql_sha256"}
        self.document["sql_sha256"] = {}
        for action in ("seed", "verify"):
            data = jobs.ledger.synthetic.sql_package(producer, action).encode()
            (self.fixture / (action + ".sql")).write_bytes(data)
            self.document["sql_sha256"][action + ".sql"] = hashlib.sha256(data).hexdigest()
        (self.fixture / "manifest.json").write_text(json.dumps(self.document))

    def generate(self, host=HOST, python_image=PYTHON, postgres_image=POSTGRES):
        with patch.object(ssl, "create_default_context"):
            return jobs.generate(self.fixture, self.folder / "output", host, self.ca, python_image, postgres_image,
                                 self.baseline)

    def test_separate_jobs_keep_runtime_secret_psa_and_manual_lifecycle(self):
        record = self.generate()
        self.assertFalse(record["database_contacted"])
        self.assertFalse(record["actual_cluster_verified"])
        self.assertEqual(record["migrations"], self.candidate["migrations"])
        self.assertEqual(record["migration_command"], ["/app/labbit-migrate", "up"])
        self.assertEqual(record["product_baseline_sha256"], self.document["product_baseline_sha256"])
        output = self.folder / "output"
        self.assertEqual(len(list(output.iterdir())), 5)
        for action, filename in (("migration", "10-migration-job.json"), ("seed", "20-seed-job.json"),
                                 ("verify", "30-verify-job.json")):
            job = json.loads((output / filename).read_text())
            self.assertEqual(job["spec"]["backoffLimit"], 0)
            self.assertNotIn("ttlSecondsAfterFinished", job["spec"])
            self.assertNotIn("argocd.argoproj.io/hook", job["metadata"]["annotations"])
            self.assertEqual(job["metadata"]["annotations"]["labbit.io/product-baseline-sha256"],
                             record["product_baseline_sha256"])
            pod = job["spec"]["template"]["spec"]
            self.assertEqual(pod["serviceAccountName"], "backend")
            self.assertFalse(pod["automountServiceAccountToken"])
            self.assertEqual(pod["restartPolicy"], "Never")
            self.assertEqual(pod["nodeSelector"], {"labbit.io/node-role": "service"})
            for container in pod["containers"] + pod["initContainers"]:
                self.assertTrue(container["securityContext"]["runAsNonRoot"])
                self.assertFalse(container["securityContext"]["allowPrivilegeEscalation"])
                self.assertTrue(container["securityContext"]["readOnlyRootFilesystem"])
                self.assertEqual(container["securityContext"]["capabilities"]["drop"], ["ALL"])
                self.assertIn("@sha256:", container["image"])
            csi = next(value for value in pod["volumes"] if value["name"] == "csi")
            self.assertEqual(csi["csi"]["volumeAttributes"]["secretProviderClass"], "labbit-db-secret-provider")
            private = next(value for value in pod["volumes"] if value["name"] == "private")
            self.assertEqual(private["emptyDir"]["medium"], "Memory")
        self.assertNotIn("postgresql://", (output / "00-config.json").read_text())
        with self.assertRaises(FileExistsError):
            self.generate()

    def test_missing_digest_mutable_images_and_wrong_region_rejected_before_output(self):
        for host, image in ((HOST, "python:latest"), ("127.0.0.1", PYTHON),
                            (HOST.replace("ap-northeast-2", "ap-northeast-3"), PYTHON),
                            (HOST + "\n", PYTHON)):
            with self.subTest(host=host, image=image), self.assertRaises(ValueError):
                self.generate(host=host, python_image=image)
            self.assertFalse((self.folder / "output").exists())
        self.document["backend_digest"] = None
        self.write_fixture()
        with self.assertRaises(ValueError):
            self.generate()

    def test_sql_mutation_is_rejected_even_if_hash_is_recomputed(self):
        data = b"SELECT 'arbitrary mutation must never be packaged';"
        (self.fixture / "seed.sql").write_bytes(data)
        self.document["sql_sha256"]["seed.sql"] = hashlib.sha256(data).hexdigest()
        (self.fixture / "manifest.json").write_text(json.dumps(self.document))
        with self.assertRaises(ValueError):
            self.generate()
        self.assertFalse((self.folder / "output").exists())

    def test_self_consistent_fixture_cannot_replace_independent_candidate(self):
        original = copy.deepcopy(self.document)
        variants = [
            {"app_revision": "f" * 40},
            {"backend_digest": "ghcr.io/ktcloud4-sl/backend@sha256:" + "f" * 64},
            {"migrations": [{"version": 1, "name": "000001_other.sql", "checksum": "e" * 64}]},
            {"migrations": [{"version": 1, "name": "000001_test.sql", "checksum": "f" * 64}]},
            {"migrations": original["migrations"] + [{"version": 2, "name": "000002_extra.sql", "checksum": "e" * 64}]},
            {"product_baseline_sha256": "f" * 64},
        ]
        for changes in variants:
            self.document = {**copy.deepcopy(original), **changes}
            self.write_fixture()  # Recompute valid canonical SQL + hashes: that alone must not suffice.
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.generate()
            self.assertFalse((self.folder / "output").exists())

    def test_default_candidate_rejects_generic_unbound_fixture(self):
        self.document.pop("product_baseline_sha256")
        self.write_fixture()
        with self.assertRaises(ValueError):
            jobs.generate(self.fixture, self.folder / "output", HOST, self.ca, PYTHON, POSTGRES)
        self.assertFalse((self.folder / "output").exists())

    def test_private_credentials_are_decoded_and_never_part_of_public_service(self):
        dsn = self.folder / "dsn"
        dsn.write_text(f"postgresql://labbit_user:pass%3Aword%5Cspecial@{HOST}:5432/labbit_db?sslmode=disable")
        private = self.folder / "private"
        with patch.object(ssl, "create_default_context"):
            connection.prepare(dsn, private, HOST, "labbit_db", "labbit_user", self.ca)
        service = (private / "pg_service.conf").read_text()
        self.assertIn("sslmode=verify-full", service)
        self.assertNotIn("pass", service)
        self.assertIn(r"pass\:word\\special", (private / "pgpass").read_text())
        self.assertIn("sslmode=verify-full", (private / "migration-dsn").read_text())
        with patch.object(ssl, "create_default_context"), self.assertRaises(FileExistsError):
            connection.prepare(dsn, private, HOST, "labbit_db", "labbit_user", self.ca)

    def test_wrong_target_multiline_and_injected_options_do_not_create_credentials(self):
        dsn = self.folder / "dsn"
        for value in (f"postgresql://wrong:pw@{HOST}/labbit_db", f"postgresql://labbit_user:pw@wrong/labbit_db",
                      f"postgresql://labbit_user:pw@{HOST}:15432/labbit_db",
                      f"postgresql://labbit_user:pw@{HOST}/labbit_db?options=-csearch_path=evil",
                      f"postgresql://labbit_user:pw%0Aevil@{HOST}/labbit_db",
                      f"postgresql://labbit_user:pw@{HOST}/labbit_db?sslmode=disable&sslmode=require"):
            dsn.write_text(value)
            with self.subTest(value=value), patch.object(ssl, "create_default_context"), self.assertRaises(ValueError):
                connection.prepare(dsn, self.folder / "private", HOST, "labbit_db", "labbit_user", self.ca)
            self.assertFalse((self.folder / "private").exists())

    def test_invalid_ca_is_rejected_without_output(self):
        with self.assertRaises(ssl.SSLError):
            jobs.generate(self.fixture, self.folder / "output", HOST, self.ca, PYTHON, POSTGRES, self.baseline)
        self.assertFalse((self.folder / "output").exists())

    def test_ssm_tunnel_keeps_rds_hostname_and_uses_local_port_in_passfile(self):
        dsn = self.folder / "dsn"
        dsn.write_text(f"postgresql://labbit_user:fixture-only@{HOST}/labbit_db")
        with patch.object(ssl, "create_default_context"):
            connection.prepare(dsn, self.folder / "private", HOST, "labbit_db", "labbit_user", self.ca, 15432)
        service = (self.folder / "private/pg_service.conf").read_text()
        self.assertIn("host=" + HOST, service)
        self.assertIn("hostaddr=127.0.0.1", service)
        self.assertIn("port=15432", service)
        self.assertIn("sslmode=verify-full", service)
        self.assertTrue((self.folder / "private/pgpass").read_text().startswith(HOST + ":15432:"))
        self.assertFalse((self.folder / "private/migration-dsn").exists())
        for port in (22, 65536, True):
            with self.subTest(port=port), self.assertRaises(ValueError):
                connection.prepare(dsn, self.folder / "invalid", HOST, "labbit_db", "labbit_user", self.ca, port)


class ShellResultBoundaryTests(unittest.TestCase):
    """Run the actual export shell; fake only psql, without a database/container."""

    def run_script(self, raw, code=0):
        bash = shutil.which("bash")
        if os.name == "nt":
            bash = "C:/Program Files/Git/bin/bash.exe"
        if not bash or not Path(bash).exists():
            self.skipTest("A local POSIX shell is required for the wrapper boundary test")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).as_posix()
            if os.name == "nt":
                path = "/" + path[0].lower() + path[2:]
            script = jobs.SEED_SCRIPT.replace("/evidence/", path + "/")
            fake = 'psql() { printf "%s\\n" "$TASK_PSQL_OUTPUT"; return "$TASK_PSQL_EXIT"; }\n'
            env = dict(os.environ, TASK_PSQL_OUTPUT=raw, TASK_PSQL_EXIT=str(code), EXPECTED_HOST=HOST,
                       EXPECTED_DATABASE="labbit_db", EXPECTED_USER="labbit_user", APP_REVISION="d" * 40,
                       SQL_CONFIRMATION="LBT57_SYNTHETIC_SEED", SQL_FILE="seed.sql")
            result = subprocess.run([bash, "-s"], input=fake + script, capture_output=True,
                                    text=True, encoding="utf-8", env=env)
            private = (Path(folder) / "private-raw.txt").read_text()
            return result, private

    def test_only_canonical_readback_is_exported_from_private_psql_output(self):
        snapshot = '{"kind" : "PERSISTED_FIXTURE_READBACK", "fixture" : {"run_id" : "fixture-only"}}'
        result, private = self.run_script(HOST + "\nprivate-target-metadata\n" + snapshot)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(HOST, private)
        self.assertNotIn(HOST, result.stdout + result.stderr)
        self.assertNotIn("private-target-metadata", result.stdout + result.stderr)
        lines = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(lines[0]["kind"], "PERSISTED_FIXTURE_READBACK")
        self.assertEqual(lines[1]["status"], "SQL_AND_READBACK_SUCCEEDED")

    def test_sql_failure_or_missing_or_duplicate_readback_never_reports_success(self):
        snapshot = '{"kind" : "PERSISTED_FIXTURE_READBACK", "fixture" : {}}'
        for raw, code in (("private-database-error", 3), ("no snapshot", 0),
                          (snapshot + "\n" + snapshot, 0)):
            with self.subTest(code=code, raw=raw):
                result, _ = self.run_script(raw, code)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("SQL_AND_READBACK_SUCCEEDED", result.stdout)
                self.assertNotIn("private-database-error", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
