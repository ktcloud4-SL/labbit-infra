"""Durable precheck notices and shared one-attempt dispatch.

Outbox creation is independent of DR approval. A persisted claim prevents an
ambiguous send from being automatically retried; this is not exactly-once delivery.
"""
import json
import re
import uuid

from .contract import CHECKS, digest, encoded, stamp, utcnow
from .storage import ConflictError

KINDS = {"STARTED": "info", "REVIEW_READY": "info", "FAIL": "critical",
         "NOT_VERIFIED": "warning", "EXECUTION_ERROR": "critical"}


class NotSentError(RuntimeError):
    """Transport failed before it could make a Slack POST. Never contains secrets."""


def config(value):
    """Secret references are labels for future wiring, never fetched here."""
    if (not isinstance(value, dict) or set(value) != {"schema_version", "transport", "routes", "timeout_seconds"}
            or value.get("schema_version") != "labbit.dr.notifications.v1-proposal"
            or value.get("transport") not in ("DISABLED", "MOCK_ONLY")
            or type(value.get("timeout_seconds")) is not int or not 1 <= value["timeout_seconds"] <= 10
            or not isinstance(value.get("routes"), dict) or set(value["routes"]) != {"info", "warning", "critical"}
            or any(not isinstance(v, str) or re.fullmatch(r"labbit/osaka/dr-precheck/[a-z0-9_-]{1,40}", v) is None
                   for v in value["routes"].values())):
        raise ValueError("INVALID_NOTIFICATION_CONFIG")
    return value


def enqueue(manifest, store, *, report_result=None, terminal_status=None):
    """Called only with an owner-validated manifest and locally generated report."""
    report = report_result["report"] if report_result else {}
    checks = [{"check_id": check, "status": next((x.get("status") for x in report.get("checks", [])
               if x.get("check_id") == check), "NOT_VERIFIED")} for check in CHECKS] if report_result else []
    if terminal_status is not None or report.get("reason_code") == "WORKFLOW_TASK_FAILED":
        kind = "EXECUTION_ERROR"
    elif report_result is None:
        kind = "STARTED"
    elif any(x["status"] == "FAIL" for x in checks):
        kind = "FAIL"
    elif report.get("precheck_status") == "READY_FOR_HUMAN_REVIEW":
        kind = "REVIEW_READY"
    else:
        kind = "NOT_VERIFIED"
    # Stable semantic identity: report UUID/time changes on a task replay do not
    # create another alert. A changed verdict or terminal status gets a new notice.
    semantic = {"run_id": manifest["run_id"], "owner": manifest["owner"], "kind": kind,
                "mode": manifest["mode"], "checks": checks, "terminal_status": terminal_status}
    notice_id = digest(encoded(semantic))
    key = manifest["run_id"] + "/notifications/" + notice_id + "/notice.json"
    notice = {**semantic, "schema_version": "labbit.dr.notice.v1-proposal", "notice_id": notice_id,
              "route": KINDS[kind], "created_at_utc": stamp(utcnow()),
              "execution_gate": "HOLD", "recovery_authorized": False, "cloud_verified": False,
              "report_ref": report_result.get("report_ref") if report_result else None,
              "report_sha256": report_result.get("report_sha256") if report_result else None}
    existing = store.get(key)
    if existing is None:
        try:
            store.put_once(key, encoded(notice))
        except ConflictError:
            pass  # Compare immutable winner, including concurrent enqueue.
        existing = store.get(key)
    winner = json.loads(existing)
    if any(winner.get(k) != v for k, v in semantic.items()) or winner.get("notice_id") != notice_id:
        raise ConflictError("NOTICE_IDENTITY_CONFLICT")
    return {"status": "PENDING", "notice_key": key, "notice_id": notice_id,
            "delivery_verified": False}


def try_enqueue(manifest, store, **kwargs):
    try:
        return enqueue(manifest, store, **kwargs)
    except Exception:
        # Notification persistence cannot replace or invalidate a saved report.
        # Exposed in task output for operator/monitor review; never pretend sent.
        return {"status": "ENQUEUE_FAILED", "delivery_verified": False}


def payload(notice):
    """No raw query, event, exception, arbitrary URL, mention or mrkdwn."""
    from .contract import valid_run_id
    if (not valid_run_id(notice.get("run_id")) or notice.get("kind") not in KINDS
            or notice.get("mode") not in ("READ_ONLY", "SIMULATION")
            or notice.get("execution_gate") != "HOLD" or notice.get("recovery_authorized") is not False):
        raise ValueError("INVALID_NOTICE")
    lines = ["DR PREFLIGHT " + notice["kind"], "RUN_ID: " + notice["run_id"],
             "MODE: " + notice["mode"], "HOLD / recovery_authorized=false",
             "SIMULATION precheck; no live DR verification" if notice["mode"] == "SIMULATION"
             else "Precheck result only; human DR decision required"]
    for check in notice.get("checks", []):
        if check.get("check_id") not in CHECKS or check.get("status") not in ("PASS", "FAIL", "NOT_VERIFIED"):
            raise ValueError("INVALID_NOTICE_CHECK")
        lines.append(check["check_id"] + ": " + check["status"])
    text = "\n".join(lines)
    return {"text": text, "blocks": [{"type": "section", "text": {"type": "plain_text", "text": text}}],
            "unfurl_links": False, "unfurl_media": False}


