"""Synthetic 2B object probe with injected clients; no SDK or client factory.

This is not an AWS entry point, approval validator, Lambda handler or Finalize.
The offline CLI supplies memory clients. A future live caller needs separate review.
"""
from datetime import datetime, timezone
import hashlib
import json
import re
import uuid

MAX_BYTES = 65536
ACCOUNT = "299311846289"
UNVERIFIED = ["REQUIRED_SETTINGS", "RUNTIME_PROVENANCE", "SERVICE_FUNCTIONS", "SINGLE_WRITER"]
REQUEST_KEYS = {"schema_version", "account_id", "region", "bucket", "trial_id", "run_id", "plan_sha256", "source_commit"}


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate(request):
    if not isinstance(request, dict) or set(request) != REQUEST_KEYS:
        raise ValueError("INVALID_PROBE_REQUEST")
    patterns = {"bucket": rf"labbit-osaka-dr-evidence-{ACCOUNT}(-[a-z0-9]+(-[a-z0-9]+)*)?",
                "trial_id": r"[a-z0-9][a-z0-9_-]{0,31}", "run_id": r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}",
                "plan_sha256": r"[a-f0-9]{64}", "source_commit": r"[a-f0-9]{40}"}
    if (request["schema_version"] != "labbit.dr.storage-probe-request.v1"
            or request["account_id"] != ACCOUNT or request["region"] != "ap-northeast-3"
            or any(not isinstance(request[k], str) or not re.fullmatch(pattern, request[k]) for k, pattern in patterns.items())
            or len(request["bucket"]) > 63):
        raise ValueError("INVALID_PROBE_REQUEST")
    return dict(request)


def fixture(request, variant="baseline"):
    request = validate(request)
    if variant not in ("baseline", "conflict"):
        raise ValueError("INVALID_FIXTURE_VARIANT")
    return encoded({"schema_version": "labbit.dr.storage-fixture.v1", "synthetic": True,
                    "request_sha256": digest(encoded(request)), "trial_id": request["trial_id"],
                    "run_id": request["run_id"], "marker": "LABBIT_2B_SYNTHETIC_ONLY", "variant": variant})


def binding(request, variant):
    raw = fixture(request, variant)
    return {**validate(request), "key": f"dr-precheck/storage-trial/{request['trial_id']}/{request['run_id']}/storage-fixture.json",
            "fixture_variant": variant, "fixture_sha256": digest(raw), "fixture_bytes": len(raw)}


class ProbeError(Exception):
    def __init__(self, code, status="NOT_VERIFIED"):
        self.code, self.status = code, status


class CallFailure(ProbeError):
    pass


def _stamp(clock):
    value = clock()
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset().total_seconds() != 0:
        raise ValueError("UTC_CLOCK_REQUIRED")
    return value.isoformat().replace("+00:00", "Z")


def _id(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value) else None


def _version(value):
    if not isinstance(value, str) or value == "null" or not re.fullmatch(r"[A-Za-z0-9+/=._-]{1,1024}", value):
        raise ProbeError("VERSION_REQUIRED")
    return value


def _metadata(response):
    if not isinstance(response, dict):
        return {}
    value = response.get("ResponseMetadata")
    return value if isinstance(value, dict) else {}


