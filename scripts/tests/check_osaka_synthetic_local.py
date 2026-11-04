"""Explicit real PostgreSQL integration check on a NEW loopback-only cluster.

No existing database or ambient PG connection settings are accepted. Requires
local PostgreSQL binaries, Go, and a clean canonical App checkout (SQL LF bytes).
Leaves local evidence/data, verifies server stopped, never calls AWS.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
import uuid

SPEC = importlib.util.spec_from_file_location("synthetic", Path(__file__).resolve().parents[1] / "generate_osaka_synthetic.py")
synthetic = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(synthetic)
ROOT = Path(__file__).resolve().parents[2]


class LocalFixtureChecks(unittest.TestCase):
    def setUp(self):
        self.execute("createdb", "-T", "fixture_template", "labbit_db")
        self.package = self.output / ("package-" + uuid.uuid4().hex)
        self.document = synthetic.generate(self.app_root, self.package, str(uuid.uuid4()), 3,
                                           "2026-11-05T00:00:00Z")

    def tearDown(self):
        self.execute("dropdb", "labbit_db")

    @classmethod
    def execute(cls, tool, *arguments, text=None, fail=None, environment=None):
        executable = cls.pg_bin / (tool + cls.extension)
        if tool == "migrate":
            executable = cls.runtime / ("labbit-migrate" + cls.extension)
        command = [str(executable), *map(str, arguments)]
        # Regular files prevent Windows pg_ctl children inheriting communicate pipes.
        with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
            completed = subprocess.run(command, input=text, stdin=subprocess.DEVNULL if text is None else None,
                                       stdout=stdout, stderr=stderr, text=True, encoding="utf-8",
                                       timeout=90, env={**cls.env, **(environment or {})},
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            stdout.seek(0)
            stderr.seek(0)
            out, err = stdout.read().decode("utf-8", "replace"), stderr.read().decode("utf-8", "replace")
        with (cls.output / "commands.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"at_utc": datetime.now(timezone.utc).isoformat(), "command": command,
                                     "exit": completed.returncode, "stdout": out, "stderr": err}) + "\n")
        if fail is None and completed.returncode != 0:
            raise AssertionError(f"{tool} exit {completed.returncode}: {err}")
        if fail is not None and (completed.returncode != 3 or fail not in err):
            raise AssertionError(f"Expected SQLSTATE {fail}, got {completed.returncode}: {err}")
        return out.strip()

    def query(self, sql):
        return self.execute("psql", "-X", "-qAt", "-w", "-d", "labbit_db", "-v", "ON_ERROR_STOP=1", text=sql)

    def script(self, action, fail=None, overrides=None, environment=None):
        variables = {"expected_database": "labbit_db", "expected_host": "127.0.0.1", "expected_user": "fixture_owner",
                     "confirmed_app_revision": self.document["app_revision"], "confirm": "LBT57_SYNTHETIC_" + action.upper()}
        variables.update(overrides or {})
        arguments = ["-X", "-qAt", "-w", "-d", "labbit_db", "-v", "ON_ERROR_STOP=1"]
        for key, value in variables.items():
            arguments += ["-v", key + "=" + value]
        return self.execute("psql", *arguments, text=(self.package / (action + ".sql")).read_text(encoding="utf-8"),
                            fail=fail, environment=environment)

    def counts(self):
        return self.query("SELECT (SELECT count(*) FROM organizations)||','||(SELECT count(*) FROM users)||','||"
                          "(SELECT count(*) FROM classes)||','||(SELECT count(*) FROM class_memberships);")

    def test_seed_verify_and_cleanup_preserve_unrelated_rows(self):
        self.query("INSERT INTO organizations(id,name) VALUES('11111111-1111-4111-8111-111111111111','unrelated');")
        output = self.script("seed")
        readback = [json.loads(line) for line in output.splitlines() if '"kind": "PERSISTED_FIXTURE_READBACK"' in line]
        self.assertEqual(len(readback), 1)
        self.assertEqual(readback[0]["run_id"], self.document["run_id"])
        self.assertEqual(len(readback[0]["rows"]["users"]), 4)
        self.assertEqual(self.counts(), "2,4,1,4")
        self.script("verify", environment={"PGOPTIONS": "-c default_transaction_read_only=on"})
        self.script("cleanup")
        self.assertEqual(self.counts(), "1,0,0,0")
        self.assertEqual(self.query("SELECT name FROM organizations"), "unrelated")

    def test_target_confirmation_baseline_guards_write_nothing(self):
        for overrides in ({"expected_database": "wrong"}, {"expected_host": "elsewhere"}, {"expected_user": "wrong"},
                          {"confirm": ""}, {"confirmed_app_revision": "0" * 40}):
            self.script("seed", fail="22023", overrides=overrides)
            self.assertEqual(self.counts(), "0,0,0,0")

    def test_migration_checksum_and_extra_version_rejected(self):
        self.query("UPDATE labbit_schema_migrations SET checksum='bad' WHERE version=1")
        self.script("seed", fail="22000")
        self.assertEqual(self.counts(), "0,0,0,0")
        checksum = self.document["migrations"][0]["checksum"]
        self.query("UPDATE labbit_schema_migrations SET checksum='" + checksum + "' WHERE version=1; "
                   "INSERT INTO labbit_schema_migrations(version,name,checksum) VALUES(999,'future.sql','future')")
        self.script("seed", fail="22000")
        self.assertEqual(self.counts(), "0,0,0,0")

    def test_waiting_for_migration_lock_reads_new_committed_baseline(self):
        command = [str(self.pg_bin / ("psql" + self.extension)), "-X", "-qAt", "-w", "-d", "labbit_db", "-v", "ON_ERROR_STOP=1"]
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8", env=self.env,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try:
            process.stdin.write(f"BEGIN; SELECT pg_advisory_lock({synthetic.MIGRATION_LOCK}); "
                                "INSERT INTO labbit_schema_migrations(version,name,checksum) VALUES(999,'future.sql','future');\n"
                                "\\echo LOCK_HELD\nSELECT pg_sleep(2); COMMIT; "
                                f"SELECT pg_advisory_unlock({synthetic.MIGRATION_LOCK});\n")
            process.stdin.close()
            process.stdin = None
            while True:
                line = process.stdout.readline()
                if "LOCK_HELD" in line:
                    break
                if not line:
                    self.fail("Competing migration failed before acquiring lock")
            self.script("seed", fail="22000")
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, stderr)
            self.assertEqual(self.counts(), "0,0,0,0")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)

    def test_duplicate_seed_fails_without_overwriting(self):
        self.script("seed")
        before = self.query("SELECT row_to_json(t) FROM users t ORDER BY id")
        self.script("seed", fail="23505")
        self.assertEqual(self.query("SELECT row_to_json(t) FROM users t ORDER BY id"), before)
        self.script("verify")

    def test_partial_insert_failure_rolls_back(self):
        user = self.document["rows"]["users"][0]
        self.query("INSERT INTO organizations(id,name) VALUES('11111111-1111-4111-8111-111111111111','unrelated'); "
                   f"INSERT INTO users(id,organization_id,organization_role) VALUES('{user['id']}',"
                   "'11111111-1111-4111-8111-111111111111','MEMBER')")
        self.script("seed", fail="23505")
        self.assertEqual(self.counts(), "1,1,0,0")

    def test_content_drift_blocks_verify_and_cleanup(self):
        self.script("seed")
        self.query("UPDATE classes SET name='modified'")
        self.script("verify", fail="22000")
        self.script("cleanup", fail="22000")
        self.assertEqual(self.counts(), "1,4,1,4")

    def test_external_fk_dependency_rolls_cleanup_back(self):
        self.script("seed")
        person = self.document["rows"]["users"][0]["id"]
        self.query(f"INSERT INTO local_accounts(user_id,username,password_hash) VALUES('{person}','synthetic-test-only','not-an-auth-credential')")
        self.script("cleanup", fail="23503")
        self.assertEqual(self.counts(), "1,4,1,4")
        self.script("verify")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-root", required=True, type=Path)
    parser.add_argument("--pg-bin", required=True, type=Path)
    args = parser.parse_args()
    cls = LocalFixtureChecks
    # Preserve an ASCII junction alias: native Windows initdb cannot use this
    # distribution's non-ASCII installation path even with an ASCII data path.
    cls.app_root, cls.pg_bin = args.app_root.resolve(), args.pg_bin.absolute()
    cls.extension = ".exe" if os.name == "nt" else ""
    cls.output = ROOT / ".local/synthetic" / ("verification-" + uuid.uuid4().hex)
    cls.output.mkdir(parents=True)
    cls.runtime = Path(tempfile.mkdtemp(prefix="lbt57-synthetic-"))
    cls.env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith(("PG", "LABBIT_DATABASE_DSN"))}
    cls.env.update(PGHOST="127.0.0.1", PGUSER="fixture_owner", PGCONNECT_TIMEOUT="5", PGCLIENTENCODING="UTF8", LC_MESSAGES="C")
    with socket.socket() as port:
        port.bind(("127.0.0.1", 0))
        cls.env["PGPORT"] = str(port.getsockname()[1])
    revision, migrations = synthetic.migration_baseline(cls.app_root)
    for row in migrations:
        if hashlib.sha256((cls.app_root / "db/migrations" / row["name"]).read_bytes()).hexdigest() != row["checksum"]:
            raise ValueError("Local runner build requires canonical committed migration bytes (disable autocrlf for this checkout)")
    result = {"scope": "LOCAL_POSTGRESQL_ONLY", "app_revision": revision, "started_at_utc": datetime.now(timezone.utc).isoformat(),
              "aws_calls": False, "real_rds_writes": False, "rpo_measured": False, "migrations": migrations,
              "runtime_directory": str(cls.runtime), "source_sha256": {}}
    for path in (Path(__file__), Path(synthetic.__file__), Path(__file__).with_name("test_generate_osaka_synthetic.py")):
        result["source_sha256"][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        build = subprocess.run(["go", "build", "-o", str(cls.runtime / ("labbit-migrate" + cls.extension)), "./cmd/labbit-migrate"],
                               cwd=cls.app_root, env=cls.env, capture_output=True, text=True, encoding="utf-8", timeout=180)
        (cls.output / "migration-build.log").write_text(build.stdout + build.stderr, encoding="utf-8")
        if build.returncode:
            raise RuntimeError("Actual app migration runner build failed")
        cls.execute("initdb", "-D", cls.runtime / "data", "-U", "fixture_owner", "-A", "trust", "--encoding=UTF8", "--locale=C")
        cls.execute("pg_ctl", "-D", cls.runtime / "data", "-l", cls.runtime / "postgres.log", "-o",
                    f"-h 127.0.0.1 -p {cls.env['PGPORT']}", "-w", "start")
        cls.execute("createdb", "fixture_template")
        dsn_file = cls.runtime / "local-test-dsn"
        dsn_file.write_text(f"host=127.0.0.1 port={cls.env['PGPORT']} user=fixture_owner dbname=fixture_template sslmode=disable", encoding="utf-8")
        cls.execute("migrate", "up", environment={"LABBIT_ENVIRONMENT": "local", "LABBIT_DATABASE_DSN_FILE": str(dsn_file)})
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(cls)
        with (cls.output / "tests.log").open("w", encoding="utf-8") as stream:
            outcome = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
        result.update(tests_run=outcome.testsRun, failures=len(outcome.failures), errors=len(outcome.errors), skipped=len(outcome.skipped))
        result["passed"] = outcome.wasSuccessful()
    finally:
        result["cleanup"] = {}
        for label, arguments in (("stop", ["-m", "fast", "-w", "-t", "30", "stop"]), ("status", ["status"])):
            try:
                completed = subprocess.run([str(cls.pg_bin / ("pg_ctl" + cls.extension)), "-D", str(cls.runtime / "data"), *arguments],
                                           capture_output=True, text=True, timeout=45, env=cls.env,
                                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                result["cleanup"][label + "_exit"] = completed.returncode
            except (OSError, subprocess.TimeoutExpired) as error:
                result["cleanup"][label + "_error"] = type(error).__name__
        result["cleanup"]["server_stopped"] = result["cleanup"].get("status_exit") == 3
        result["cleanup"]["data_retained"] = True
        result["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        (cls.output / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"evidence": str(cls.output), "passed": result.get("passed", False), "cleanup": result["cleanup"]}))
    if not result.get("passed") or not result["cleanup"]["server_stopped"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
