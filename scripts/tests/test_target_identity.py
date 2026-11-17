"""Offline AWS model/Stubber and failure tests. No real credentials or network."""
import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "aws/lambda"))
sys.path.insert(0, str(ROOT / "scripts"))
import boto3
from botocore.exceptions import (ClientError, NoCredentialsError, ReadTimeoutError,
                                EndpointConnectionError, PartialCredentialsError)
from botocore.stub import Stubber
from dr_precheck import target_identity as ti
from dr_precheck import handlers
from dr_precheck.contract import encoded
from dr_precheck_executor import synthetic_request

NOW = datetime(2026, 11, 10, 6, tzinfo=timezone.utc)
ACCOUNT = "000000000000"
RESPONSES = {
    "sts": {"Account": ACCOUNT, "Arn": f"arn:aws:sts::{ACCOUNT}:assumed-role/synthetic-role/session", "UserId": "EXCLUDED_USER_ID"},
    "rds": {"DBInstances": [{"DBInstanceIdentifier": "synthetic-osaka-replica",
                             "DBInstanceArn": f"arn:aws:rds:ap-northeast-3:{ACCOUNT}:db:synthetic-osaka-replica",
                             "MasterUsername": "EXCLUDED_USERNAME"}]},
    "eks": {"cluster": {"name": "synthetic-osaka-eks",
                        "arn": f"arn:aws:eks:ap-northeast-3:{ACCOUNT}:cluster/synthetic-osaka-eks",
                        "endpoint": "https://EXCLUDED_ENDPOINT"}},
}


class FakeClient:
    def __init__(self, service, responses, calls, errors):
        self.service, self.responses, self.calls, self.errors = service, responses, calls, errors
        self.closed = False

    def __getattr__(self, name):
        if name != ti.OPERATIONS[self.service]:
            raise AssertionError("Unexpected AWS operation")
        def call(**kwargs):
            self.calls.append((self.service, name, kwargs))
            if self.service in self.errors:
                raise self.errors[self.service]
            return copy.deepcopy(self.responses[self.service])
        return call

    def close(self):
        self.closed = True