def _call(client, method, parameters, report, clock):
    event = {"api": "GetObjectVersion" if "VersionId" in parameters else {"put_object": "PutObject", "get_object": "GetObject"}[method],
             "started_at_utc": _stamp(clock), "request_id": None}
    try:
        response = getattr(client, method)(**parameters)
    except Exception as error:
        detail = getattr(error, "response", {})
        detail = detail if isinstance(detail, dict) else {}
        meta = _metadata(detail)
        event["request_id"] = _id(meta.get("RequestId"))
        provider_code = detail.get("Error", {})
        provider_code = provider_code.get("Code") if isinstance(provider_code, dict) else None
        provider_code = provider_code if isinstance(provider_code, str) else None
        code = {"PreconditionFailed": "PRECONDITION_FAILED", "412": "PRECONDITION_FAILED",
                "ConditionalRequestConflict": "CONCURRENT_CHANGE", "409": "CONCURRENT_CHANGE",
                "AccessDenied": "ACCESS_DENIED", "403": "ACCESS_DENIED",
                "NoSuchKey": "OBJECT_UNAVAILABLE", "NoSuchVersion": "OBJECT_UNAVAILABLE",
                "404": "OBJECT_UNAVAILABLE", "SlowDown": "RATE_LIMITED"}.get(provider_code, "REQUEST_FAILED")
        event["safe_result"] = code
        raise CallFailure(code) from None
    else:
        event["request_id"] = _id(_metadata(response).get("RequestId"))
        event["safe_result"] = "RESPONSE_RECEIVED"
        return response
    finally:
        event["completed_at_utc"] = _stamp(clock)
        report["calls"].append(event)


def _check_metadata(response):
    meta = _metadata(response)
    if type(meta.get("HTTPStatusCode")) is not int or meta["HTTPStatusCode"] != 200 or not _id(meta.get("RequestId")):
        raise ProbeError("RESPONSE_EVIDENCE_MISSING")


def _read(client, info, report, clock, *, version=None):
    params = {"Bucket": info["bucket"], "Key": info["key"], "ExpectedBucketOwner": info["account_id"]}
    if version is not None:
        params["VersionId"] = _version(version)
    response = _call(client, "get_object", params, report, clock)
    body = response.get("Body") if isinstance(response, dict) else None
    failure = None
    try:
        _check_metadata(response)
        observed_version = _version(response.get("VersionId"))
        report["version_id"] = observed_version
        if response.get("DeleteMarker") is True:
            raise ProbeError("DELETE_MARKER_OBSERVED")
        if version is not None and observed_version != version:
            raise ProbeError("VERSION_MISMATCH", "FAIL")
        if response.get("ServerSideEncryption") != "AES256":
            raise ProbeError("ENCRYPTION_MISMATCH", "FAIL")
        report["observed_encryption"] = "AES256"
        length = response.get("ContentLength")
        if type(length) is not int or not 0 < length <= MAX_BYTES:
            raise ProbeError("CONTENT_LENGTH_INVALID")
        if response.get("ContentType") != "application/json":
            raise ProbeError("CONTENT_TYPE_MISMATCH", "FAIL")
        raw = body.read(MAX_BYTES + 1)
        if not isinstance(raw, bytes) or len(raw) != length or len(raw) > MAX_BYTES:
            raise ProbeError("READ_INCOMPLETE_OR_OVERSIZE")
        report["readback_sha256"] = digest(raw)
        report["readback_bytes"] = len(raw)
        if digest(raw) != info["fixture_sha256"] or len(raw) != info["fixture_bytes"]:
            raise ProbeError("CONTENT_MISMATCH", "FAIL")
        return observed_version
    except ProbeError as error:
        failure = error
        raise
    except Exception:
        failure = ProbeError("BODY_READ_FAILED")
        raise ProbeError("BODY_READ_FAILED") from None
    finally:
        if body is not None:
            try:
                body.close()
            except Exception:
                report["body_close_failed"] = True
                if failure is None:
                    raise ProbeError("BODY_CLOSE_FAILED") from None


def _report(request, variant, operation, clock):
    return {"schema_version": "labbit.dr.storage-probe-receipt.v1", "verification_scope": "INJECTED_CLIENT_ONLY",
            "synthetic_data": True, "cloud_verified": False, "independent_qa_verified": False,
            "attempt_id": uuid.uuid4().hex, "operation": operation, "binding": binding(request, variant),
            "started_at_utc": _stamp(clock), "completed_at_utc": None, "status": "NOT_VERIFIED",
            "outcome": "NOT_VERIFIED", "reason_code": "NOT_COMPLETED", "write_outcome": "NOT_ATTEMPTED",
            "version_id": None, "readback_sha256": None, "calls": [], "execution_gate": "HOLD",
            "recovery_authorized": False, "remaining_not_verified": list(UNVERIFIED)}


