"""Executor-side wire checks for Confluence 60850179 sections 11-14.

This checks executor-side metadata. Heecheol's imported business predicate is
connected separately through identity_adapter, then checked against this wire.
"""
from datetime import datetime, timezone
import hashlib
import json
import math
import re

CHECKS = ("TARGET_IDENTITY", "OSAKA_REPLICA_METADATA", "DELIVERY_CONFIG")
SOURCES = dict(zip(CHECKS, ("AWS_STS_RDS_EKS", "AWS_RDS", "GITOPS_OR_K8S")))
STATUSES = ("PASS", "FAIL", "NOT_VERIFIED")
TARGET_KEYS = ("account_id", "region", "db_instance_id", "eks_cluster_name",
               "source_db_arn", "gitops_revision", "stage")
MAX_BYTES = 65536  # Skeleton payload bound; not an approved operational policy.


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def utcnow():
    return datetime.now(timezone.utc)


def stamp(value):
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_time(value):
    if not isinstance(value, str) or not value.endswith(("Z", "+00:00")):
        raise ValueError("UTC_REQUIRED")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def safe_code(value, fallback="PROBE_REASON_UNAVAILABLE"):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", value) else fallback


def valid_run_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", value) is not None


def valid_target(target):
    if not isinstance(target, dict) or set(target) != set(TARGET_KEYS):
        return False
    if any(not isinstance(target[k], str) or not target[k] for k in TARGET_KEYS):
        return False
    return bool(
        re.fullmatch(r"\d{12}", target["account_id"])
        and target["region"] == "ap-northeast-3"
        and re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,62}", target["db_instance_id"])
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", target["eks_cluster_name"])
        and re.fullmatch(r"arn:aws:rds:ap-northeast-2:\d{12}:db:[A-Za-z][A-Za-z0-9-]{0,62}", target["source_db_arn"])
        and target["source_db_arn"].split(":")[4] == target["account_id"]
        and re.fullmatch(r"[a-f0-9]{40}", target["gitops_revision"])
        and target["stage"] in ("prepared", "active")
    )


def valid_ttl(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 < value <= 86400


def inspect_check(item, payload, now, max_age_seconds):
    """Preserve an observed FAIL even when another contract condition is unknown."""
    item = item if isinstance(item, dict) else {}
    check_id = item.get("check_id")
    known = isinstance(check_id, str) and check_id in CHECKS
    check_id = check_id if known else "UNKNOWN"
    original = item.get("status")
    status = original if isinstance(original, str) and original in STATUSES else "NOT_VERIFIED"
    issues = []
    if not known:
        issues.append("UNKNOWN_CHECK")
    if original not in STATUSES:
        issues.append("INVALID_STATUS")
    if item.get("run_id") != payload.get("run_id") or item.get("target") != payload.get("target"):
        issues.append("RUN_OR_TARGET_MISMATCH")
    if item.get("source") != SOURCES.get(check_id):
        issues.append("SOURCE_MISMATCH")
    observed = None
    try:
        at = parse_time(item.get("observed_at_utc"))
        observed = stamp(at)
        if not valid_ttl(max_age_seconds):
            issues.append("TTL_POLICY_UNSET")
        elif not 0 <= (now - at).total_seconds() <= max_age_seconds:
            issues.append("STALE_OR_FUTURE_OBSERVATION")
    except (TypeError, ValueError, OverflowError):
        issues.append("INVALID_OBSERVATION")
    evidence = item.get("evidence")
    evidence = evidence if isinstance(evidence, dict) else {}
    declared = evidence.get("sha256")
    if not isinstance(declared, str) or re.fullmatch(r"[a-f0-9]{64}", declared) is None:
        declared = None
        issues.append("EVIDENCE_METADATA_MISSING")
    if not isinstance(evidence.get("ref"), str) or not 0 < len(evidence["ref"]) <= 1024:
        issues.append("EVIDENCE_METADATA_MISSING")
    if issues and status != "FAIL":
        status = "NOT_VERIFIED"
    reason = issues[0] if issues else {"PASS": "CONDITION_PASSED", "FAIL": "CONDITION_FAILED", "NOT_VERIFIED": "PROBE_UNVERIFIED"}[status]
    return {"check_id": check_id, "status": status, "reason_code": reason,
            "probe_reason_code": safe_code(item.get("reason_code")),
            "observed_at_utc": observed, "declared_evidence_sha256": declared,
            "contract_issues": sorted(set(issues))}


def review(payload, *, now=None, max_age_seconds=None):
    """Check claims only. Evidence bytes/provenance are separate workflow gates."""
    now = now or utcnow()
    payload = payload if isinstance(payload, dict) else {}
    issues = []
    if not valid_run_id(payload.get("run_id")):
        issues.append("INVALID_RUN_ID")
    if not valid_target(payload.get("target")):
        issues.append("INVALID_TARGET")
    items = payload.get("checks")
    if not isinstance(items, list) or len(items) > 10:
        items = []
        issues.append("INVALID_CHECKS")
    results = [inspect_check(item, payload, now, max_age_seconds) for item in items]
    ids = [r["check_id"] for r in results]
    if any(ids.count(check) != 1 for check in CHECKS):
        issues.append("MISSING_OR_DUPLICATE_CHECK")
    if any(check not in CHECKS for check in ids):
        issues.append("UNKNOWN_CHECK")
    complete = not issues and len(results) == len(CHECKS) and all(r["status"] == "PASS" for r in results)
    return {"run_id": payload.get("run_id") if valid_run_id(payload.get("run_id")) else None,
            "review_status": "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW" if complete else "HOLD",
            "checks": results, "contract_issues": issues,
            "execution_gate": "HOLD", "recovery_authorized": False, "cloud_verified": False}
