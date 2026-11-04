"""Real PG16 integration; reuses the isolated cluster/migration bootstrap, never RDS."""
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import osaka_dr_ledger as ledger
import check_osaka_synthetic_local as bootstrap


OriginalChecks = bootstrap.LocalFixtureChecks


class LedgerChecks(unittest.TestCase):
    execute = classmethod(OriginalChecks.execute.__func__)
    query = OriginalChecks.query
    script = OriginalChecks.script
    tearDown = OriginalChecks.tearDown

    def setUp(self):
        OriginalChecks.setUp(self)
        self.script("seed")
        self.directory = self.output / ("ledger-" + uuid.uuid4().hex)
        self.run = ledger.prepare(self.package / "manifest.json", self.directory, 3, 0.1)
        self.service = self.runtime / "pg_service.conf"
        self.service.write_text("[ledger_local]\nhost=127.0.0.1\nport=" + self.env["PGPORT"]
                                + "\nuser=fixture_owner\ndbname=labbit_db\n", encoding="utf-8")

    def client(self, action, **overrides):
        values = dict(executable=self.pg_bin / ("psql" + self.extension), service="ledger_local",
                      expected_host="127.0.0.1", database="labbit_db", user="fixture_owner",
                      revision=self.document["app_revision"], confirmation="LBT57_SYNTHETIC_LEDGER_" + action.upper(), local=True)
        values.update(overrides)
        with patch.dict(os.environ, {"PGSERVICEFILE": str(self.service)}, clear=False):
            return ledger.Psql(**values)

    def collect(self, client=None):
        return ledger.write(self.directory, client or self.client("write"))

    def snapshot(self, client=None):
        path = self.directory / ("snapshot-" + uuid.uuid4().hex + ".json")
        ledger.take_snapshot(self.directory, client or self.client("snapshot"), path, "LOCAL_ONLY")
        return path

    def cleanup(self):
        args = ["-X", "-qAt", "-w", "-d", "labbit_db", "-v", "ON_ERROR_STOP=1"]
        for key, value in {"expected_database": "labbit_db", "expected_host": "127.0.0.1",
                           "expected_user": "fixture_owner", "confirmed_app_revision": self.document["app_revision"],
                           "confirm": "LBT57_SYNTHETIC_LEDGER_CLEANUP"}.items():
            args += ["-v", key + "=" + value]
        return args, ledger.cleanup_sql(self.directory)

    def test_ack_readonly_snapshot_content_comparison_and_cleanup_preserve_unrelated(self):
        self.query("INSERT INTO organizations(id,name) VALUES('11111111-1111-4111-8111-111111111111','unrelated')")
        self.assertEqual(self.collect(), "COMPLETE")
        # Readonly session works on snapshot path; this is not an actual standby test.
        client = self.client("snapshot")
        client.env["PGOPTIONS"] = "-c default_transaction_read_only=on"
        result = ledger.compare(self.directory, self.snapshot(client))
        self.assertEqual(result["marker_consistency"], "MATCH")
        self.assertEqual(result["last_contiguous_recovered_sequence"], 3)
        self.assertTrue(result["baseline_matches"])
        self.assertIsNone(result["rpo_seconds"])
        # Existing strict static verifier stays strict while markers exist.
        self.script("verify", fail="22000")
        args, sql = self.cleanup()
        self.execute("psql", *args, text=sql)
        self.script("verify")
        self.script("cleanup")
        self.assertEqual(self.query("SELECT count(*) FROM organizations"), "1")

    def test_commit_succeeds_but_response_loss_is_unknown_not_retroactive_ack(self):
        original = ledger.marker_sql

        def lose_response(run, sequence):
            sql = original(run, sequence)
            return sql[:sql.index("\\echo LBT57_COMMIT_ACK_")] + "SELECT pg_terminate_backend(pg_backend_pid());\n"

        with patch.object(ledger, "marker_sql", side_effect=lose_response):
            self.assertEqual(self.collect(), "INCOMPLETE")
        self.assertEqual(self.query("SELECT count(*) FROM classes"), "2")
        result = ledger.compare(self.directory, self.snapshot())
        self.assertEqual(result["ack_count"], 0)
        self.assertEqual(result["unknown_sequences"], [1])
        self.assertEqual(result["committed_observed_not_ack_sequences"], [1])
        self.assertEqual(result["marker_consistency"], "HOLD")

    def test_middle_missing_and_same_count_payload_drift_detected(self):
        self.collect()
        row = ledger.marker(self.document, 2)["row"]
        self.query("DELETE FROM classes WHERE id='" + row["id"] + "'")
        result = ledger.compare(self.directory, self.snapshot())
        self.assertEqual(result["missing_ack_sequences"], [2])
        self.assertEqual(result["highest_recovered_sequence"], 3)
        self.assertEqual(result["last_contiguous_recovered_sequence"], 1)
        self.query("UPDATE classes SET name='synthetic-content-drift' WHERE id='"
                   + ledger.marker(self.document, 3)["request_id"] + "'")
        result = ledger.compare(self.directory, self.snapshot())
        self.assertEqual(result["mismatched_ack_sequences"], [3])

    def test_duplicate_run_alternate_output_does_not_overwrite_or_retry(self):
        self.collect()
        other = self.output / ("duplicate-" + uuid.uuid4().hex)
        ledger.prepare(self.package / "manifest.json", other, 3, 0.1)
        self.assertEqual(ledger.write(other, self.client("write")), "INCOMPLETE")
        self.assertEqual(self.query("SELECT count(*) FROM classes"), "4")
        _, intents, outcomes = ledger.read_events(other / "write/events.jsonl", ledger.load_run(other))
        self.assertEqual(len(intents), 1)
        self.assertEqual(outcomes[1]["kind"], "UNKNOWN")

    def test_target_guard_rejects_writes_and_snapshot_does_not_produce_empty_pass(self):
        self.assertEqual(self.collect(self.client("write", database="other")), "INCOMPLETE")
        self.assertEqual(self.query("SELECT count(*) FROM classes"), "1")
        with self.assertRaises(ValueError):
            self.snapshot(self.client("snapshot", database="other"))

    def test_schema_drift_is_fail_closed(self):
        self.query("UPDATE labbit_schema_migrations SET checksum='changed' WHERE version=1")
        self.assertEqual(self.collect(), "INCOMPLETE")
        self.assertEqual(self.query("SELECT count(*) FROM classes"), "1")
        with self.assertRaises(ValueError):
            self.snapshot()

    def test_external_fk_cleanup_rolls_back_all_markers(self):
        self.collect()
        marker = ledger.marker(self.document, 2)["request_id"]
        person = self.document["rows"]["users"][0]["id"]
        self.query("INSERT INTO class_memberships(organization_id,class_id,user_id,role) VALUES('"
                   + self.document["fixture_id"] + "','" + marker + "','" + person + "','STUDENT')")
        args, sql = self.cleanup()
        self.execute("psql", *args, text=sql, fail="23503")
        self.assertEqual(self.query("SELECT count(*) FROM classes"), "4")

    def test_payload_drift_blocks_cleanup(self):
        self.collect()
        self.query("UPDATE classes SET name='changed' WHERE id='" + ledger.marker(self.document, 1)["request_id"] + "'")
        args, sql = self.cleanup()
        self.execute("psql", *args, text=sql, fail="22000")
        self.assertEqual(self.query("SELECT count(*) FROM classes"), "4")


def main():
    # Bootstrap is reused without changing the prior tested source or test counts.
    bootstrap.LocalFixtureChecks = LedgerChecks
    sources = (Path(ledger.__file__), Path(__file__), Path(__file__).with_name("test_osaka_dr_ledger.py"))
    started_hashes = {p.relative_to(bootstrap.ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    try:
        bootstrap.main()
    finally:
        if hasattr(LedgerChecks, "output") and (LedgerChecks.output / "results.json").is_file():
            path = LedgerChecks.output / "results.json"
            result = json.loads(path.read_text(encoding="utf-8"))
            result["scope"] = "LOCAL_POSTGRESQL_SYNTHETIC_LEDGER_ONLY"
            result["source_sha256"].update(started_hashes)
            result["source_unchanged_during_test"] = all(
                hashlib.sha256(p.read_bytes()).hexdigest() == started_hashes[p.relative_to(bootstrap.ROOT).as_posix()]
                for p in sources)
            if not result["source_unchanged_during_test"]:
                result["passed"] = False
            path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