def dispatch(store, notice_key, settings, *, transport=None):
    """Existing CLI stays mock-only; real delivery has a separate gated entry point."""
    settings = config(settings)
    return _dispatch(store, notice_key, settings, transport=transport, transport_name="MOCK_ONLY")


def _dispatch(store, notice_key, settings, *, transport, transport_name, expected_raw=None):
    """Shared durable claim. Callers validate their own configuration/notice scope."""
    if not isinstance(notice_key, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}/notifications/[a-f0-9]{64}/notice.json", notice_key):
        raise ValueError("INVALID_NOTICE_KEY")
    if settings["transport"] == "DISABLED":
        return {"status": "DISABLED", "delivery_verified": False}
    if not callable(transport):
        raise ValueError("MOCK_TRANSPORT_REQUIRED")
    raw = store.get(notice_key)
    if raw is None:
        raise ValueError("NOTICE_MISSING")
    if expected_raw is not None and raw != expected_raw:
        raise ValueError("NOTICE_CHANGED_BEFORE_CLAIM")
    notice = json.loads(raw)
    if notice_key != notice.get("run_id", "") + "/notifications/" + notice.get("notice_id", "") + "/notice.json":
        raise ValueError("NOTICE_BINDING_MISMATCH")
    message = payload(notice)
    if notice.get("route") != KINDS[notice["kind"]]:
        raise ValueError("NOTICE_ROUTE_MISMATCH")
    prefix = notice_key.removesuffix("notice.json")
    # A unique token makes same-byte idempotency in put_once an exclusive claim.
    try:
        store.put_once(prefix + "claim.json", encoded({"token": uuid.uuid4().hex}))
    except ConflictError:
        previous = store.get(prefix + "result.json")
        return json.loads(previous) if previous else {"status": "UNKNOWN", "delivery_verified": False}
    status = "UNKNOWN"
    retry_after = None
    try:
        response = transport(message, route=settings["routes"][notice["route"]], timeout=settings["timeout_seconds"])
        code = response.get("status_code")
        if code == 200 and response.get("body") == "ok":
            status = "SLACK_ACCEPTED" if transport_name == "SLACK_WEBHOOK" else "MOCK_ACCEPTED"
        elif code == 429:
            status = "RATE_LIMITED"
            delay = response.get("retry_after_seconds")
            if type(delay) is int and 0 < delay <= 86400:
                retry_after = delay
        elif type(code) is int and 400 <= code < 500:
            status = "REJECTED"
    except NotSentError:
        status = "NOT_SENT"
    except Exception:
        pass  # Includes timeout/response loss; never copy provider text.
    result = {"status": status, "delivery_verified": False, "transport": transport_name,
              "retry_after_seconds": retry_after, "automatic_retry": False}
    store.put_once(prefix + "result.json", encoded(result))
    return result


def terminal_event(event, store, machine_arn):
    """EventBridge terminal fallback; advisory event, not live AWS verification."""
    from .workflow import manifest_for
    if not isinstance(machine_arn, str) or not re.fullmatch(r"arn:aws:states:ap-northeast-3:[0-9]{12}:stateMachine:labbit-dr-[a-z0-9-]{1,28}", machine_arn):
        raise ValueError("INVALID_MONITOR_MACHINE")
    detail = event.get("detail", {})
    execution = detail.get("executionArn", "")
    execution_prefix = machine_arn.replace(":stateMachine:", ":execution:") + ":"
    if (event.get("source") != "aws.states" or event.get("detail-type") != "Step Functions Execution Status Change"
            or event.get("account") != machine_arn.split(":")[4] or event.get("region") != "ap-northeast-3"
            or detail.get("stateMachineArn") != machine_arn
            or detail.get("status") not in ("FAILED", "TIMED_OUT", "ABORTED")
            or not isinstance(execution, str) or not execution.startswith(execution_prefix)
            or re.fullmatch(r"[A-Za-z0-9_-]{1,80}", execution[len(execution_prefix):]) is None):
        raise ValueError("INVALID_TERMINAL_EVENT")
    request = json.loads(detail.get("input", "{}"))
    handle = {"run_id": request.get("run_id"), "owner": digest(execution.encode("utf-8"))}
    manifest = manifest_for(handle, store)
    return enqueue(manifest, store, terminal_status=detail["status"])
