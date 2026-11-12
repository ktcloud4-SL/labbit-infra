"""Synthetic storage boundaries; no SDK/network/credentials or actual uploads."""
import copy
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import dr_storage_probe as p
import dr_storage_trial as trial

PLAN = ROOT / "runbooks/inputs/dr-stage2b-storage.plan.json"


class StorageTrialTests(unittest.TestCase):
    def setUp(self):
        self.req = {"schema_version": "labbit.dr.storage-probe-request.v1", "account_id": p.ACCOUNT,
                    "region": "ap-northeast-3", "bucket": "labbit-osaka-dr-evidence-299311846289-simulation",
                    "trial_id": "simulation-2b", "run_id": "test-run01", "plan_sha256": "a" * 64, "source_commit": "b" * 40}
        self.store = trial.MemoryS3()

    def create(self, store=None, request=None, **kwargs):
        return p.create_and_verify(store or self.store, request or self.req, **kwargs)

    def held(self, result):
        self.assertEqual(result["execution_gate"], "HOLD")
        self.assertFalse(result["recovery_authorized"])
        self.assertFalse(result["cloud_verified"])
        self.assertFalse(result["independent_qa_verified"])
        self.assertEqual(result["remaining_not_verified"], p.UNVERIFIED)
        self.assertNotIn("SIMULATED_PRIVATE", json.dumps(result))

    def test_fixture_is_deterministic_bounded_and_bound_to_source_plan_run(self):
        raw = p.fixture(self.req)
        self.assertEqual(raw, p.fixture(copy.deepcopy(self.req)))
        self.assertTrue(json.loads(raw)["synthetic"])
        self.assertLess(len(raw), p.MAX_BYTES)
        for key, value in [("plan_sha256", "c" * 64), ("source_commit", "d" * 40), ("run_id", "different")]:
            with self.subTest(key=key):
                other = {**self.req, key: value}
                self.assertNotEqual(raw, p.fixture(other))

    def test_first_write_reads_current_version_and_closes_body(self):
        result = self.create()
        self.assertEqual((result["status"], result["outcome"]), ("PASS", "CREATED_VERIFIED"))
        self.assertEqual(result["binding"]["fixture_sha256"], result["readback_sha256"])
        self.assertEqual(result["version_id"], "mock-version-1")
        self.assertEqual(self.store.calls[0]["IfNoneMatch"], "*")
        self.assertNotIn("VersionId", self.store.calls[1])
        self.assertTrue(all(c["ExpectedBucketOwner"] == p.ACCOUNT for c in self.store.calls))
        self.assertTrue(self.store.bodies[0].closed)
        self.assertTrue(all(c["request_id"] and c["started_at_utc"] <= c["completed_at_utc"] for c in result["calls"]))
        self.held(result)

    def test_restart_duplicate_identical_and_different_bytes_preserve_one_original(self):
        original = self.create()
        restart = trial.MemoryS3(objects=self.store.objects)
        same = self.create(restart)
        conflict = self.create(restart, variant="conflict")
        self.assertEqual(same["outcome"], "EXISTING_IDENTICAL")
        self.assertEqual((conflict["status"], conflict["outcome"]), ("FAIL", "CONFLICT"))
        versions = next(iter(restart.objects.values()))
        self.assertEqual(len(versions), 1)
        self.assertEqual(p.digest(versions[0][1]), original["binding"]["fixture_sha256"])
        self.assertEqual(same["version_id"], original["version_id"])
        self.held(conflict)

    def test_qa_pins_original_even_when_latest_fake_version_changes(self):
        first = self.create()
        next(iter(self.store.objects.values())).append(("mock-version-2", b"changed"))
        reader = trial.MemoryS3(role="reader", objects=self.store.objects)
        result = p.verify_pinned(reader, self.req, first)
        self.assertEqual(result["outcome"], "VERSION_VERIFIED")
        self.assertEqual(len(reader.calls), 1)
        self.assertEqual(reader.calls[0]["VersionId"], first["version_id"])
        self.assertEqual(result["calls"][0]["api"], "GetObjectVersion")
        self.held(result)

    def test_latest_version_change_after_put_is_fail_and_not_an_extra_write(self):
        self.store.get_fault = "wrong_version"
        result = self.create()
        self.assertEqual((result["status"], result["reason_code"]), ("FAIL", "VERSION_CHANGED_AFTER_WRITE"))
        self.assertEqual(sum(c["api"] == "PutObject" for c in self.store.calls), 1)

    def test_response_lost_after_commit_never_resends_and_observation_stays_unverified(self):
        self.store.put_fault = "timeout_after_commit"
        result = self.create()
        self.assertEqual(result["status"], "NOT_VERIFIED")
        self.assertEqual(result["write_outcome"], "UNKNOWN")
        self.assertEqual(len(self.store.calls), 1)
        observed = p.observe_only(self.store, self.req)
        self.assertEqual(observed["outcome"], "MATCH_OBSERVED_REVIEW_REQUIRED")
        self.assertEqual(observed["status"], "NOT_VERIFIED")
        self.assertEqual([c["api"] for c in self.store.calls], ["PutObject", "GetObject"])
        self.held(observed)

    def test_no_commit_timeout_does_not_create_or_fallback(self):
        self.store.put_fault = "timeout_before_commit"
        result = self.create()
        observed = p.observe_only(self.store, self.req)
        self.assertEqual(result["status"], "NOT_VERIFIED")
        self.assertEqual(observed["reason_code"], "OBJECT_UNAVAILABLE")
        self.assertEqual(self.store.objects, {})

    def test_denied_and_409_are_unverified_without_retry_or_followup_read(self):
        for fault, code in [("denied", "ACCESS_DENIED"), ("409", "CONCURRENT_CHANGE")]:
            with self.subTest(fault=fault):
                store = trial.MemoryS3()
                store.put_fault = fault
                result = self.create(store)
                self.assertEqual(result["reason_code"], code)
                self.assertEqual(result["status"], "NOT_VERIFIED")
                self.assertEqual(len(store.calls), 1)
                self.held(result)

    def test_accepted_put_without_version_is_not_pass_or_retried(self):
        self.store.put_fault = "missing_version"
        result = self.create()
        self.assertEqual(result["reason_code"], "VERSION_REQUIRED")
        self.assertEqual(len(self.store.calls), 1)
        self.assertEqual(len(self.store.objects), 1)

    def test_read_denied_does_not_discard_the_committed_object(self):
        self.store.get_fault = "denied"
        result = self.create()
        self.assertEqual(result["status"], "NOT_VERIFIED")
        self.assertEqual(result["write_outcome"], "ACCEPTED_RESPONSE")
        self.assertEqual(len(self.store.objects), 1)

    def test_missing_request_id_is_unverified_and_body_is_closed(self):
        self.store.get_fault = "missing_request_id"
        result = self.create()
        self.assertEqual(result["reason_code"], "RESPONSE_EVIDENCE_MISSING")
        self.assertTrue(self.store.bodies[0].closed)

    def test_integrity_and_encryption_failures_cannot_pass(self):
        for fault, code in [("corrupt", "CONTENT_MISMATCH"), ("wrong_encryption", "ENCRYPTION_MISMATCH")]:
            with self.subTest(fault=fault):
                store = trial.MemoryS3()
                store.get_fault = fault
                result = self.create(store)
                self.assertEqual((result["status"], result["reason_code"]), ("FAIL", code))
                self.assertTrue(store.bodies[0].closed)

    def test_bounded_read_and_exception_close_body(self):
        class Tracked(io.BytesIO):
            def read(self, size):
                self.last_read_size = size
                return super().read(size)
        original_get = self.store.get_object
        def tracked(**kwargs):
            response = original_get(**kwargs)
            self.store.bodies[-1].close()
            response["Body"] = Tracked(p.fixture(self.req))
            self.store.bodies.append(response["Body"])
            return response
        self.store.get_object = tracked
        self.assertEqual(self.create()["status"], "PASS")
        self.assertEqual(self.store.bodies[-1].last_read_size, p.MAX_BYTES + 1)
        self.assertTrue(self.store.bodies[-1].closed)

    def test_oversized_response_is_bounded_and_closed(self):
        self.store.get_fault = "oversized"
        result = self.create()
        self.assertEqual(result["reason_code"], "CONTENT_LENGTH_INVALID")
        self.assertTrue(self.store.bodies[0].closed)

    def test_body_close_failure_preserves_already_confirmed_integrity_fail(self):
        original_get = self.store.get_object
        class BadClose(io.BytesIO):
            def close(self):
                super().close()
                raise OSError("SIMULATED_PRIVATE_CLOSE")
        def bad_close(**kwargs):
            response = original_get(**kwargs)
            response["Body"].close()
            response["Body"] = BadClose(b"wrong")
            response["ContentLength"] = 5
            return response
        self.store.get_object = bad_close
        result = self.create()
        self.assertEqual((result["status"], result["reason_code"]), ("FAIL", "CONTENT_MISMATCH"))
        self.assertTrue(result["body_close_failed"])

    def test_malformed_provider_error_is_safe_unverified(self):
        class BadError(Exception):
            pass
        for code in ({}, [], 42, None):
            with self.subTest(code=code):
                error = BadError("SIMULATED_PRIVATE")
                error.response = {"Error": {"Code": code}, "ResponseMetadata": {"RequestId": "MOCK-ERROR"}}
                with patch.object(self.store, "put_object", side_effect=error):
                    result = self.create()
                self.assertEqual(result["reason_code"], "REQUEST_FAILED")
                self.assertEqual(len(result["calls"]), 1)
                self.held(result)

    def test_close_failure_after_matching_bytes_is_unverified(self):
        original_get = self.store.get_object
        class BadClose(io.BytesIO):
            def close(self):
                super().close()
                raise OSError("SIMULATED_PRIVATE_CLOSE")
        def bad_close(**kwargs):
            response = original_get(**kwargs)
            response["Body"].close()
            response["Body"] = BadClose(p.fixture(self.req))
            return response
        self.store.get_object = bad_close
        result = self.create()
        self.assertEqual((result["status"], result["reason_code"]), ("NOT_VERIFIED", "BODY_CLOSE_FAILED"))
        self.assertTrue(result["body_close_failed"])
        self.held(result)

    def test_invalid_target_plan_source_paths_or_extra_fields_reject_before_client_calls(self):
        mutations = [("account_id", "111111111111"), ("region", "ap-northeast-2"), ("bucket", "existing-slack-bucket"),
                     ("trial_id", "../other"), ("run_id", "wild*"), ("plan_sha256", "bad"), ("source_commit", "bad"), ("profile", "admin")]
        for key, value in mutations:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.create(request={**self.req, key: value})
        self.assertEqual(self.store.calls, [])

    def test_tampered_receipt_binding_or_sha_rejects_without_read(self):
        first = self.create()
        for field in ("binding", "readback_sha256"):
            with self.subTest(field=field):
                bad = copy.deepcopy(first)
                if field == "binding": bad[field]["run_id"] = "different"
                else: bad[field] = "0" * 64
                reader = trial.MemoryS3(role="reader", objects=self.store.objects)
                result = p.verify_pinned(reader, self.req, bad)
                self.assertEqual(result["reason_code"], "RECEIPT_BINDING_MISMATCH")
                self.assertEqual(reader.calls, [])

    def test_missing_or_null_version_cannot_become_unpinned_qa_read(self):
        first = self.create()
        for version in (None, "null", "bad\nversion"):
            with self.subTest(version=version):
                reader = trial.MemoryS3(role="reader", objects=self.store.objects)
                result = p.verify_pinned(reader, self.req, {**first, "version_id": version})
                self.assertEqual(result["reason_code"], "VERSION_REQUIRED")
                self.assertEqual(reader.calls, [])

    def test_qa_nonexistent_version_fails_safely_without_latest_fallback(self):
        first = self.create()
        reader = trial.MemoryS3(role="reader", objects=self.store.objects)
        result = p.verify_pinned(reader, self.req, {**first, "version_id": "missing-version"})
        self.assertEqual(result["reason_code"], "OBJECT_UNAVAILABLE")
        self.assertEqual(len(reader.calls), 1)
        self.assertIn("VersionId", reader.calls[0])

    def test_all_twelve_rehearsal_cases_match_and_hold(self):
        result = trial.simulate(self.req)
        self.assertTrue(result["all_cases_match"])
        self.assertEqual(len(result["cases"]), 12)
        for case in result["cases"]:
            self.held(case["receipt"])
        self.assertEqual(len(result["main_fake_store_versions"]), 1)

    def test_bundle_has_exact_source_plan_artifact_bytes_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "bundle"
            with patch("socket.create_connection", side_effect=AssertionError("NO_NETWORK")):
                result = trial.rehearse(output, "b" * 40, PLAN)
            index = json.loads((output / "artifact-index.json").read_bytes())
            for row in index["artifacts"]:
                raw = (output / row["path"]).read_bytes()
                self.assertEqual(len(raw), row["bytes"])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row["sha256"])
            self.assertEqual((output / "plan.json").read_bytes(), PLAN.read_bytes())
            for row in index["tool_sources"]:
                self.assertEqual(hashlib.sha256((ROOT / row["path"]).read_bytes()).hexdigest(), row["sha256"])
            before = {f.name: f.read_bytes() for f in output.iterdir()}
            with self.assertRaises(FileExistsError): trial.rehearse(output, "b" * 40, PLAN)
            self.assertEqual(before, {f.name: f.read_bytes() for f in output.iterdir()})
            self.assertTrue(result["all_cases_match"])

    def test_cli_runs_with_site_packages_disabled_and_cannot_select_live_mode(self):
        with tempfile.TemporaryDirectory() as temp:
            command = [sys.executable, "-S", str(ROOT / "scripts/dr_storage_trial.py"), "--output", str(Path(temp)/"bundle"), "--source-commit", "b"*40]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["mode"], "SIMULATION_ONLY")
            rejected = subprocess.run(command + ["--live"], capture_output=True, text=True)
            self.assertEqual(rejected.returncode, 2)

    def test_enabled_plan_is_rejected_before_output_is_created(self):
        with tempfile.TemporaryDirectory() as temp:
            enabled = json.loads(PLAN.read_bytes())
            enabled["execute_storage_writes"] = True
            path = Path(temp)/"plan.json"
            path.write_bytes(p.encoded(enabled))
            output = Path(temp)/"bundle"
            with self.assertRaises(ValueError): trial.rehearse(output, "b"*40, path)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