class IdentityCollectorTests(unittest.TestCase):
    def setUp(self):
        request = synthetic_request("identity-test")
        self.request = {key: request[key] for key in ("run_id", "target", "plan_ref")}
        self.responses = copy.deepcopy(RESPONSES)
        self.calls, self.clients, self.errors = [], [], {}

    def factory(self, service, region):
        self.assertEqual(region, "ap-northeast-3")
        client = FakeClient(service, self.responses, self.calls, self.errors)
        self.clients.append(client)
        return client

    def collect(self):
        return ti.collect_target_identity(self.request, client_factory=self.factory, clock=lambda: NOW)

    def test_three_scoped_reads_only_and_no_business_pass(self):
        result = self.collect()
        self.assertEqual(self.calls, [("sts", "get_caller_identity", {}),
                         ("rds", "describe_db_instances", {"DBInstanceIdentifier": "synthetic-osaka-replica"}),
                         ("eks", "describe_cluster", {"name": "synthetic-osaka-eks"})])
        self.assertTrue(result["collection_complete"])
        self.assertEqual(result["execution_gate"], "HOLD")
        self.assertFalse(result["recovery_authorized"])
        self.assertNotIn("status", result)
        self.assertNotIn("PASS", encoded(result).decode())
        self.assertTrue(all(x.closed for x in self.clients))
        self.assertEqual(result["target"], self.request["target"])
        self.assertEqual(result["plan_ref"], self.request["plan_ref"])

    def test_response_allowlist_omits_unused_fields_and_errors(self):
        result = self.collect()
        self.assertNotIn("EXCLUDED", encoded(result).decode())
        for service, observation in result["observations"].items():
            self.assertEqual(set(observation["data"]), set(ti.FIELDS[service]))

    def test_observed_mismatches_preserved_for_predicate(self):
        self.responses["rds"]["DBInstances"][0]["DBInstanceArn"] = "arn:aws:rds:ap-northeast-2:111111111111:db:different-db"
        self.responses["eks"]["cluster"]["name"] = "different-cluster"
        result = self.collect()
        self.assertTrue(result["collection_complete"])  # observed != matches/approved
        self.assertEqual(result["observations"]["eks"]["data"]["name"], "different-cluster")
        self.assertIn("111111111111", result["observations"]["rds"]["data"]["DBInstanceArn"])
        self.assertEqual(result["execution_gate"], "HOLD")

    def test_wrong_sts_account_or_arn_stops_further_reads_preserving_fact(self):
        for field, value in (("Account", "111111111111"), ("Arn", "arn:aws:iam::111111111111:root")):
            with self.subTest(field=field):
                self.responses = copy.deepcopy(RESPONSES)
                self.responses["sts"][field] = value
                self.calls.clear()
                result = self.collect()
                self.assertEqual(len(self.calls), 1)
                self.assertEqual(result["observations"]["sts"]["data"][field], value)
                self.assertEqual(result["observations"]["rds"]["query_state"], "NOT_QUERIED")
                self.assertFalse(result["collection_complete"])

    def test_sts_failure_or_missing_arn_is_never_sts_only_pass(self):
        self.errors["sts"] = NoCredentialsError()
        result = self.collect()
        self.assertEqual(result["observations"]["sts"]["reason_code"], "CREDENTIALS_UNAVAILABLE")
        self.assertEqual(len(self.calls), 1)
        self.errors.clear()
        del self.responses["sts"]["Arn"]
        result = self.collect()
        self.assertEqual(result["observations"]["sts"]["data"], {"Account": ACCOUNT})
        self.assertEqual(result["observations"]["sts"]["query_state"], "INVALID_RESPONSE")
        self.assertEqual(result["observations"]["eks"]["query_state"], "NOT_QUERIED")

    def test_rds_failure_preserves_sts_and_queries_eks(self):
        self.errors["rds"] = ClientError({"Error": {"Code": "AccessDenied", "Message": "SECRET_TOKEN"}}, "DescribeDBInstances")
        result = self.collect()
        self.assertEqual(result["observations"]["rds"]["reason_code"], "ACCESS_DENIED")
        self.assertEqual(result["observations"]["eks"]["query_state"], "OBSERVED")
        self.assertEqual(len(self.calls), 3)
        self.assertNotIn("SECRET_TOKEN", encoded(result).decode())
        self.assertTrue(all(x.closed for x in self.clients))

    def test_error_classes_are_safe_and_retry_hint_does_not_retry(self):
        cases = [("DBInstanceNotFound", "NOT_FOUND", False), ("ExpiredToken", "AUTHENTICATION_FAILED", False),
                 ("ThrottlingException", "THROTTLED", True), ("ServerException", "SERVICE_UNAVAILABLE", True),
                 ("SECRET_CODE", "QUERY_FAILED", False)]
        for code, expected, retryable in cases:
            with self.subTest(code=code):
                self.calls.clear()
                self.errors["eks"] = ClientError({"Error": {"Code": code, "Message": "SECRET_TOKEN"}}, "DescribeCluster")
                result = self.collect()
                item = result["observations"]["eks"]
                self.assertEqual((item["reason_code"], item["retryable"]), (expected, retryable))
                self.assertIsNone(item["observed_at_utc"])
                self.assertEqual(len(self.calls), 3)
                self.assertNotIn("SECRET", encoded(result).decode())

    def test_sdk_timeouts_connection_and_credentials_are_classified(self):
        errors = [(ReadTimeoutError(endpoint_url="https://SECRET"), "TIMEOUT"),
                  (EndpointConnectionError(endpoint_url="https://SECRET"), "CONNECTION_FAILED"),
                  (PartialCredentialsError(provider="SECRET", cred_var="SECRET"), "CREDENTIALS_UNAVAILABLE"),
                  (RuntimeError("SECRET"), "QUERY_FAILED")]
        for error, expected in errors:
            with self.subTest(expected=expected):
                self.errors["rds"] = error
                item = self.collect()["observations"]["rds"]
                self.assertEqual(item["reason_code"], expected)
                self.assertNotIn("SECRET", encoded(item).decode())

    def test_client_creation_failure_is_sanitized(self):
        def factory(service, region):
            if service == "rds":
                raise RuntimeError("SECRET_TOKEN")
            return self.factory(service, region)
        result = ti.collect_target_identity(self.request, client_factory=factory, clock=lambda: NOW)
        self.assertEqual(result["observations"]["rds"]["query_state"], "QUERY_FAILED")
        self.assertEqual(result["observations"]["eks"]["query_state"], "OBSERVED")
        self.assertNotIn("SECRET", encoded(result).decode())

    def test_missing_or_malformed_response_keeps_usable_fields(self):
        for body in (None, {}, {"cluster": []}, {"cluster": {"name": "synthetic-osaka-eks", "arn": "https://SECRET"}}):
            with self.subTest(body=body):
                self.responses["eks"] = body
                result = self.collect()
                self.assertFalse(result["collection_complete"])
                self.assertEqual(result["observations"]["eks"]["query_state"], "INVALID_RESPONSE")
                self.assertNotIn("SECRET", encoded(result).decode())
        self.assertEqual(result["observations"]["eks"]["data"], {"name": "synthetic-osaka-eks"})

    def test_zero_or_multiple_rds_instances_cannot_be_assumed_target(self):
        for value in ([], [RESPONSES["rds"]["DBInstances"][0]] * 2, "SECRET"):
            self.responses["rds"] = {"DBInstances": value}
            item = self.collect()["observations"]["rds"]
            self.assertEqual(item["query_state"], "INVALID_RESPONSE")
            self.assertEqual(item["data"], {})

    def test_invalid_request_rejected_before_any_client(self):
        bads = [None, {}, {**self.request, "endpoint_url": "https://SECRET"},
                {**self.request, "plan_ref": "SECRET\nTOKEN"},
                {**self.request, "target": {**self.request["target"], "region": "ap-northeast-2"}},
                {**self.request, "target": {**self.request["target"], "db_instance_id": "x;mutation"}}]
        for request in bads:
            with self.subTest(request=request), self.assertRaisesRegex(ValueError, "INVALID_IDENTITY_REQUEST"):
                ti.collect_target_identity(request, client_factory=self.factory)
        self.assertEqual(self.calls, [])

    def test_reinvocation_requeries_and_timestamps_advance(self):
        ticks = iter(NOW + timedelta(seconds=i) for i in range(30))
        one = ti.collect_target_identity(self.request, client_factory=self.factory, clock=lambda: next(ticks))
        two = ti.collect_target_identity(self.request, client_factory=self.factory, clock=lambda: next(ticks))
        self.assertEqual(len(self.calls), 6)
        self.assertLess(one["collected_at_utc"], two["started_at_utc"])
        for observation in one["observations"].values():
            self.assertLess(observation["started_at_utc"], observation["observed_at_utc"])
            self.assertLess(observation["observed_at_utc"], observation["completed_at_utc"])

    def test_standalone_lambda_handler_returns_observations_without_storage(self):
        with patch.object(ti, "aws_client", side_effect=self.factory), patch.object(handlers, "configured_store", side_effect=AssertionError("No storage")):
            result = handlers.target_identity_handler(self.request, None)
        self.assertTrue(result["collection_complete"])
        self.assertEqual(result["execution_gate"], "HOLD")
        with self.assertRaisesRegex(RuntimeError, "^DR_PRECHECK_TASK_FAILED$"):
            handlers.target_identity_handler({**self.request, "secret": "SECRET"}, None)


