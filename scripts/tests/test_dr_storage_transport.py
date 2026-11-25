"""Pinned SDK Stubber/in-process HTTP only; never use real credentials or AWS."""
import copy
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/".local/lambda-sdk")]
from botocore.awsrequest import AWSResponse
from botocore.exceptions import ReadTimeoutError
from botocore.response import StreamingBody
from botocore.stub import Stubber
import dr_storage_probe as p
import dr_storage_transport as t

CREDENTIALS = {"access_key_id": "MOCKACCESS", "secret_access_key": "SIMULATED_PRIVATE_SECRET", "session_token": "SIMULATED_PRIVATE_TOKEN"}
METADATA = {"HTTPStatusCode": 200, "RequestId": "MOCK-REQUEST"}


class StorageTransportTests(unittest.TestCase):
    def setUp(self):
        self.req = {"schema_version": "labbit.dr.storage-probe-request.v1", "account_id": p.ACCOUNT,
                    "region": "ap-northeast-3", "bucket": "labbit-osaka-dr-evidence-299311846289-simulation",
                    "trial_id": "simulation-2b", "run_id": "transport-run", "plan_sha256": "a"*64, "source_commit": "b"*40}

    def transport(self, role="writer"):
        with patch("botocore.credentials.CredentialResolver.load_credentials", side_effect=AssertionError("NO_AMBIENT_CREDS")), patch("socket.create_connection", side_effect=AssertionError("NO_NETWORK")):
            value = t.build_transport(self.req, role, CREDENTIALS)
        self.addCleanup(value.close)
        return value

    def identity(self, value, **changes):
        role = f"labbit-dr-evidence-{self.req['trial_id']}-{value.role}"
        response = {"Account": p.ACCOUNT, "Arn": f"arn:aws:sts::{p.ACCOUNT}:assumed-role/{role}/mock-session",
                    "UserId": "MOCKROLEID:mock-session", "ResponseMetadata": copy.deepcopy(METADATA)}
        response.update(changes)
        with Stubber(value._sts) as stub:
            stub.add_response("get_caller_identity", response, {})
            result = value.verify_identity()
            stub.assert_no_pending_responses()
        return result

    def params(self):
        return {"Bucket": self.req["bucket"], "Key": p.binding(self.req, "baseline")["key"], "ExpectedBucketOwner": p.ACCOUNT}

    def put_params(self):
        return {**self.params(), "Body": p.fixture(self.req), "ContentType": "application/json", "IfNoneMatch": "*"}

    def read_response(self, version="mock-version-1"):
        raw = p.fixture(self.req)
        return {"Body": StreamingBody(io.BytesIO(raw), len(raw)), "ContentLength": len(raw), "ContentType": "application/json",
                "ServerSideEncryption": "AES256", "VersionId": version, "ResponseMetadata": copy.deepcopy(METADATA)}

    def test_construction_is_offline_and_ignores_ambient_profile_endpoint_retry_and_proxy(self):
        env = {"AWS_PROFILE": "SIMULATED_MISSING_PROFILE", "AWS_ENDPOINT_URL": "https://invalid.example",
               "AWS_MAX_ATTEMPTS": "9", "AWS_DEFAULT_REGION": "ap-northeast-2", "HTTPS_PROXY": "https://invalid.example", "AWS_DEFAULTS_MODE": "auto"}
        with patch.dict("os.environ", env), patch("botocore.utils.IMDSRegionProvider.provide", side_effect=AssertionError("NO_IMDS")) as imds:
            value = self.transport()
        imds.assert_not_called()
        for client in (value._s3, value._sts):
            config = client.meta.config
            self.assertEqual(config.region_name, "ap-northeast-3")
            self.assertEqual(config.retries, {"mode": "standard", "total_max_attempts": 1})
            self.assertEqual((config.connect_timeout, config.read_timeout), (3, 5))
            self.assertEqual(config.proxies, {})
            self.assertEqual(client.meta.endpoint_url, "https://"+client.meta.service_model.service_name+".ap-northeast-3.amazonaws.com")

    def test_missing_temporary_credentials_role_or_target_reject_before_sdk_setup(self):
        with patch("botocore.session.Session", side_effect=AssertionError("NO_SDK_SETUP")):
            for credentials in ({}, {**CREDENTIALS, "session_token": ""}, {**CREDENTIALS, "profile": "admin"}):
                with self.assertRaises(t.TransportBlocked): t.build_transport(self.req, "writer", credentials)
            with self.assertRaises(t.TransportBlocked): t.build_transport(self.req, "admin", CREDENTIALS)
            with self.assertRaises(ValueError): t.build_transport({**self.req, "region": "ap-northeast-2"}, "writer", CREDENTIALS)

    def test_s3_blocked_before_identity(self):
        value = self.transport()
        with patch.object(value._s3, "put_object", side_effect=AssertionError("NO_S3")):
            with self.assertRaisesRegex(t.TransportBlocked, "IDENTITY_GATE_CLOSED"): value.put_object(**self.put_params())

    def test_exact_assumed_role_identity_once_and_hold_fields(self):
        value = self.transport()
        result = self.identity(value)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["execution_gate"], "HOLD")
        self.assertFalse(result["cloud_verified"])
        self.assertFalse(result["recovery_authorized"])
        self.assertEqual(result["remaining_not_verified"], p.UNVERIFIED)
        with patch.object(value._sts, "get_caller_identity", side_effect=AssertionError("NO_IDENTITY_RETRY")):
            self.assertEqual(value.verify_identity(), result)

    def test_wrong_account_admin_role_or_incoherent_user_session_blocks_all_s3(self):
        for changes in ({"Account": "111111111111"}, {"Arn": f"arn:aws:sts::{p.ACCOUNT}:assumed-role/Admin/mock-session"}, {"UserId": "MOCKROLEID:other-session"}):
            with self.subTest(changes=changes):
                value = self.transport()
                result = self.identity(value, **changes)
                self.assertEqual(result["status"], "FAIL")
                with self.assertRaises(t.TransportBlocked): value.get_object(**self.params())

    def test_identity_query_failure_and_missing_request_evidence_stay_unverified(self):
        value = self.transport()
        with Stubber(value._sts) as stub:
            stub.add_client_error("get_caller_identity", "AccessDenied", "SIMULATED_PRIVATE_RAW")
            result = value.verify_identity()
        self.assertEqual(result["reason_code"], "IDENTITY_QUERY_FAILED")
        self.assertNotIn("SIMULATED_PRIVATE", json.dumps(result))
        value = self.transport()
        self.assertEqual(self.identity(value, ResponseMetadata={})["status"], "NOT_VERIFIED")

    def test_writer_probe_serializes_expected_sdk_parameters_and_preserves_body_hash(self):
        value = self.transport()
        self.identity(value)
        response = self.read_response()
        with Stubber(value._s3) as stub:
            stub.add_response("put_object", {"VersionId": "mock-version-1", "ResponseMetadata": METADATA}, self.put_params())
            stub.add_response("get_object", response, self.params())
            result = p.create_and_verify(value, self.req)
            stub.assert_no_pending_responses()
        self.assertEqual(result["outcome"], "CREATED_VERIFIED")
        self.assertEqual(result["readback_sha256"], p.digest(p.fixture(self.req)))

    def test_qa_requires_pinned_get_and_never_put(self):
        value = self.transport("qa-reader")
        self.identity(value)
        with self.assertRaises(t.TransportBlocked): value.put_object(**self.put_params())
        with self.assertRaises(t.TransportBlocked): value.get_object(**self.params())
        with Stubber(value._s3) as stub:
            params = {**self.params(), "VersionId": "mock-version-1"}
            stub.add_response("get_object", self.read_response(), params)
            body = value.get_object(**params)["Body"]
            body.close()
            stub.assert_no_pending_responses()

    def test_wrong_bucket_key_owner_unconditional_write_or_arbitrary_body_reject_without_sdk(self):
        value = self.transport()
        self.identity(value)
        with patch.object(value._s3, "put_object", side_effect=AssertionError("NO_S3")):
            for field, bad in (("Bucket", "other"), ("Key", "other"), ("ExpectedBucketOwner", "111111111111"), ("IfNoneMatch", None), ("Body", b"SIMULATED_PRIVATE")):
                with self.assertRaises(t.TransportBlocked): value.put_object(**{**self.put_params(), field:bad})

    def test_412_is_sanitized_and_preserved_for_identical_readback(self):
        value = self.transport()
        self.identity(value)
        with Stubber(value._s3) as stub:
            stub.add_client_error("put_object", "PreconditionFailed", "SIMULATED_PRIVATE_RAW", http_status_code=412, expected_params=self.put_params(), response_meta={"RequestId":"MOCK-ERROR"})
            stub.add_response("get_object", self.read_response(), self.params())
            result = p.create_and_verify(value, self.req)
        self.assertEqual(result["outcome"], "EXISTING_IDENTICAL")
        self.assertNotIn("SIMULATED_PRIVATE", json.dumps(result))

    def test_409_timeout_and_second_write_do_not_retry(self):
        for error in ("409", "timeout"):
            value = self.transport()
            self.identity(value)
            if error == "409":
                with Stubber(value._s3) as stub:
                    stub.add_client_error("put_object", "ConditionalRequestConflict", "SIMULATED_PRIVATE_RAW", http_status_code=409, expected_params=self.put_params())
                    result = p.create_and_verify(value, self.req)
                    stub.assert_no_pending_responses()
            else:
                with patch.object(value._s3._endpoint.http_session, "send", side_effect=ReadTimeoutError(endpoint_url="SIMULATED_PRIVATE")) as send:
                    with patch("socket.create_connection", side_effect=AssertionError("NO_NETWORK")):
                        result = p.create_and_verify(value, self.req)
                    self.assertEqual(send.call_count, 1)
            self.assertEqual(result["status"], "NOT_VERIFIED")
            with self.assertRaises(t.TransportBlocked): value.put_object(**self.put_params())
            self.assertNotIn("SIMULATED_PRIVATE", json.dumps(result))

    def test_real_sdk_before_send_hook_blocks_other_region_before_fake_http(self):
        value = self.transport()
        self.identity(value)
        def change_url(request, **_):
            request.url = request.url.replace("ap-northeast-3", "ap-northeast-2")
        value._s3.meta.events.register("request-created.s3.PutObject", change_url)
        with patch.object(value._s3._endpoint.http_session, "send", side_effect=AssertionError("NO_HTTP")) as send:
            result = p.create_and_verify(value, self.req)
        self.assertEqual(result["status"], "NOT_VERIFIED")
        send.assert_not_called()

    def test_identity_snapshots_do_not_share_mutable_evidence(self):
        value = self.transport()
        report = self.identity(value)
        report["remaining_not_verified"].clear()
        self.assertEqual(value.verify_identity()["remaining_not_verified"], p.UNVERIFIED)

    def test_raw_sdk_use_without_authorized_operation_has_no_http_send(self):
        value = self.transport()
        with patch.object(value._s3._endpoint.http_session, "send", side_effect=AssertionError("NO_HTTP")) as send:
            with self.assertRaises(t.TransportBlocked): value._s3.put_object(**self.put_params())
        send.assert_not_called()

    def test_partial_setup_closes_created_client_without_raw_error(self):
        from botocore.session import Session
        actual = Session.create_client
        created = []
        def create(session, service, **kwargs):
            if service == "s3": raise RuntimeError("SIMULATED_PRIVATE")
            client = actual(session, service, **kwargs)
            client.close = Mock(wraps=client.close)
            created.append(client)
            return client
        with patch.object(Session, "create_client", create), patch("socket.create_connection", side_effect=AssertionError("NO_NETWORK")):
            with self.assertRaisesRegex(t.TransportBlocked, "^SDK_CLIENT_SETUP_FAILED$"): t.build_transport(self.req, "writer", CREDENTIALS)
        self.assertEqual(len(created), 1)
        created[0].close.assert_called_once()

    def test_sts_fake_http_timeout_has_one_attempt_and_no_s3(self):
        value = self.transport()
        with patch.object(value._sts._endpoint.http_session, "send", side_effect=ReadTimeoutError(endpoint_url="SIMULATED_PRIVATE")) as send:
            result = value.verify_identity()
        self.assertEqual(send.call_count, 1)
        self.assertEqual(result["status"], "NOT_VERIFIED")
        with self.assertRaises(t.TransportBlocked): value.get_object(**self.params())

    def test_endpoint_scheme_userinfo_port_path_and_query_are_restricted(self):
        guard = t.endpoint_guard("s3", self.req, "writer")
        base = "https://"+self.req["bucket"]+".s3.ap-northeast-3.amazonaws.com/"+self.params()["Key"]
        guard(SimpleNamespace(url=base, method="PUT"))
        for url in (base.replace("https:", "http:"), base.replace("https://", "https://user@"), base.replace(".com/", ".com:444/"), base+"?versionId=x", base+"?uploadId=x", base.replace("storage-fixture.json", "other.json")):
            with self.assertRaises((t.TransportBlocked, ValueError)): guard(SimpleNamespace(url=url, method="PUT"))

    def test_fake_http_503_and_redirect_cannot_send_a_second_request(self):
        class Raw(io.BytesIO):
            def stream(self, *_args, **_kwargs):
                yield self.read()
        for status, body in ((503, b"<Error><Code>SlowDown</Code></Error>"), (301, b"<Error><Code>PermanentRedirect</Code><Region>ap-northeast-2</Region><Endpoint>other.example</Endpoint></Error>")):
            value = self.transport()
            self.identity(value)
            response = AWSResponse("https://s3.ap-northeast-3.amazonaws.com", status,
                                   {"x-amz-request-id":"MOCK-HTTP", "x-amz-bucket-region":"ap-northeast-2"}, Raw(body))
            with patch.object(value._s3._endpoint.http_session, "send", return_value=response) as send:
                with patch("socket.create_connection", side_effect=AssertionError("NO_NETWORK")):
                    result = p.create_and_verify(value, self.req)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(result["status"], "NOT_VERIFIED")

    def test_close_blocks_reuse_and_attempts_both_client_closes(self):
        value = self.transport()
        self.identity(value)
        with patch.object(value._s3, "close", side_effect=OSError("SIMULATED_PRIVATE")) as s3, patch.object(value._sts, "close") as sts:
            result = value.close()
        self.assertTrue(result["client_close_failed"])
        self.assertEqual((s3.call_count, sts.call_count), (1, 1))
        with self.assertRaises(t.TransportBlocked): value.get_object(**self.params())
        with self.assertRaises(t.TransportBlocked): value.verify_identity()

    def test_concurrent_writes_claim_once_even_when_first_result_is_unknown(self):
        value = self.transport()
        self.identity(value)
        barrier = Barrier(2)
        def write():
            barrier.wait(timeout=5)
            try:
                value.put_object(**self.put_params())
                return "UNEXPECTED_SUCCESS"
            except t.TransportBlocked:
                return "BLOCKED"
            except t.SafeCallFailure:
                return "UNKNOWN"
        with patch.object(value._s3, "put_object", side_effect=ReadTimeoutError(endpoint_url="SIMULATED_PRIVATE")) as put:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: write(), range(2)))
        self.assertCountEqual(results, ["UNKNOWN", "BLOCKED"])
        put.assert_called_once()


if __name__ == "__main__":
    unittest.main()
