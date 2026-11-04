"""Offline collector failure/state/evidence tests; database semantics live in PG checks."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import osaka_dr_ledger as ledger


class FakeCommitClient:
    target_sha256 = "0" * 64
    local = True

    def __init__(self, outcome="ACK"):
        self.outcome, self.calls = outcome, 0

    def execute(self, sql, token=None, timeout=None):
        self.calls += 1
        return {"started": self.outcome != "NOT_SENT", "exit": 0 if self.outcome == "ACK" else None,
                "error": None if self.outcome == "ACK" else "SimulatedTransportFailure",
                "records": [(token, ledger.utc(), ledger.time.monotonic_ns())] if self.outcome == "ACK" else []}


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lbt57-ledger-unit-")
        self.root = Path(self.temp.name)
        self.document = ledger.synthetic.fixture(str(uuid.uuid4()), 3, "2026-11-05T00:00:00Z")
        self.document.update(app_revision="a" * 40, migrations=[{
            "version": 1, "name": "000001_fixture.sql", "checksum": "b" * 64}], backend_digest=None)
        self.fixture = self.root / "manifest.json"
        self.fixture.write_text(json.dumps(self.document), encoding="utf-8")
        self.directory = self.root / "run"
        self.run = ledger.prepare(self.fixture, self.directory, 3, 0.1)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, client=None):
        with patch.object(ledger.time, "sleep"):
            return ledger.write(self.directory, client or FakeCommitClient())

    def snapshot(self, sequences=(1, 2, 3)):
        result = {"run_sha256": ledger.digest(self.run), "run_id": self.document["run_id"],
                  "fixture_id": self.document["fixture_id"], "schema_migrations": self.document["migrations"],
                  "rows": [ledger.marker(self.document, seq)["row"] for seq in sequences],
                  "baseline_rows": json.loads(json.dumps(self.document["rows"])),
                  "region": "LOCAL_ONLY", "server_observed_at_utc": ledger.utc(),
                  "in_recovery": False, "flush_lsn": "0/100", "replay_lsn": None,
                  "last_replay_transaction_at_utc": None}
        return result

    def compare(self, snapshot):
        path = self.root / (uuid.uuid4().hex + ".json")
        ledger.save(path, snapshot)
        return ledger.compare(self.directory, path)

    def test_prepare_offline_finite_scope_and_no_overwrite(self):
        self.assertEqual(self.run["original_data_rpo"], "NOT_MEASURED")
        self.assertIsNone(self.run["shared_storage_root"])
        for count, interval in ((0, 1), (1001, 1), (3, 0), (100, 60)):
            with self.assertRaises(ValueError):
                ledger.prepare(self.fixture, self.root / "bad", count, interval)
        with self.assertRaises(FileExistsError):
            ledger.prepare(self.fixture, self.directory)
        altered = dict(self.document, fixture_id=str(uuid.uuid4()))
        with self.assertRaises(ValueError):
            ledger.validate_fixture(altered)

    def test_ack_record_contains_actual_response_receipt_not_server_timestamp(self):
        self.assertEqual(self.write(), "COMPLETE")
        events, intents, outcomes = ledger.read_events(self.directory / "write/events.jsonl", self.run)
        self.assertEqual(len(intents), 3)
        self.assertEqual([e["kind"] for e in events], ["START", "INTENT", "ACK", "INTENT", "ACK", "INTENT", "ACK", "END"])
        self.assertTrue(all(e["client_received_commit_ack_at_utc"] for e in outcomes.values()))
        self.assertTrue(all(e["server_success_ack_at_utc"] is None for e in outcomes.values()))
        self.assertEqual(self.compare(self.snapshot())["marker_consistency"], "MATCH")
        with self.assertRaises(FileExistsError):
            self.write()

    def test_commit_response_loss_remains_unknown_even_with_recovered_row(self):
        client = FakeCommitClient("UNKNOWN")
        self.assertEqual(self.write(client), "INCOMPLETE")
        self.assertEqual(client.calls, 1)
        result = self.compare(self.snapshot((1,)))
        self.assertEqual(result["ack_count"], 0)
        self.assertEqual(result["unknown_sequences"], [1])
        self.assertEqual(result["committed_observed_not_ack_sequences"], [1])
        self.assertEqual(result["marker_consistency"], "HOLD")
        self.assertIsNone(result["rpo_seconds"])

    def test_prelaunch_failure_not_sent_no_retry(self):
        client = FakeCommitClient("NOT_SENT")
        self.assertEqual(self.write(client), "INCOMPLETE")
        _, _, outcomes = ledger.read_events(self.directory / "write/events.jsonl", self.run)
        self.assertEqual(outcomes[1]["kind"], "NOT_SENT")
        self.assertEqual(client.calls, 1)

    def test_intent_fsync_failure_sends_no_request_and_blocks_restart(self):
        client = FakeCommitClient()
        with patch.object(ledger.os, "fsync", side_effect=[None, OSError("synthetic disk fault")]):
            with self.assertRaises(OSError):
                self.write(client)
        self.assertEqual(client.calls, 0)
        self.assertFalse((self.directory / ".collector.lock").exists())
        self.assertFalse((self.directory / "write/result.json").exists())
        with self.assertRaises(FileExistsError):
            self.write(client)

    def test_ack_fsync_failure_stops_no_completed_collection(self):
        client = FakeCommitClient()
        with patch.object(ledger.os, "fsync", side_effect=[None, None, OSError("synthetic disk fault")]):
            with self.assertRaises(OSError):
                self.write(client)
        self.assertEqual(client.calls, 1)
        self.assertFalse((self.directory / "write/result.json").exists())
        self.assertEqual(ledger.seal(self.directory, self.root / "seal.json")["collection_status"], "INCOMPLETE")

    def test_single_collector_exclusive_lock(self):
        with ledger.exclusive(self.directory):
            with self.assertRaises(FileExistsError):
                self.write()
        self.assertFalse((self.directory / "write").exists())

    def test_missing_middle_sequence_is_not_hidden_by_highest_sequence(self):
        self.write()
        result = self.compare(self.snapshot((1, 3)))
        self.assertEqual(result["highest_recovered_sequence"], 3)
        self.assertEqual(result["last_contiguous_recovered_sequence"], 1)
        self.assertEqual(result["missing_ack_sequences"], [2])
        self.assertEqual(result["marker_consistency"], "HOLD")

    def test_same_count_payload_drift_duplicate_and_extra_all_hold(self):
        self.write()
        snapshot = self.snapshot()
        snapshot["rows"][1]["name"] = "changed-synthetic-payload"
        self.assertEqual(self.compare(snapshot)["mismatched_ack_sequences"], [2])
        snapshot = self.snapshot()
        snapshot["rows"][1] = snapshot["rows"][0]
        result = self.compare(snapshot)
        self.assertEqual(result["missing_ack_sequences"], [2])
        self.assertTrue(result["duplicate_ids"])
        snapshot = self.snapshot()
        snapshot["rows"].append(ledger.marker(self.document, 99)["row"])
        self.assertTrue(self.compare(snapshot)["unexpected_ids"])

    def test_snapshot_identity_or_schema_mismatch_is_error_not_empty_pass(self):
        self.write()
        for key, value in (("run_id", str(uuid.uuid4())), ("run_sha256", "bad"), ("schema_migrations", [])):
            snapshot = self.snapshot()
            snapshot[key] = value
            with self.assertRaises(ValueError):
                self.compare(snapshot)

    def test_marker_match_cannot_hide_missing_or_changed_baseline(self):
        self.write()
        snapshot = self.snapshot()
        snapshot["baseline_rows"]["users"] = []
        result = self.compare(snapshot)
        self.assertFalse(result["baseline_matches"])
        self.assertEqual(result["marker_consistency"], "HOLD")

    def test_elapsed_deadline_prevents_next_request(self):
        client = FakeCommitClient()
        # Start, first request checks, no time left after successful first request.
        with patch.object(ledger.time, "monotonic", side_effect=[0, 1, 2, 61, 62]):
            self.assertEqual(self.write(client), "INCOMPLETE")
        self.assertEqual(client.calls, 1)
        _, intents, _ = ledger.read_events(self.directory / "write/events.jsonl", self.run)
        self.assertEqual(list(intents), [1])

    def test_missing_or_out_of_order_ack_receipt_and_duplicate_end_rejected(self):
        # Write an integrity-valid stream with semantically invalid receipt data.
        for receipt in ({}, {"client_received_commit_ack_at_utc": "2026-01-01T00:00:00",
                            "client_received_commit_ack_monotonic_ns": 1},
                        {"client_received_commit_ack_at_utc": "2000-01-01T00:00:00Z",
                         "client_received_commit_ack_monotonic_ns": 1}):
            path = self.root / (uuid.uuid4().hex + ".jsonl")
            events = ledger.Events(path, self.run)
            events.append("START")
            request = ledger.marker(self.document, 1)
            events.append("INTENT", **request)
            events.append("ACK", **request, commit_ack_token="LBT57_COMMIT_ACK_" + request["request_id"],
                          server_success_ack_at_utc=None, **receipt)
            events.append("END", status="INCOMPLETE", ack_count=1)
            events.close()
            with self.assertRaises((ValueError, KeyError)):
                ledger.read_events(path, self.run)
        path = self.root / "duplicate-start.jsonl"
        events = ledger.Events(path, self.run)
        events.append("START")
        events.append("START")
        events.append("END", status="INCOMPLETE", ack_count=0)
        events.close()
        with self.assertRaises(ValueError):
            ledger.read_events(path, self.run)

    def test_pending_deployment_digest_refuses_live_write_before_intent(self):
        client = FakeCommitClient()
        client.local = False
        with self.assertRaises(ValueError):
            self.write(client)
        self.assertEqual(client.calls, 0)
        self.assertFalse((self.directory / "write").exists())

    def test_hash_chain_truncation_and_changed_payload_are_rejected(self):
        self.write()
        path = self.directory / "write/events.jsonl"
        original = path.read_bytes()
        path.write_bytes(original[:-1])
        with self.assertRaises(ValueError):
            ledger.read_events(path, self.run)
        path.write_bytes(original.replace(b'"kind":"ACK"', b'"kind":"UNKNOWN"', 1))
        with self.assertRaises(ValueError):
            ledger.read_events(path, self.run)

    def test_seal_hashes_originals_without_claiming_shared_upload_or_second_review(self):
        self.write()
        result = ledger.seal(self.directory, self.root / "seal.json")
        self.assertEqual(result["files"]["write/events.jsonl"], hashlib.sha256((self.directory / "write/events.jsonl").read_bytes()).hexdigest())
        self.assertFalse(result["external_upload_verified"])
        self.assertEqual(result["second_verification"], "PENDING")
        self.assertTrue(ledger.verify_seal(self.directory, self.root / "seal.json")["files_match"])
        (self.directory / "unexpected-file").write_text("extra", encoding="utf-8")
        with self.assertRaises(ValueError):
            ledger.verify_seal(self.directory, self.root / "seal.json")
        with self.assertRaises(ValueError):
            ledger.seal(self.directory, self.directory / "seal.json")

    def test_verification_output_inside_evidence_is_refused_without_new_file(self):
        self.write()
        seal = self.root / "seal.json"
        ledger.seal(self.directory, seal)
        internal = self.directory / "verification.json"
        with self.assertRaises(ValueError):
            ledger.save_verification(self.directory, seal, internal)
        self.assertFalse(internal.exists())
        self.assertTrue(ledger.verify_seal(self.directory, seal)["files_match"])

    def test_inventory_rejects_outside_directory_link_before_hashing(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "synthetic-sentinel").write_text("synthetic-only", encoding="utf-8")
        link = self.directory / "outside-link"
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                           check=True, capture_output=True)
        else:
            link.symlink_to(outside, target_is_directory=True)
        try:
            with self.assertRaises(ValueError):
                ledger.inventory(self.directory)
        finally:
            if os.name == "nt":
                os.rmdir(link)  # Junction entry only; the target/sentinel remains.
            else:
                link.unlink()
        self.assertEqual((outside / "synthetic-sentinel").read_text(encoding="utf-8"), "synthetic-only")


if __name__ == "__main__":
    unittest.main()