def _finish(report, clock, error=None):
    if error is not None:
        report.update(status=error.status, reason_code=error.code, outcome="NOT_VERIFIED" if error.status == "NOT_VERIFIED" else "MISMATCH")
    report["completed_at_utc"] = _stamp(clock)
    return report


def create_and_verify(client, request, *, variant="baseline", clock=lambda: datetime.now(timezone.utc)):
    """One conditional Put and one current-version read. Never retries a Put.

    Writer needs PutObject/GetObject only. Actual client creation/approval is not supplied here.
    """
    report = _report(request, variant, "CREATE_AND_READBACK", clock)
    info = report["binding"]
    put_version = None
    try:
        try:
            report["write_outcome"] = "UNKNOWN"
            response = _call(client, "put_object", {"Bucket": info["bucket"], "Key": info["key"],
                "Body": fixture(request, variant), "ContentType": "application/json", "IfNoneMatch": "*",
                "ExpectedBucketOwner": info["account_id"]}, report, clock)
        except CallFailure as error:
            if error.code != "PRECONDITION_FAILED":
                raise
            report["write_outcome"] = "PRECONDITION_FAILED"
        else:
            report["write_outcome"] = "ACCEPTED_RESPONSE"
            _check_metadata(response)
            put_version = _version(response.get("VersionId"))
        observed_version = _read(client, info, report, clock)
        if put_version is not None and observed_version != put_version:
            raise ProbeError("VERSION_CHANGED_AFTER_WRITE", "FAIL")
        report.update(status="PASS", outcome="CREATED_VERIFIED" if put_version else "EXISTING_IDENTICAL", reason_code="BYTES_AND_VERSION_OBSERVED")
    except ProbeError as error:
        if report["write_outcome"] == "PRECONDITION_FAILED" and error.code == "CONTENT_MISMATCH":
            _finish(report, clock, ProbeError("EXISTING_CONTENT_CONFLICT", "FAIL"))
            report["outcome"] = "CONFLICT"
        else:
            return _finish(report, clock, error)
    return _finish(report, clock)


def verify_pinned(client, request, receipt, *, clock=lambda: datetime.now(timezone.utc)):
    """QA read only, pinned to an accepted receipt's VersionId; no identity claim."""
    report = _report(request, "baseline", "VERIFY_PINNED", clock)
    try:
        if (not isinstance(receipt, dict) or receipt.get("schema_version") != report["schema_version"]
                or receipt.get("binding") != report["binding"] or receipt.get("status") != "PASS"
                or receipt.get("outcome") not in ("CREATED_VERIFIED", "EXISTING_IDENTICAL")
                or receipt.get("readback_sha256") != report["binding"]["fixture_sha256"]):
            raise ProbeError("RECEIPT_BINDING_MISMATCH", "FAIL")
        _read(client, report["binding"], report, clock, version=_version(receipt.get("version_id")))
        report.update(status="PASS", outcome="VERSION_VERIFIED", reason_code="PINNED_BYTES_MATCH")
    except ProbeError as error:
        return _finish(report, clock, error)
    return _finish(report, clock)


def observe_only(client, request, *, clock=lambda: datetime.now(timezone.utc)):
    """Inspect current bytes after uncertainty without another Put; uncertainty stays HOLD."""
    report = _report(request, "baseline", "OBSERVE_ONLY", clock)
    try:
        _read(client, report["binding"], report, clock)
        report.update(outcome="MATCH_OBSERVED_REVIEW_REQUIRED", reason_code="PREVIOUS_WRITE_OUTCOME_NOT_PROVEN")
    except ProbeError as error:
        return _finish(report, clock, error)
    return _finish(report, clock)
