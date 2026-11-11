"""Offline handoff CLI tests. The example account/resources are synthetic."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest

from offline_runner import evaluate, load_input, main

HERE = Path(__file__).parent
SAMPLE = HERE / "sample_preflight_input.json"
NOW = "2026-11-10T05:05:00Z"


class OfflineHandoffTests(unittest.TestCase):
    def test_sample_three_claims_complete_but_dr_gate_always_hold(self):
        sample = load_input(SAMPLE)
        output = evaluate(sample, now_utc=NOW, max_age_seconds=300)
        self.assertEqual([x["status"] for x in output["check_results"]], ["PASS"] * 3)
        self.assertEqual(output["contract_review"], "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW")
        self.assertEqual(output["execution_gate"], "HOLD")
        self.assertFalse(output["dr_approved"])
        self.assertFalse(output["live_cloud_state_verified"])

    def test_sample_with_missing_evidence_is_not_verified(self):
        sample = load_input(SAMPLE)
        sample["evidence"]["DELIVERY_CONFIG"]["ref"] = ""
        output = evaluate(sample, now_utc=NOW, max_age_seconds=300)
        self.assertEqual(output["check_results"][2]["status"], "NOT_VERIFIED")
        self.assertEqual(output["contract_review"], "HOLD")

    def test_sample_with_rds_source_mismatch_is_fail_and_hold(self):
        sample = load_input(SAMPLE)
        sample["observations"]["replica"]["rds"]["DBInstances"][0][
            "ReadReplicaSourceDBInstanceIdentifier"
        ] = "arn:aws:rds:ap-northeast-2:000000000000:db:other"
        output = evaluate(sample, now_utc=NOW, max_age_seconds=300)
        self.assertEqual(output["check_results"][1]["status"], "FAIL")
        self.assertEqual(output["contract_review"], "HOLD")

    def test_cross_plan_mismatch_does_not_hide_independent_failure(self):
        sample = load_input(SAMPLE)
        sample["delivery_plan"]["account_id"] = "111111111111"
        sample["observations"]["replica"]["replica_lag"]["value"] = 90
        output = evaluate(sample, now_utc=NOW, max_age_seconds=300)
        self.assertEqual(output["check_results"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(output["check_results"][1]["status"], "FAIL")
        self.assertEqual(output["check_results"][1]["probe_reason_code"],
                         "LAG_EXCEEDS_EXPLICIT_POLICY")
        self.assertEqual(output["contract_review"], "HOLD")

    def test_unattested_run_id_change_never_makes_claims_authoritative(self):
        sample = load_input(SAMPLE)
        sample["run_id"] = "another-run"
        # The OFFLINE runner cannot know this evidence originally belonged
        # to a different run. Provenance binding is a pending executor gate.
        output = evaluate(sample, now_utc=NOW, max_age_seconds=300)
        self.assertEqual(output["contract_review"], "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW")
        self.assertEqual(output["execution_gate"], "HOLD")
        self.assertFalse(output["live_cloud_state_verified"])
        self.assertFalse(output["dr_approved"])

    def test_expired_sample_fails_closed(self):
        output = evaluate(load_input(SAMPLE), now_utc="2026-11-10T05:10:01Z",
                          max_age_seconds=300)
        self.assertEqual(output["contract_review"], "HOLD")
        self.assertTrue(any(x["reason_code"] == "STALE_OR_FUTURE_OBSERVATION"
                            for x in output["check_results"]))

    def test_duplicate_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "sample.json"
            p.write_text('{"run_id":"first","run_id":"second"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "DUPLICATE_JSON_KEY"):
                load_input(p)

    def test_nan_extension_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "nan.json"
            p.write_text('{"invalid":NaN}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "NONSTANDARD_JSON_NUMBER"):
                load_input(p)

    def test_oversized_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "big.json"
            p.write_bytes(b"x" * (1024 * 1024 + 1))
            with self.assertRaisesRegex(ValueError, "INPUT_SIZE_INVALID"):
                load_input(p)

    def test_cli_sample_is_machine_readable_but_not_dr_go(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["--input", str(SAMPLE),
                         "--now-utc", NOW,
                         "--max-age-seconds", "300"])
        self.assertEqual(code, 0)
        record = json.loads(output.getvalue())
        self.assertEqual(record["contract_review"], "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW")
        self.assertEqual(record["execution_gate"], "HOLD")
        self.assertFalse(record["dr_approved"])

    def test_cli_success_exit_on_failed_probe_is_not_workflow_go(self):
        # IMPORTANT: process exit 0 means a syntactically valid evaluation,
        # NOT that preflight passed or that Step Functions may mutate AWS.
        sample = copy.deepcopy(load_input(SAMPLE))
        sample["observations"]["replica"]["rds"]["DBInstances"][0][
            "ReadReplicaSourceDBInstanceIdentifier"
        ] = "arn:aws:rds:ap-northeast-2:000000000000:db:unexpected-source"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "failed-claim.json"
            path.write_text(json.dumps(sample), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["--input", str(path), "--now-utc", NOW,
                             "--max-age-seconds", "300"])
        decision = json.loads(output.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(decision["contract_review"], "HOLD")
        self.assertEqual(decision["execution_gate"], "HOLD")
        self.assertFalse(decision["dr_approved"])
        self.assertEqual(decision["check_results"][1]["status"], "FAIL")

    def test_cli_invalid_timestamp_cannot_echo_input_or_report_go(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["--input", str(SAMPLE),
                         "--now-utc", "wrong-SECRET_MARKER",
                         "--max-age-seconds", "300"])
        self.assertEqual(code, 2)
        self.assertNotIn("SECRET_MARKER", output.getvalue())
        self.assertEqual(json.loads(output.getvalue())["execution_gate"], "HOLD")

    def test_cli_does_not_expose_provider_payload(self):
        sample = copy.deepcopy(load_input(SAMPLE))
        sample["observations"]["identity"]["rds"]["DBInstances"][0][
            "Endpoint"
        ] = {"Address": "SYNTHETIC_SECRET_MARKER"}
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "input.json"
            p.write_text(json.dumps(sample), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["--input", str(p), "--now-utc", NOW,
                             "--max-age-seconds", "300"])
        self.assertEqual(code, 0)
        self.assertNotIn("SYNTHETIC_SECRET_MARKER", output.getvalue())


if __name__ == "__main__":
    unittest.main()
