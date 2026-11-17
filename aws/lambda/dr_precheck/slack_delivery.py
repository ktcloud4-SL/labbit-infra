"""Explicitly enabled Slack delivery. Importing this module makes no network calls."""
import http.client
import json
import os
import re
import ssl
import time

from . import notifications as n
from .contract import CHECKS, digest, encoded

SCHEMA = "labbit.dr.slack-delivery.v1-proposal"
REGION = "ap-northeast-3"
ROUTES = {"info", "warning", "critical"}


def settings(value, account):
    if (not isinstance(account, str) or re.fullmatch(r"[0-9]{12}", account) is None
            or not isinstance(value, dict) or set(value) != {"schema_version", "transport", "routes", "timeout_seconds"}
            or value.get("schema_version") != SCHEMA or value.get("transport") != "SLACK_WEBHOOK"
            or type(value.get("timeout_seconds")) is not int or not 1 <= value["timeout_seconds"] <= 10
            or not isinstance(value.get("routes"), dict) or set(value["routes"]) != ROUTES
            or any(not isinstance(arn, str) or re.fullmatch(
                rf"arn:aws:secretsmanager:{REGION}:{account}:secret:labbit/osaka/dr-precheck/[a-z0-9_-]{{1,40}}-[A-Za-z0-9]{{6}}", arn) is None
                   for arn in value["routes"].values())):
        raise ValueError("INVALID_SLACK_SETTINGS")
    return value


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def webhook_path(secret):
    """Only Slack's public HTTPS incoming-webhook host and canonical path."""
    if not isinstance(secret, str) or not 0 < len(secret) <= 4096:
        raise ValueError("INVALID_SLACK_SECRET")
    value = json.loads(secret, object_pairs_hook=unique_object)
    if not isinstance(value, dict) or set(value) != {"webhook_url"} or not isinstance(value["webhook_url"], str):
        raise ValueError("INVALID_SLACK_SECRET")
    match = re.fullmatch(r"https://hooks\.slack\.com(/services/T[A-Z0-9]{7,63}/B[A-Z0-9]{7,63}/[A-Za-z0-9]{16,128})", value["webhook_url"])
    if match is None:
        raise ValueError("INVALID_SLACK_WEBHOOK")
    return match[1]


def post(path, message, timeout):
    """One POST, TLS verification, no proxy/redirect/retry, bounded response/body."""
    body = encoded(message)
    if len(body) > 16384:
        raise ValueError("SLACK_MESSAGE_TOO_LARGE")
    deadline = time.monotonic() + timeout
    connection = http.client.HTTPSConnection("hooks.slack.com", timeout=timeout, context=ssl.create_default_context())
    def remaining():
        budget = deadline - time.monotonic()
        if budget <= 0:
            raise TimeoutError("SLACK_DEADLINE")
        if connection.sock is not None:
            connection.sock.settimeout(budget)
        return budget
    try:
        connection.connect()
        remaining()
        connection.request("POST", path, body=body, headers={"Content-Type": "application/json; charset=utf-8"})
        remaining()
        response = connection.getresponse()
        raw = bytearray()
        while len(raw) <= 1024:
            remaining()
            chunk = response.read1(min(256, 1025 - len(raw)))
            if not chunk:
                break
            raw.extend(chunk)
        result = {"status_code": response.status}
        if len(raw) <= 1024 and raw == b"ok":
            result["body"] = "ok"
        delay = response.getheader("Retry-After")
        if isinstance(delay, str) and re.fullmatch(r"[0-9]{1,5}", delay) and 0 < int(delay) <= 86400:
            result["retry_after_seconds"] = int(delay)
        return result
    finally:
        connection.close()


