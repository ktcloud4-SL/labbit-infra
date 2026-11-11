"""Read-only RDS/CloudWatch, explicit policy, evidence and HOLD regressions."""
import copy
from datetime import timedelta
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "aws/lambda"), str(ROOT / "scripts")]
from dr_precheck import contract as c, workflow as w, replica_metadata as r
from dr_precheck.storage import FileStore
from dr_precheck_executor import synthetic_request
import test_target_identity as identity

NOW = identity.NOW


class ReplicaTests(unittest.TestCase):
    def setUp(self):
        self.request = {**{k: v for k, v in synthetic_request("replica-test").items() if k != "scenario"},
                        "mode": "READ_ONLY", "max_age_seconds": 300,
                        "replica_policy": {"max_lag_seconds": 15, "max_observation_age_seconds": 180}}
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.store = FileStore(self.temp.name)
        self.handle = w.begin(self.request, "test-execution", self.store, now=NOW)["run"]
        self.manifest = w.manifest_for(self.handle, self.store)
        self.responses = copy.deepcopy(identity.RESPONSES)
        self.responses["rds"]["DBInstances"][0].update(
            Engine="postgres", DBInstanceStatus="available",
            ReadReplicaSourceDBInstanceIdentifier=self.request["target"]["source_db_arn"])
        self.responses["cloudwatch"] = {"Label": "ReplicaLag", "Datapoints": [
            {"Timestamp": NOW - timedelta(seconds=30), "Maximum": 2.0, "Unit": "Seconds"}]}
        self.calls, self.closed, self.errors = [], [], {}

    def factory(self, service, region):
        self.assertEqual(region, "ap-northeast-3")
        test = self
        class Client:
            def __getattr__(self, operation):
                def call(**params):
                    test.calls.append((service, operation, params))
                    if service in test.errors: raise test.errors[service]
                    return copy.deepcopy(test.responses[service])
                return call
            def close(self): test.closed.append(service)
        return Client()

    def collector(self, request, **kwargs):
        return r.collect_replica_metadata(request, client_factory=self.factory, clock=lambda: NOW)

    def collect(self):
        return self.collector(r.request_for(self.manifest))

    def assess(self):
        return r.collect_and_judge(self.manifest, now=lambda: NOW, collector=self.collector)

    def test_real_collector_predicate_evidence_and_hold(self):
        claim = w.check_and_record(self.handle, "OSAKA_REPLICA_METADATA", self.store, now=NOW, replica_collector=self.collector)
        self.assertEqual(claim["status"], "PASS")
        self.assertEqual(claim["target"], self.request["target"])
        raw = self.store.get("replica-test/evidence/OSAKA_REPLICA_METADATA.json")
        self.assertEqual(c.digest(raw), claim["evidence"]["sha256"])
        self.assertEqual(r.review_bytes(raw, self.manifest, now=NOW)["status"], "PASS")
        report = w.finalize(self.handle, self.store, now=NOW)["report"]
        self.assertEqual(report["checks"][1]["status"], "PASS")
        self.assertEqual(report["execution_gate"], "HOLD")
        self.assertFalse(report["recovery_authorized"])
        self.assertEqual(set(self.closed), {"sts", "rds", "cloudwatch"})
        metric_call = self.calls[2]
        self.assertEqual(metric_call[:2], ("cloudwatch", "get_metric_statistics"))
        self.assertEqual(metric_call[2]["Dimensions"], [{"Name": "DBInstanceIdentifier", "Value": self.request["target"]["db_instance_id"]}])
        self.assertEqual(metric_call[2]["Statistics"], ["Maximum"])

    def test_sts_mismatch_or_query_failure_prevents_other_queries(self):
        self.responses["sts"]["Account"] = "111111111111"
        self.assertEqual(self.assess()[0]["status"], "FAIL")
        self.assertEqual(len(self.calls), 1)
        self.calls.clear(); self.errors["sts"] = TimeoutError("SECRET_TOKEN")
        self.assertEqual(self.assess()[0]["status"], "NOT_VERIFIED")
        self.assertEqual(len(self.calls), 1)

    def test_asl_handlers_connect_both_collectors_and_delivery_remains_unverified(self):
        import test_dr_precheck_executor as asl
        from dr_precheck import handlers as h, identity_adapter as adapter, target_identity as ti
        original = r.collect_replica_metadata
        with patch.object(h, "configured_store", return_value=self.store), patch.object(w, "utcnow", return_value=NOW), \
             patch.object(adapter, "collect_target_identity", side_effect=lambda request, **kw: ti.collect_target_identity(request, client_factory=self.factory, clock=lambda: NOW)), \
             patch.object(r, "collect_replica_metadata", side_effect=lambda request, **kw: original(request, client_factory=self.factory, clock=lambda: NOW)):
            state, data = asl.WorkflowDefinitionTests().execute_asl({**self.request, "run_id": "both-collectors"})
        self.assertEqual(state, "Held")
        report = data["summary"]["report"]
        self.assertEqual([x["status"] for x in report["checks"]], ["PASS", "PASS", "NOT_VERIFIED"])
        self.assertEqual(report["execution_gate"], "HOLD")
        self.assertFalse(report["recovery_authorized"])

    def test_rds_failure_still_reads_cloudwatch_and_verified_lag_failure_is_not_hidden(self):
        self.errors["rds"] = TimeoutError("SECRET_TOKEN")
        self.assertEqual(self.assess()[0]["status"], "NOT_VERIFIED")
        self.responses["cloudwatch"]["Datapoints"][0]["Maximum"] = 60
        claim, raw = self.assess()
        self.assertEqual(claim["status"], "FAIL")
        self.assertNotIn(b"SECRET_TOKEN", raw)
        self.assertEqual(self.calls[-1][0], "cloudwatch")

    def test_partial_known_source_conflict_is_preserved_when_metric_fails(self):
        self.responses["rds"]["DBInstances"] = [{"ReadReplicaSourceDBInstanceIdentifier": "arn:aws:rds:ap-northeast-2:000000000000:db:wrong"}]
        self.errors["cloudwatch"] = PermissionError("SECRET_TOKEN")
        self.assertEqual(self.assess()[0]["status"], "FAIL")

    def test_latest_invalid_or_negative_point_does_not_fall_back_to_old_healthy_sample(self):
        for value in (-1, float("nan"), float("inf"), True, None):
            self.responses["cloudwatch"]["Datapoints"].append({"Timestamp": NOW, "Maximum": value, "Unit": "Seconds"})
            claim, raw = self.assess()
            self.assertEqual(claim["status"], "NOT_VERIFIED")
            self.responses["cloudwatch"]["Datapoints"].pop()
            json.loads(raw)

    def test_missing_duplicate_future_stale_metric_never_passes(self):
        original = copy.deepcopy(self.responses["cloudwatch"])
        for points in ([], original["Datapoints"] * 2,
                       [{"Timestamp": NOW + timedelta(seconds=1), "Maximum": 0, "Unit": "Seconds"}],
                       [{"Timestamp": NOW - timedelta(seconds=181), "Maximum": 0, "Unit": "Seconds"}]):
            self.responses["cloudwatch"]["Datapoints"] = points
            self.assertEqual(self.assess()[0]["status"], "NOT_VERIFIED")

    def test_wrong_label_or_unit_is_fail(self):
        self.responses["cloudwatch"]["Label"] = "CPUUtilization"
        self.assertEqual(self.assess()[0]["status"], "FAIL")
        self.responses["cloudwatch"]["Label"] = "ReplicaLag"
        self.responses["cloudwatch"]["Datapoints"][0]["Unit"] = "Milliseconds"
        self.assertEqual(self.assess()[0]["status"], "FAIL")

    def test_naive_or_string_metric_time_is_not_assumed_to_be_local_or_utc(self):
        for timestamp in (NOW.replace(tzinfo=None), c.stamp(NOW)):
            self.responses["cloudwatch"]["Datapoints"][0]["Timestamp"] = timestamp
            self.assertEqual(self.assess()[0]["status"], "NOT_VERIFIED")

    def test_missing_rds_fields_or_multiple_instances_are_unverified(self):
        for records in ([], [{}, {}], [{}]):
            self.responses["rds"]["DBInstances"] = records
            self.assertEqual(self.assess()[0]["status"], "NOT_VERIFIED")

    def test_policy_is_explicit_finite_and_immutable(self):
        for policy in ({}, {"max_lag_seconds": -1, "max_observation_age_seconds": 180},
                       {"max_lag_seconds": float("inf"), "max_observation_age_seconds": 180},
                       {"max_lag_seconds": 15, "max_observation_age_seconds": True}):
            with self.assertRaises(ValueError):w.begin({**self.request, "replica_policy": policy}, "test", self.store)
        changed = {**self.request, "replica_policy": {"max_lag_seconds": 30, "max_observation_age_seconds": 180}}
        with self.assertRaises(Exception):w.begin(changed, "test-execution", self.store)

    def test_context_or_query_parameters_cannot_be_rebound(self):
        snapshot = self.collect(); snapshot["target"] = {}
        with self.assertRaises(ValueError):r.normalize(snapshot, self.manifest)
        snapshot = self.collect(); snapshot["observations"]["cloudwatch"]["parameters"]["Dimensions"][0]["Value"] = "other-db"
        with self.assertRaises(ValueError):r.normalize(snapshot, self.manifest)

    def test_extras_secrets_and_failed_data_not_persisted(self):
        snapshot = self.collect(); snapshot["secret"] = "SECRET_TOKEN"
        snapshot["observations"]["rds"]["data"]["MasterUsername"] = "SECRET_TOKEN"
        safe = r.normalize(snapshot, self.manifest); self.assertNotIn(b"SECRET_TOKEN", c.encoded(safe))
        snapshot["observations"]["rds"]["query_state"] = "QUERY_FAILED"
        safe = r.normalize(snapshot, self.manifest)
        self.assertEqual(safe["observations"]["rds"]["data"], {})
        self.assertEqual(r.verdict(safe, self.manifest, NOW)["status"], "NOT_VERIFIED")

    def test_metric_timestamp_expires_at_finalize_and_false_pass_claim_is_rejudged(self):
        w.check_and_record(self.handle, "OSAKA_REPLICA_METADATA", self.store, now=NOW, replica_collector=self.collector)
        report = w.finalize(self.handle, self.store, now=NOW + timedelta(seconds=151))["report"]
        self.assertEqual(report["checks"][1]["status"], "NOT_VERIFIED")
        path = Path(self.temp.name) / "replica-test/checks/OSAKA_REPLICA_METADATA.json"
        record = json.loads(path.read_bytes());record["claim"]["reason_code"] = "FALSE_PASS"
        path.write_bytes(c.encoded(record))
        self.assertEqual(w.finalize(self.handle, self.store, now=NOW)["report"]["evidence_review"], "HOLD")

    def test_cloudwatch_sdk_model_accepts_exact_scoped_read(self):
        import boto3
        from botocore.stub import Stubber
        client = boto3.client("cloudwatch", region_name="ap-northeast-3", aws_access_key_id="synthetic", aws_secret_access_key="synthetic")
        self.addCleanup(client.close)
        params = r.parameters(r.request_for(self.manifest), NOW)["cloudwatch"]
        params.update(StartTime=c.parse_time(params["StartTime"]), EndTime=c.parse_time(params["EndTime"]))
        with Stubber(client) as stub:
            stub.add_response("get_metric_statistics", self.responses["cloudwatch"], params)
            result = client.get_metric_statistics(**params)
            self.assertEqual(r.metric_data(result)["value"], 2.0)

    def test_production_cloudwatch_factory_uses_monitoring_endpoint_and_pinned_limits(self):
        import os
        from dr_precheck.target_identity import aws_client
        with patch.dict(os.environ, {"AWS_ACCESS_KEY_ID": "synthetic", "AWS_SECRET_ACCESS_KEY": "synthetic",
                                     "AWS_ENDPOINT_URL_CLOUDWATCH": "https://invalid.example"}):
            client = aws_client("cloudwatch", "ap-northeast-3")
            self.addCleanup(client.close)
            self.assertEqual(client.meta.endpoint_url, "https://monitoring.ap-northeast-3.amazonaws.com")
            self.assertEqual(client.meta.region_name, "ap-northeast-3")
            self.assertEqual(client.meta.config.connect_timeout, 3)
            self.assertEqual(client.meta.config.read_timeout, 5)
            self.assertEqual(client.meta.config.retries["total_max_attempts"], 1)


if __name__ == "__main__":unittest.main()