class SdkBoundaryTests(unittest.TestCase):
    # Keep SDK model verification separate from Fake behavior tests.
    setUp = IdentityCollectorTests.setUp

    def test_real_sdk_models_and_exact_parameters_via_stubber(self):
        clients, stubbers = {}, []
        for service in ti.OPERATIONS:
            client = boto3.client(service, region_name=ti.REGION, aws_access_key_id="synthetic", aws_secret_access_key="synthetic")
            self.addCleanup(client.close)
            clients[service] = client
            stub = Stubber(client)
            params = {} if service == "sts" else ({"DBInstanceIdentifier": "synthetic-osaka-replica"} if service == "rds" else {"name": "synthetic-osaka-eks"})
            stub.add_response(ti.OPERATIONS[service], RESPONSES[service], params)
            stub.activate()
            self.addCleanup(stub.deactivate)
            stubbers.append(stub)
        result = ti.collect_target_identity(self.request, client_factory=lambda service, region: clients[service])
        self.assertTrue(result["collection_complete"])
        for stub in stubbers:
            stub.assert_no_pending_responses()

    def test_production_client_factory_pins_region_endpoint_timeout_and_retry(self):
        with patch.dict("os.environ", {"AWS_ENDPOINT_URL": "https://SECRET", "AWS_STS_REGIONAL_ENDPOINTS": "legacy"}), patch("boto3.Session") as session:
            for service in ti.OPERATIONS:
                ti.aws_client(service, ti.REGION)
                kwargs = session.return_value.client.call_args.kwargs
                self.assertEqual(kwargs["region_name"], ti.REGION)
                self.assertEqual(kwargs["endpoint_url"], f"https://{service}.{ti.REGION}.amazonaws.com")
                config = kwargs["config"]
                self.assertEqual((config.connect_timeout, config.read_timeout), (3, 5))
                self.assertEqual(config.retries["total_max_attempts"], 1)
                self.assertTrue(config.ignore_configured_endpoint_urls)


if __name__ == "__main__":
    unittest.main()
