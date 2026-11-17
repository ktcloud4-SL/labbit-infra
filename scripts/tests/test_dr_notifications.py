import copy
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import subprocess
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "aws/lambda"))
sys.path.insert(0, str(ROOT / "scripts"))
from dr_precheck import notifications as n, workflow as w, contract as c, handlers
from dr_precheck.storage import FileStore
from dr_precheck.storage import S3Store
from dr_precheck_executor import synthetic_request


class NotificationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = FileStore(self.temp.name)
        self.settings = json.loads((ROOT / "runbooks/inputs/dr-notifications.example.json").read_bytes())
        self.settings["transport"] = "MOCK_ONLY"
        self.machine = "arn:aws:states:ap-northeast-3:000000000000:stateMachine:labbit-dr-test"
        self.execution = self.machine.replace(":stateMachine:", ":execution:") + ":run-1"
        self.request = synthetic_request("slack-test", "all-pass")
        self.started = w.begin(self.request, self.execution, self.store)
        self.handle = self.started["run"]
        self.key = self.started["notification"]["notice_key"]

    def result(self, scenario):
        request = synthetic_request("run-" + scenario, scenario)
        handle = w.begin(request, self.execution, self.store)["run"]
        for check in c.CHECKS:
            w.check_and_record(handle, check, self.store)
        return handle, w.finalize(handle, self.store)

    def notice(self, result):
        return json.loads(self.store.get(result["notification"]["notice_key"]))

    def test_routes_and_hold_on_all_outcomes(self):
        self.assertEqual(self.notice(self.started)["kind"], "STARTED")
        for scenario, kind, route in [("all-pass", "REVIEW_READY", "info"), ("fail", "FAIL", "critical"),
                                      ("not-verified", "NOT_VERIFIED", "warning"), ("timeout", "NOT_VERIFIED", "warning")]:
            with self.subTest(scenario=scenario):
                handle, result = self.result(scenario)
                notice = self.notice(result)
                self.assertEqual((notice["kind"], notice["route"]), (kind, route))
                self.assertEqual(notice["execution_gate"], "HOLD")
                self.assertFalse(notice["recovery_authorized"])
                self.assertFalse(notice["cloud_verified"])
                self.assertEqual(notice["report_ref"], result["report_ref"])
                self.assertEqual(notice["report_sha256"], result["report_sha256"])
        self.assertEqual(self.notice(w.hold(self.handle, self.store))["kind"], "EXECUTION_ERROR")

    def test_duplicate_finalize_uses_first_pointer_but_changed_verdict_is_new_notice(self):
        handle, first = self.result("all-pass")
        second = w.finalize(handle, self.store)
        self.assertNotEqual(first["report_ref"], second["report_ref"])
        self.assertEqual(first["notification"], second["notification"])
        self.assertEqual(self.notice(second)["report_ref"], first["report_ref"])
        self.assertNotEqual(w.hold(handle, self.store)["notification"], first["notification"])

    def test_disabled_never_claims_or_calls_transport(self):
        settings = {**self.settings, "transport": "DISABLED"}
        transport = Mock(side_effect=AssertionError())
        self.assertEqual(n.dispatch(self.store, self.key, settings, transport=transport)["status"], "DISABLED")
        transport.assert_not_called()
        self.assertIsNone(self.store.get(self.key.replace("notice.json", "claim.json")))

    def test_success_duplicate_and_persistent_dedup_across_instances(self):
        transport = Mock(return_value={"status_code": 200, "body": "ok"})
        one = n.dispatch(self.store, self.key, self.settings, transport=transport)
        two = n.dispatch(FileStore(self.temp.name), self.key, self.settings, transport=transport)
        self.assertEqual(one, two)
        self.assertEqual(one["status"], "MOCK_ACCEPTED")
        self.assertFalse(one["delivery_verified"])
        self.assertEqual(transport.call_count, 1)
        self.assertEqual(transport.call_args.kwargs, {"route": "labbit/osaka/dr-precheck/info", "timeout": 5})

    def test_concurrent_dispatch_has_one_transport_call(self):
        entered = threading.Event()
        release = threading.Event()
        def transport(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(5))
            return {"status_code": 200, "body": "ok"}
        with ThreadPoolExecutor(2) as pool:
            one = pool.submit(n.dispatch, self.store, self.key, self.settings, transport=transport)
            self.assertTrue(entered.wait(5))
            two = pool.submit(n.dispatch, FileStore(self.temp.name), self.key, self.settings, transport=Mock(side_effect=AssertionError()))
            self.assertEqual(two.result()["status"], "UNKNOWN")
            release.set()
            self.assertEqual(one.result()["status"], "MOCK_ACCEPTED")

    def test_failures_are_sanitized_and_never_retried(self):
        responses = [({"status_code": 429, "retry_after_seconds": 30}, "RATE_LIMITED"),
                     ({"status_code": 403, "body": "secret"}, "REJECTED"),
                     ({"status_code": 500, "body": "secret"}, "UNKNOWN"),
                     ({"status_code": 200, "body": "unexpected-secret"}, "UNKNOWN"),
                     (TimeoutError("secret-hook-url"), "UNKNOWN"), (None, "UNKNOWN")]
        for index, (response, expected) in enumerate(responses):
            request = synthetic_request("failure-" + str(index), "all-pass")
            key = w.begin(request, self.execution, self.store)["notification"]["notice_key"]
            transport = Mock(side_effect=response) if isinstance(response, Exception) else Mock(return_value=response)
            result = n.dispatch(self.store, key, self.settings, transport=transport)
            self.assertEqual(result["status"], expected)
            self.assertNotIn("secret", json.dumps(result))
            self.assertFalse(result["automatic_retry"])
            n.dispatch(self.store, key, self.settings, transport=transport)
            self.assertEqual(transport.call_count, 1)

    def test_crash_after_claim_and_result_write_failure_never_resends(self):
        transport = Mock(side_effect=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            n.dispatch(self.store, self.key, self.settings, transport=transport)
        self.assertEqual(n.dispatch(self.store, self.key, self.settings, transport=transport)["status"], "UNKNOWN")
        self.assertEqual(transport.call_count, 1)

    def test_result_persistence_failure_retains_claim_and_blocks_resend(self):
        original = self.store.put_once
        def put(key, value):
            if key.endswith("/result.json"):raise OSError("private")
            return original(key, value)
        transport = Mock(return_value={"status_code": 200, "body": "ok"})
        with patch.object(self.store, "put_once", side_effect=put), self.assertRaises(OSError):
            n.dispatch(self.store, self.key, self.settings, transport=transport)
        self.assertEqual(n.dispatch(self.store, self.key, self.settings, transport=transport)["status"], "UNKNOWN")
        self.assertEqual(transport.call_count, 1)

    def test_fake_s3_outbox_conditional_claim_and_restart(self):
        from test_dr_precheck_executor import FakeS3
        client = FakeS3()
        store = S3Store(client, "synthetic-dr-evidence", "precheck")
        started = w.begin(self.request, self.execution, store)
        key = started["notification"]["notice_key"]
        transport = Mock(return_value={"status_code": 200, "body": "ok"})
        n.dispatch(store, key, self.settings, transport=transport)
        result = n.dispatch(S3Store(client, "synthetic-dr-evidence", "precheck"), key, self.settings, transport=transport)
        self.assertEqual(result["status"], "MOCK_ACCEPTED")
        self.assertEqual(transport.call_count, 1)
        self.assertTrue(all(args["IfNoneMatch"] == "*" for op, args in client.calls if op == "put"))

    def test_local_mock_cli_has_no_network_and_replays_recorded_result(self):
        command = [sys.executable, str(ROOT / "scripts/dr_notifications_mock.py"), "--store", self.temp.name,
                   "--notice-key", self.key, "--mock-response", "ok"]
        first = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True)
        command[-1] = "timeout"
        second = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True)
        self.assertEqual(json.loads(first.stdout), json.loads(second.stdout))
        self.assertEqual(json.loads(second.stdout)["status"], "MOCK_ACCEPTED")

    def test_enqueue_failure_exposed_without_changing_report(self):
        original = self.store.put_once
        def put(key, value):
            if "/notifications/" in key:
                raise OSError("private-provider-message")
            return original(key, value)
        with patch.object(self.store, "put_once", side_effect=put):
            result = w.hold(self.handle, self.store)
        self.assertEqual(result["notification"]["status"], "ENQUEUE_FAILED")
        self.assertEqual(result["report"]["execution_gate"], "HOLD")
        self.assertEqual(c.digest(self.store.get(result["report_ref"].removeprefix("local-artifact/"))), result["report_sha256"])
        self.assertNotIn("private", json.dumps(result))

    def test_message_allowlist_no_raw_refs_mentions_or_errors(self):
        notice = self.notice(self.started)
        notice.update(raw="<!channel> https://hooks.slack.com/SECRET", report_ref="<@U123>", cause="password")
        message = n.payload(notice)
        self.assertNotIn("SECRET", json.dumps(message))
        self.assertNotIn("<@", json.dumps(message))
        self.assertEqual(message["blocks"][0]["text"]["type"], "plain_text")
        self.assertIn("SIMULATION", message["text"])
        notice["run_id"] = "<!channel>"
        with self.assertRaises(ValueError):n.payload(notice)

    def test_config_rejects_real_transport_urls_extra_keys_and_unbounded_timeouts(self):
        for change in [{"transport": "LIVE"}, {"timeout_seconds": True}, {"timeout_seconds": 11},
                       {"webhook_url": "SECRET"}, {"routes": {"info": "https://hooks.slack.com/secret"}}]:
            with self.assertRaises(ValueError):n.config({**self.settings, **change})
        with self.assertRaises(ValueError):n.dispatch(self.store, self.key, self.settings)
        with self.assertRaises(ValueError):n.dispatch(self.store, "../notice.json", self.settings, transport=Mock())

    def event(self, status="TIMED_OUT"):
        return {"source": "aws.states", "detail-type": "Step Functions Execution Status Change", "account": "000000000000",
                "region": "ap-northeast-3", "detail": {"executionArn": self.execution, "stateMachineArn": self.machine,
                "status": status, "input": json.dumps(self.request), "cause": "private secret"}}

    def test_terminal_event_owner_binding_sanitization_and_dedup(self):
        for status in ("FAILED", "TIMED_OUT", "ABORTED"):
            first = n.terminal_event(self.event(status), self.store, self.machine)
            second = n.terminal_event(self.event(status), self.store, self.machine)
            self.assertEqual(first, second)
            notice = self.notice({"notification": first})
            self.assertEqual(notice["kind"], "EXECUTION_ERROR")
            self.assertNotIn("private", json.dumps(notice))
            self.assertFalse(notice["cloud_verified"])

    def test_wrong_terminal_origin_owner_or_success_rejected(self):
        events = []
        for field, value in [("source", "evil"), ("account", "111111111111"), ("region", "ap-northeast-2")]:
            event = self.event();event[field] = value;events.append(event)
        for field, value in [("status", "SUCCEEDED"), ("executionArn", self.execution + "other"),
                             ("stateMachineArn", self.machine + "other"), ("input", "{}")]:
            event = self.event();event["detail"][field] = value;events.append(event)
        for event in events:
            with self.assertRaises(ValueError):n.terminal_event(event, self.store, self.machine)

    def test_terminal_handler_hides_errors(self):
        with patch.object(handlers, "configured_store", return_value=self.store), patch.dict("os.environ", {"DR_NOTIFY_MONITOR_MACHINE_ARN": self.machine}):
            result = handlers.terminal_notification_handler(self.event(), None)
            self.assertEqual(result["status"], "PENDING")
            with self.assertRaisesRegex(RuntimeError, "^DR_PRECHECK_TASK_FAILED$"):
                handlers.terminal_notification_handler({"secret": "x"}, None)


if __name__ == "__main__":unittest.main()