class WebhookTransport:
    def __call__(self, message, *, route, timeout):
        # Secret values and provider exceptions never leave this boundary.
        try:
            import boto3
            from botocore.config import Config
            client = boto3.client("secretsmanager", region_name=REGION,
                                  endpoint_url=f"https://secretsmanager.{REGION}.amazonaws.com",
                                  config=Config(connect_timeout=2, read_timeout=3,
                                                retries={"total_max_attempts": 1},
                                                ignore_configured_endpoint_urls=True))
            response = client.get_secret_value(SecretId=route, VersionStage="AWSCURRENT")
            if response.get("ARN") != route or "AWSCURRENT" not in response.get("VersionStages", []):
                raise ValueError("SECRET_BINDING_MISMATCH")
            path = webhook_path(response.get("SecretString"))
        except Exception:
            raise n.NotSentError("SLACK_CONFIGURATION_UNAVAILABLE") from None
        try:
            return post(path, message, timeout)
        finally:
            # With one Lambda invocation at a time this sender leaves a gap
            # between POSTs, including warm/cold invocations and shared routes.
            # Other publishers to the channel are not covered by this limiter.
            time.sleep(1.05)


def deliver(store, key, value, account, *, transport=None):
    """Validate source/owner/semantic identity before claiming or fetching secrets."""
    value = settings(value, account)
    if not isinstance(key, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}/notifications/[a-f0-9]{64}/notice.json", key) is None:
        raise ValueError("INVALID_NOTICE_KEY")
    raw = store.get(key)
    notice = json.loads(raw, object_pairs_hook=unique_object) if raw else None
    if not isinstance(notice, dict):
        raise ValueError("NOTICE_MISSING")
    semantic = {k: notice.get(k) for k in ("run_id", "owner", "kind", "mode", "checks", "terminal_status")}
    if (notice.get("schema_version") != "labbit.dr.notice.v1-proposal"
            or notice.get("notice_id") != digest(encoded(semantic))
            or key != str(notice.get("run_id")) + "/notifications/" + str(notice.get("notice_id")) + "/notice.json"
            or notice.get("cloud_verified") is not False
            or not isinstance(notice.get("checks"), list)
            or (notice["checks"] and [x.get("check_id") for x in notice["checks"]] != list(CHECKS))):
        raise ValueError("INVALID_NOTICE_BINDING")
    n.payload(notice)
    from .workflow import manifest_for
    manifest = manifest_for({"run_id": notice.get("run_id"), "owner": notice.get("owner")}, store)
    if (manifest.get("mode") != notice.get("mode") or manifest.get("target", {}).get("account_id") != account
            or manifest.get("target", {}).get("region") != REGION
            or manifest.get("execution_gate") != "HOLD" or manifest.get("recovery_authorized") is not False):
        raise ValueError("NOTICE_MANIFEST_SCOPE_MISMATCH")
    return n._dispatch(store, key, value, transport=transport or WebhookTransport(),
                       transport_name="SLACK_WEBHOOK", expected_raw=raw)


def configured_delivery(event, context):
    """Single explicit outbox key. No S3 trigger/bucket settings or workflow edits."""
    if os.environ.get("DR_SLACK_DELIVERY_ENABLED", "false") != "true":
        return {"status": "DISABLED", "delivery_verified": False}
    account = os.environ.get("DR_NOTIFY_ACCOUNT_ID", "")
    arn = getattr(context, "invoked_function_arn", "")
    if not isinstance(arn, str) or re.fullmatch(
            rf"arn:aws:lambda:{REGION}:{re.escape(account)}:function:labbit-dr-[a-z0-9-]+(?::[A-Za-z0-9_-]+)?", arn) is None:
        raise ValueError("SLACK_EXECUTION_SCOPE_MISMATCH")
    if not isinstance(event, dict) or set(event) != {"notice_key"}:
        raise ValueError("INVALID_SLACK_EVENT")
    value = json.loads(os.environ.get("DR_SLACK_SETTINGS_JSON", "{}"), object_pairs_hook=unique_object)
    settings(value, account)
    from .storage import configured_store
    return deliver(configured_store(), event["notice_key"], value, account)
