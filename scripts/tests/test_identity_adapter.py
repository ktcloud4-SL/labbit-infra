"""Offline integration of imported predicates, real collector code and durable tasks."""
import copy
from datetime import timedelta
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "aws/lambda"), str(ROOT / "scripts")]
from dr_precheck import contract as c, handlers as h, identity_adapter as a, workflow as w
from dr_precheck.storage import FileStore, S3Store, ConflictError
from dr_precheck.target_identity import collect_target_identity
import package_dr_precheck as packager
from dr_preflight_contract import preflight_contract as offline_contract
import test_target_identity as identity_fixture
import test_dr_precheck_executor as workflow_fixture

NOW = identity_fixture.NOW


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.fixture = identity_fixture.IdentityCollectorTests()
        self.fixture.setUp()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = FileStore(self.temp.name)
        self.request = {**self.fixture.request, "mode": "READ_ONLY", "max_age_seconds": 300}
        self.handle = w.begin(self.request, "integration-one", self.store, now=NOW)["run"]
        self.manifest = w.manifest_for(self.handle, self.store)

    def collector(self, request, **kwargs):
        return collect_target_identity(request, client_factory=self.fixture.factory, clock=lambda: NOW)

    def run_check(self):
        return w.check_and_record(self.handle, "TARGET_IDENTITY", self.store, now=NOW, identity_collector=self.collector)

    def finish(self):
        for check in c.CHECKS:
            w.check_and_record(self.handle, check, self.store, now=NOW, identity_collector=self.collector)
        return w.finalize(self.handle, self.store, now=NOW)["report"]

    def test_collector_to_imported_predicate_canonical_evidence_and_final_hold(self):
        result = self.run_check()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["target"], self.request["target"])
        raw = self.store.get("identity-test/evidence/TARGET_IDENTITY.json")
        self.assertEqual(result["evidence"]["sha256"], c.digest(raw))
        snapshot = json.loads(raw)
        self.assertEqual(snapshot["plan_ref"], self.request["plan_ref"])
        self.assertEqual(a.review_bytes(raw, self.manifest, now=NOW)["status"], "PASS")
        report = self.finish()
        self.assertEqual(report["checks"][0]["status"], "PASS")
        self.assertEqual([x["status"] for x in report["checks"]][1:], ["NOT_VERIFIED"] * 2)
        self.assertEqual(report["mode"], "READ_ONLY")
        self.assertEqual(report["execution_gate"], "HOLD")
        self.assertFalse(report["recovery_authorized"])
        self.assertEqual(report["precheck_status"], "HOLD")

    def test_query_failure_is_recorded_without_synthetic_success(self):
        self.fixture.errors["rds"] = TimeoutError("SECRET_TOKEN")
        result = self.run_check()
        self.assertEqual(result["status"], "NOT_VERIFIED")
        raw = self.store.get("identity-test/evidence/TARGET_IDENTITY.json")
        snapshot = json.loads(raw)
        self.assertEqual(snapshot["observations"]["rds"]["reason_code"], "TIMEOUT")
        self.assertEqual(snapshot["observations"]["eks"]["query_state"], "OBSERVED")
        self.assertNotIn("SECRET_TOKEN", raw.decode())

    def test_partial_response_mismatch_preserved_even_with_missing_other_query(self):
        self.fixture.responses["rds"]["DBInstances"][0]["DBInstanceIdentifier"] = "wrong-db"
        del self.fixture.responses["rds"]["DBInstances"][0]["DBInstanceArn"]
        self.fixture.errors["eks"] = TimeoutError()
        self.assertEqual(self.run_check()["status"], "FAIL")
        self.assertEqual(self.finish()["checks"][0]["status"], "FAIL")

    def test_sts_mismatch_is_fail_and_rds_eks_not_queried(self):
        self.fixture.responses["sts"]["Account"] = "111111111111"
        result = self.run_check()
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(self.fixture.calls), 1)

    def test_valid_eks_underscore_and_100_character_plan_is_supported(self):
        for name in ("valid_cluster", "c" * 100):
            target = {**self.manifest["target"], "eks_cluster_name": name}
            manifest = {**self.manifest, "target": target}
            self.fixture.responses["eks"]["cluster"].update(name=name, arn=f"arn:aws:eks:ap-northeast-3:000000000000:cluster/{name}")
            claim, raw = a.collect_and_judge(manifest, collector=self.collector, now=lambda: NOW)
            self.assertEqual(claim["status"], "PASS")
            self.assertEqual(a.review_bytes(raw, manifest, now=NOW)["status"], "PASS")
            claims = [{**claim, "check_id": check, "source": c.SOURCES[check],
                       "evidence": {"ref": "synthetic/bytes", "sha256": "a" * 64}}
                      for check in c.CHECKS]
            reviewed = offline_contract.review({"run_id": claim["run_id"], "target": target, "checks": claims},
                                               now_utc=c.stamp(NOW), max_age_seconds=300)
            self.assertEqual(reviewed["contract_review"], "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW")
            self.assertEqual(reviewed["execution_gate"], "HOLD")

    def test_cross_account_source_rejected_before_any_queries(self):
        request = copy.deepcopy(self.request)
        request["target"]["source_db_arn"] = "arn:aws:rds:ap-northeast-2:111111111111:db:source"
        with self.assertRaises(ValueError):
            w.begin(request, "other", self.store, now=NOW)
        self.assertEqual(self.fixture.calls, [])

    def test_snapshot_binding_mismatch_cannot_be_relabelled_as_current_run(self):
        for key, value in (("run_id", "different-run"), ("plan_ref", "different-plan"), ("target", {})):
            snapshot = self.collector(self.fixture.request)
            snapshot[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "IDENTITY_CONTEXT_MISMATCH"):
                a.normalize(snapshot, self.manifest)

    def test_oldest_query_timestamp_is_used_and_rechecked_at_finalize(self):
        snapshot = self.collector(self.fixture.request)
        oldest = c.stamp(NOW - timedelta(seconds=290))
        snapshot["started_at_utc"] = oldest
        snapshot["observations"]["sts"].update(started_at_utc=oldest, observed_at_utc=oldest, completed_at_utc=oldest)
        with patch.object(a, "collect_target_identity", return_value=snapshot):
            value = w.check_and_record(self.handle, "TARGET_IDENTITY", self.store, now=NOW)
        self.assertEqual(value["observed_at_utc"], oldest)
        self.assertEqual(value["status"], "PASS")
        result = w.finalize(self.handle, self.store, now=NOW + timedelta(seconds=11))["report"]
        self.assertEqual(result["checks"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(result["evidence_review"], "HOLD")

    def test_bad_or_future_timestamps_do_not_hide_a_confirmed_mismatch(self):
        for mismatch in (False, True):
            snapshot = self.collector(self.fixture.request)
            snapshot["observations"]["eks"]["observed_at_utc"] = "SECRET_TOKEN"
            if mismatch:
                snapshot["observations"]["rds"]["data"]["DBInstanceIdentifier"] = "wrong-db"
            safe = a.normalize(snapshot, self.manifest)
            result = a.verdict(safe, self.manifest, NOW)
            self.assertEqual(result["status"], "FAIL" if mismatch else "NOT_VERIFIED")
            self.assertNotIn("SECRET_TOKEN", c.encoded(safe).decode())
        snapshot = self.collector(self.fixture.request)
        snapshot["collected_at_utc"] = c.stamp(NOW + timedelta(seconds=1))
        self.assertEqual(a.verdict(a.normalize(snapshot, self.manifest), self.manifest, NOW)["status"], "NOT_VERIFIED")

    def test_provider_extras_and_reason_text_never_reach_storage(self):
        snapshot = self.collector(self.fixture.request)
        snapshot["raw_error"] = "SECRET_TOKEN"
        snapshot["observations"]["rds"]["data"]["Endpoint"] = "SECRET_TOKEN"
        snapshot["observations"]["rds"]["reason_code"] = "SECRET_TOKEN"
        safe = a.normalize(snapshot, self.manifest)
        self.assertNotIn("SECRET_TOKEN", c.encoded(safe).decode())
        self.assertEqual(safe["observations"]["rds"]["reason_code"], "QUERY_FAILED")

    def test_failed_state_cannot_smuggle_complete_successful_data(self):
        snapshot = self.collector(self.fixture.request)
        snapshot["observations"]["rds"]["query_state"] = "QUERY_FAILED"
        safe = a.normalize(snapshot, self.manifest)
        self.assertEqual(safe["observations"]["rds"]["data"], {})
        self.assertEqual(a.verdict(safe, self.manifest, NOW)["status"], "NOT_VERIFIED")

    def test_read_only_requires_plan_ttl_and_cannot_use_custom_or_simulation_probe(self):
        for key, value in (("scenario", "all-pass"), ("max_age_seconds", None), ("plan_ref", None), ("mode", "UNKNOWN")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                w.begin({**self.request, key: value}, "x", self.store, now=NOW)
        with self.assertRaises(ValueError):
            w.check_and_record(self.handle, "TARGET_IDENTITY", self.store, now=NOW, probe=w.synthetic_probe)

    def test_retry_reuses_record_but_new_execution_requires_new_run(self):
        first = self.run_check()
        count = len(self.fixture.calls)
        self.assertEqual(first, self.run_check())
        self.assertEqual(len(self.fixture.calls), count)
        with self.assertRaises(ConflictError):
            w.begin(self.request, "other-owner", self.store, now=NOW)

    def test_storage_failure_never_returns_success_and_partial_write_is_not_overwritten(self):
        real = self.store.put_once
        def fail_claim(key, raw):
            if "/checks/" in key:
                raise OSError("SECRET_TOKEN")
            return real(key, raw)
        with patch.object(self.store, "put_once", side_effect=fail_claim), self.assertRaises(OSError):
            self.run_check()
        raw = self.store.get("identity-test/evidence/TARGET_IDENTITY.json")
        self.fixture.errors["rds"] = TimeoutError()
        with self.assertRaises(ConflictError):
            self.run_check()
        self.assertEqual(self.store.get("identity-test/evidence/TARGET_IDENTITY.json"), raw)

    def test_false_pass_claim_is_rejudged_from_stored_evidence(self):
        self.fixture.responses["eks"]["cluster"]["name"] = "wrong-cluster"
        self.run_check()
        path = Path(self.temp.name) / "identity-test/checks/TARGET_IDENTITY.json"
        record = json.loads(path.read_bytes())
        record["claim"].update(status="PASS", reason_code="SNAPSHOT_FIELDS_CONSISTENT_ONLY")
        path.write_bytes(c.encoded(record))
        result = self.finish()
        self.assertEqual(result["checks"][0]["status"], "FAIL")
        self.assertEqual(result["evidence_review"], "HOLD")

    def test_unimplemented_live_check_claim_cannot_be_relabelled_pass(self):
        self.finish()
        for check in c.CHECKS[1:]:
            path = Path(self.temp.name) / f"identity-test/checks/{check}.json"
            record = json.loads(path.read_bytes())
            record["claim"].update(status="PASS", reason_code="CLAIMED_PASS", observed_at_utc=c.stamp(NOW))
            path.write_bytes(c.encoded(record))
        result = w.finalize(self.handle, self.store, now=NOW)["report"]
        self.assertEqual([x["status"] for x in result["checks"]][1:], ["NOT_VERIFIED"] * 2)
        self.assertEqual(result["execution_gate"], "HOLD")
        self.assertEqual(result["precheck_status"], "HOLD")

    def test_evidence_deletion_or_corruption_or_noncanonical_json_holds(self):
        self.run_check()
        path = Path(self.temp.name) / "identity-test/evidence/TARGET_IDENTITY.json"
        original = path.read_bytes()
        for bad in (b"tampered", json.dumps(json.loads(original)).encode()):
            path.write_bytes(bad)
            result = w.finalize(self.handle, self.store, now=NOW)["report"]
            self.assertEqual(result["checks"][0]["status"], "FAIL")
        path.unlink()
        result = w.finalize(self.handle, self.store, now=NOW)["report"]
        self.assertEqual(result["checks"][0]["status"], "NOT_VERIFIED")

    def test_actual_asl_and_lambda_handlers_use_read_only_adapter_with_fake_aws_s3(self):
        s3 = workflow_fixture.FakeS3()
        interpreter = workflow_fixture.WorkflowDefinitionTests()
        with patch.object(h, "configured_store", side_effect=lambda: S3Store(s3, "synthetic-dr-evidence", "precheck")), patch.object(a, "collect_target_identity", side_effect=self.collector), patch.object(w, "utcnow", return_value=NOW):
            end, result = interpreter.execute_asl(self.request)
        self.assertEqual(end, "Held")
        self.assertEqual(result["summary"]["report"]["checks"][0]["status"], "PASS")
        self.assertEqual(result["summary"]["report"]["execution_gate"], "HOLD")

    def test_all_pass_simulation_still_holds_and_does_not_call_aws(self):
        with patch.object(a, "collect_target_identity", side_effect=AssertionError("No live calls")):
            request = {**self.fixture.request, "run_id": "all-pass-hold", "scenario": "all-pass", "max_age_seconds": 300}
            handle = w.begin(request, "simulation", self.store, now=NOW)["run"]
            for check in c.CHECKS:
                w.check_and_record(handle, check, self.store, now=NOW)
            result = w.finalize(handle, self.store, now=NOW)["report"]
        self.assertTrue(all(x["status"] == "PASS" for x in result["checks"]))
        self.assertEqual(result["execution_gate"], "HOLD")
        self.assertFalse(result["recovery_authorized"])

    def test_zip_contains_predicate_and_executes_read_only_tasks_in_isolated_process(self):
        folder = ROOT / ".local/adapter-zip-test" / uuid.uuid4().hex
        self.addCleanup(lambda: shutil.rmtree(folder, ignore_errors=True))
        archive = packager.build(folder / "lambda.zip")["archive"]
        snapshot = self.collector(self.fixture.request)
        script = """
import sys,json
sys.path.insert(0,sys.argv[1])
from unittest.mock import patch
from dr_precheck import handlers as h
from dr_precheck.storage import FileStore
request=json.loads(sys.argv[2]); snapshot=json.loads(sys.argv[3])
with patch('dr_precheck.handlers.configured_store',return_value=FileStore(sys.argv[4])), patch('dr_precheck.identity_adapter.collect_target_identity',return_value=snapshot):
 run=h.begin_handler({'request':request,'execution_id':'zip'},None)['run']
 claim=h.check_handler({'run':run,'check_id':'TARGET_IDENTITY'},None)
 report=h.finalize_handler({'run':run},None)['report']
 assert claim['status']=='PASS',claim
 assert report['execution_gate']=='HOLD' and report['recovery_authorized'] is False
 print('ZIP_READ_ONLY_ADAPTER_HOLD_OK')
"""
        # Use real current time for the isolated final review, not the historical fixture time.
        def current_collector(request, **kwargs):
            return collect_target_identity(request, client_factory=self.fixture.factory)
        snapshot = current_collector(self.fixture.request)
        result = subprocess.run([sys.executable, "-I", "-c", script, archive, json.dumps(self.request), json.dumps(snapshot), str(folder / "records")], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ZIP_READ_ONLY_ADAPTER_HOLD_OK", result.stdout)


if __name__ == "__main__":
    unittest.main()
