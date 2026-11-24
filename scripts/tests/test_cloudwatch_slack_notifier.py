"""Unit tests for aws/lambda/cloudwatch_slack_notifier/handler.py."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "aws" / "lambda"))

from cloudwatch_slack_notifier import handler  # noqa: E402

CRITICAL_ARN = "arn:aws:sns:ap-northeast-2:299311846289:labbit-seoul-alerts-critical"
WARNING_ARN = "arn:aws:sns:ap-northeast-2:299311846289:labbit-seoul-alerts-warning"
SECRET_ID = "labbit/seoul/alertmanager-slack"
CRITICAL_URL = "https://hooks.slack.com/services/T00000001/B00000001/criticaltoken1234567890"
WARNING_URL = "https://hooks.slack.com/services/T00000001/B00000002/warningtoken1234567890"


class FakeSecretsManager:
    def __init__(self, secret_dict: dict[str, str]):
        self._secret_dict = secret_dict
        self.calls = 0

    def get_secret_value(self, SecretId: str) -> dict[str, str]:
        assert SecretId == SECRET_ID
        self.calls += 1
        return {"SecretString": json.dumps(self._secret_dict)}


def _sns_alarm_event(topic_arn: str, alarm_name: str, state: str = "ALARM") -> dict:
    alarm_payload = {
        "AlarmName": alarm_name,
        "AlarmDescription": "Test alarm description",
        "NewStateValue": state,
        "NewStateReason": "Threshold Crossed",
        "StateChangeTime": "2026-11-18T02:00:00.000+0000",
        "Trigger": {
            "Namespace": "AWS/ApplicationELB",
            "MetricName": "HTTPCode_ELB_5XX_Count",
        },
    }
    return {
        "Records": [
            {
                "Sns": {
                    "TopicArn": topic_arn,
                    "Subject": f"{state}: {alarm_name}",
                    "Message": json.dumps(alarm_payload),
                }
            }
        ]
    }


class TestCloudWatchSlackNotifier(unittest.TestCase):
    def setUp(self) -> None:
        self.sm = FakeSecretsManager(
            {"critical-url": CRITICAL_URL, "warning-url": WARNING_URL}
        )
        self.sent: list[tuple[str, dict]] = []

    def _fake_post(self, url: str, payload: dict) -> int:
        self.sent.append((url, payload))
        return 200

    def test_routes_alb_alarm_to_critical_webhook(self) -> None:
        event = _sns_alarm_event(CRITICAL_ARN, "labbit-seoul-alb-elb-5xx", "ALARM")
        result = handler.process_event(
            event,
            secret_id=SECRET_ID,
            critical_topic_arn=CRITICAL_ARN,
            warning_topic_arn=WARNING_ARN,
            sm_client=self.sm,
            post_fn=self._fake_post,
        )
        self.assertEqual(result, {"delivered": [{"severity": "critical", "http_status": 200}]})
        self.assertEqual(len(self.sent), 1)
        url, payload = self.sent[0]
        self.assertEqual(url, CRITICAL_URL)
        attachment = payload["attachments"][0]
        self.assertEqual(attachment["color"], "#dc2626")
        self.assertIn("[CRITICAL:ALARM] labbit-seoul-alb-elb-5xx", attachment["title"])

    def test_routes_waf_alarm_to_warning_webhook_and_handles_ok(self) -> None:
        event = _sns_alarm_event(WARNING_ARN, "labbit-seoul-waf-rate-limit-detected", "OK")
        result = handler.process_event(
            event,
            secret_id=SECRET_ID,
            critical_topic_arn=CRITICAL_ARN,
            warning_topic_arn=WARNING_ARN,
            sm_client=self.sm,
            post_fn=self._fake_post,
        )
        self.assertEqual(result, {"delivered": [{"severity": "warning", "http_status": 200}]})
        url, payload = self.sent[0]
        self.assertEqual(url, WARNING_URL)
        attachment = payload["attachments"][0]
        self.assertEqual(attachment["color"], "#16a34a")
        self.assertIn("[WARNING:RESOLVED]", attachment["title"])

    def test_handles_plain_text_sns_message(self) -> None:
        event = {
            "Records": [
                {
                    "Sns": {
                        "TopicArn": WARNING_ARN,
                        "Subject": "Manual Test",
                        "Message": "hello slack",
                    }
                }
            ]
        }
        handler.process_event(
            event,
            secret_id=SECRET_ID,
            critical_topic_arn=CRITICAL_ARN,
            warning_topic_arn=WARNING_ARN,
            sm_client=self.sm,
            post_fn=self._fake_post,
        )
        self.assertEqual(self.sent[0][1]["attachments"][0]["text"], "hello slack")

    def test_rejects_unknown_topic_arn(self) -> None:
        event = _sns_alarm_event(
            "arn:aws:sns:ap-northeast-2:299311846289:other-topic",
            "unknown-alarm",
        )
        with self.assertRaises(ValueError):
            handler.process_event(
                event,
                secret_id=SECRET_ID,
                critical_topic_arn=CRITICAL_ARN,
                warning_topic_arn=WARNING_ARN,
                sm_client=self.sm,
                post_fn=self._fake_post,
            )
        self.assertEqual(self.sent, [])
        self.assertEqual(self.sm.calls, 0)

    def test_rejects_non_slack_webhook_url(self) -> None:
        bad_sm = FakeSecretsManager(
            {"critical-url": "https://evil.example.com/hook", "warning-url": WARNING_URL}
        )
        event = _sns_alarm_event(CRITICAL_ARN, "labbit-seoul-alb-elb-5xx")
        with self.assertRaises(ValueError) as ctx:
            handler.process_event(
                event,
                secret_id=SECRET_ID,
                critical_topic_arn=CRITICAL_ARN,
                warning_topic_arn=WARNING_ARN,
                sm_client=bad_sm,
                post_fn=self._fake_post,
            )
        self.assertNotIn("evil.example.com", str(ctx.exception))
        self.assertEqual(self.sent, [])

    def test_warning_event_succeeds_when_critical_url_malformed_or_missing(self) -> None:
        for bad_critical in (
            {"critical-url": "https://evil.example.com/hook", "warning-url": WARNING_URL},
            {"warning-url": WARNING_URL},
        ):
            self.sent.clear()
            bad_critical_sm = FakeSecretsManager(bad_critical)
            event = _sns_alarm_event(WARNING_ARN, "labbit-seoul-waf-rate-limit-detected", "ALARM")
            result = handler.process_event(
                event,
                secret_id=SECRET_ID,
                critical_topic_arn=CRITICAL_ARN,
                warning_topic_arn=WARNING_ARN,
                sm_client=bad_critical_sm,
                post_fn=self._fake_post,
            )
            self.assertEqual(result, {"delivered": [{"severity": "warning", "http_status": 200}]})
            self.assertEqual(len(self.sent), 1)
            self.assertEqual(self.sent[0][0], WARNING_URL)

    def test_critical_event_succeeds_when_warning_url_malformed_or_missing(self) -> None:
        for bad_warning in (
            {"critical-url": CRITICAL_URL, "warning-url": "not-a-slack-url"},
            {"critical-url": CRITICAL_URL},
        ):
            self.sent.clear()
            bad_warning_sm = FakeSecretsManager(bad_warning)
            event = _sns_alarm_event(CRITICAL_ARN, "labbit-seoul-alb-elb-5xx", "ALARM")
            result = handler.process_event(
                event,
                secret_id=SECRET_ID,
                critical_topic_arn=CRITICAL_ARN,
                warning_topic_arn=WARNING_ARN,
                sm_client=bad_warning_sm,
                post_fn=self._fake_post,
            )
            self.assertEqual(result, {"delivered": [{"severity": "critical", "http_status": 200}]})
            self.assertEqual(len(self.sent), 1)
            self.assertEqual(self.sent[0][0], CRITICAL_URL)

    def test_rejects_malformed_referenced_warning_url(self) -> None:
        bad_warning_sm = FakeSecretsManager(
            {"critical-url": CRITICAL_URL, "warning-url": "https://evil.example.com/warn"}
        )
        event = _sns_alarm_event(WARNING_ARN, "labbit-seoul-waf-rate-limit-detected")
        with self.assertRaises(ValueError) as ctx:
            handler.process_event(
                event,
                secret_id=SECRET_ID,
                critical_topic_arn=CRITICAL_ARN,
                warning_topic_arn=WARNING_ARN,
                sm_client=bad_warning_sm,
                post_fn=self._fake_post,
            )
        self.assertNotIn("evil.example.com", str(ctx.exception))
        self.assertEqual(self.sent, [])

    def test_processes_multiple_records_with_single_secret_fetch(self) -> None:
        warning_event = _sns_alarm_event(WARNING_ARN, "labbit-seoul-waf-rate-limit-detected", "ALARM")
        critical_event = _sns_alarm_event(CRITICAL_ARN, "labbit-seoul-alb-elb-5xx", "ALARM")
        event = {"Records": warning_event["Records"] + critical_event["Records"]}
        result = handler.process_event(
            event,
            secret_id=SECRET_ID,
            critical_topic_arn=CRITICAL_ARN,
            warning_topic_arn=WARNING_ARN,
            sm_client=self.sm,
            post_fn=self._fake_post,
        )
        self.assertEqual(
            result,
            {
                "delivered": [
                    {"severity": "warning", "http_status": 200},
                    {"severity": "critical", "http_status": 200},
                ]
            },
        )
        self.assertEqual(self.sm.calls, 1)
        self.assertEqual([url for url, _ in self.sent], [WARNING_URL, CRITICAL_URL])


if __name__ == "__main__":
    unittest.main()
