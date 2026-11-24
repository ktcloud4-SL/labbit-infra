"""Forward CloudWatch Alarm SNS notifications to Slack critical/warning webhooks.

Reads `critical-url` and `warning-url` from the shared AWS Secrets Manager secret
(`labbit/seoul/alertmanager-slack`) and never logs secret values or webhook URLs.
"""

from __future__ import annotations

import json
import logging
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterable

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.INFO)

_WEBHOOK_RE = re.compile(
    r"https://hooks\.slack\.com/services/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+"
)

_STATE_COLORS = {
    "ALARM": {"critical": "#dc2626", "warning": "#f59e0b"},
    "OK": {"critical": "#16a34a", "warning": "#16a34a"},
    "INSUFFICIENT_DATA": {"critical": "#6b7280", "warning": "#6b7280"},
}


def _resolve_severity(topic_arn: str, critical_arn: str, warning_arn: str) -> tuple[str, str]:
    """Map an SNS Topic ARN to (severity, secret_json_key)."""
    if topic_arn == critical_arn:
        return "critical", "critical-url"
    if topic_arn == warning_arn:
        return "warning", "warning-url"
    raise ValueError(f"Unrecognized SNS topic ARN: {topic_arn}")


def _validate_webhook_url(url: Any) -> str:
    """Ensure the retrieved webhook URL is a valid Slack Incoming Webhook URL."""
    if not isinstance(url, str) or not _WEBHOOK_RE.fullmatch(url):
        raise ValueError("Invalid Slack webhook URL format in Secrets Manager")
    return url


def _fetch_webhooks(
    secret_id: str,
    region: str,
    *,
    secret_keys: Iterable[str] = ("critical-url", "warning-url"),
    sm_client: Any | None = None,
) -> dict[str, str]:
    """Retrieve and validate requested webhook URLs from AWS Secrets Manager."""
    if sm_client is None:
        import boto3

        client = boto3.client("secretsmanager", region_name=region)
    else:
        client = sm_client
    response = client.get_secret_value(SecretId=secret_id)
    secret_string = response.get("SecretString")
    if not secret_string:
        raise ValueError("SecretString is empty in Secrets Manager")
    data = json.loads(secret_string)
    if not isinstance(data, dict):
        raise ValueError("SecretString must be a JSON object")
    return {key: _validate_webhook_url(data.get(key)) for key in set(secret_keys)}


def _build_console_url(region: str, alarm_name: str) -> str:
    encoded = urllib.parse.quote(alarm_name, safe="")
    return f"https://{region}.console.aws.amazon.com/cloudwatch/home?region={region}#alarmsV2:alarm/{encoded}"


def build_slack_payload(sns_record: dict[str, Any], severity: str, region: str) -> dict[str, Any]:
    """Format a CloudWatch Alarm SNS record (or fallback text) into a Slack payload."""
    subject = sns_record.get("Subject") or "CloudWatch Notification"
    raw_message = sns_record.get("Message", "")

    try:
        alarm = json.loads(raw_message)
    except (TypeError, ValueError):
        alarm = None

    if not isinstance(alarm, dict) or "AlarmName" not in alarm:
        color = _STATE_COLORS["INSUFFICIENT_DATA"][severity]
        return {
            "attachments": [
                {
                    "color": color,
                    "title": f"[{severity.upper()}] {subject}",
                    "text": str(raw_message),
                }
            ]
        }

    alarm_name = str(alarm["AlarmName"])
    state = str(alarm.get("NewStateValue", "UNKNOWN"))
    reason = str(alarm.get("NewStateReason", "")).strip()
    description = str(alarm.get("AlarmDescription", "")).strip()
    changed_at = str(alarm.get("StateChangeTime", "")).strip()
    trigger = alarm.get("Trigger") if isinstance(alarm.get("Trigger"), dict) else {}
    metric_ns = trigger.get("Namespace", "-")
    metric_name = trigger.get("MetricName", "-")
    console_url = _build_console_url(region, alarm_name)

    state_label = "RESOLVED" if state == "OK" else state
    color = _STATE_COLORS.get(state, _STATE_COLORS["INSUFFICIENT_DATA"])[severity]
    title = f"[{severity.upper()}:{state_label}] {alarm_name} (seoul)"

    fields = [
        {"title": "State", "value": state, "short": True},
        {"title": "Metric", "value": f"{metric_ns} / {metric_name}", "short": True},
    ]
    if changed_at:
        fields.append({"title": "Time", "value": changed_at, "short": True})

    lines = []
    if description:
        lines.append(f"*Description:* {description}")
    if reason:
        lines.append(f"*Reason:* {reason}")
    lines.append(f"*Console:* <{console_url}|View Alarm in CloudWatch>")

    return {
        "attachments": [
            {
                "color": color,
                "title": title,
                "title_link": console_url,
                "text": "\n".join(lines),
                "fields": fields,
            }
        ]
    }


def _post_json(url: str, payload: dict[str, Any], timeout: int = 5) -> int:
    """POST JSON payload to Slack webhook without exposing the URL in errors."""
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as resp:
            status = resp.getcode()
            if status < 200 or status >= 300:
                raise RuntimeError(f"Slack webhook returned unexpected HTTP {status}")
            return status
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Slack webhook HTTPError status={exc.code}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Slack webhook URLError reason={type(exc.reason).__name__}") from None


def process_event(
    event: dict[str, Any],
    *,
    secret_id: str,
    critical_topic_arn: str,
    warning_topic_arn: str,
    region: str = "ap-northeast-2",
    sm_client: Any | None = None,
    post_fn: Any = _post_json,
) -> dict[str, Any]:
    """Process all SNS records in a Lambda event and return delivery summary."""
    records = event.get("Records")
    if not isinstance(records, list) or not records:
        raise ValueError("Event must contain non-empty Records list")

    resolved_records: list[tuple[dict[str, Any], str, str]] = []
    for record in records:
        sns = record.get("Sns") if isinstance(record, dict) else None
        if not isinstance(sns, dict):
            raise ValueError("Record missing Sns payload")
        topic_arn = str(sns.get("TopicArn", ""))
        severity, secret_key = _resolve_severity(topic_arn, critical_topic_arn, warning_topic_arn)
        resolved_records.append((sns, severity, secret_key))

    needed_keys = {secret_key for _, _, secret_key in resolved_records}
    webhooks = _fetch_webhooks(
        secret_id,
        region,
        secret_keys=needed_keys,
        sm_client=sm_client,
    )
    delivered = []

    for sns, severity, secret_key in resolved_records:
        payload = build_slack_payload(sns, severity, region)
        status = post_fn(webhooks[secret_key], payload)
        LOGGER.info("Delivered %s notification (http_status=%s)", severity, status)
        delivered.append({"severity": severity, "http_status": status})

    return {"delivered": delivered}


def lambda_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """AWS Lambda entrypoint."""
    return process_event(
        event,
        secret_id=os.environ["SLACK_SECRET_ID"],
        critical_topic_arn=os.environ["CRITICAL_TOPIC_ARN"],
        warning_topic_arn=os.environ["WARNING_TOPIC_ARN"],
        region=os.environ.get("AWS_REGION", "ap-northeast-2"),
    )
