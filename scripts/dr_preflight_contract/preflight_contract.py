"""LBT-59/60 PRELIMINARY offline preflight result contract reviewer.

Never contacts AWS, Kubernetes, DB, or Connector. A complete input only means
claims are structurally ready for human review; it is NOT a DR safety gate.
"""
from __future__ import annotations

from datetime import datetime, timezone
import re

CHECK_SOURCES = {
    "TARGET_IDENTITY": "AWS_STS_RDS_EKS",
    "OSAKA_REPLICA_METADATA": "AWS_RDS",
    "DELIVERY_CONFIG": "GITOPS_OR_K8S",
}
STATUSES = {"PASS", "FAIL", "NOT_VERIFIED"}
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SAFE_REASON = re.compile(r"^[A-Z][A-Z0-9_]{0,95}$")
RESOURCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,62}$")
CLUSTER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$")
SOURCE_DB_ARN = re.compile(r"^arn:aws:rds:ap-northeast-2:([0-9]{12}):db:[A-Za-z][A-Za-z0-9-]{0,62}$")
GITOPS_SHA = re.compile(r"^[a-f0-9]{40}$")


def _utc(value):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None or dt.utcoffset() != timezone.utc.utcoffset(dt):
        return None
    return dt.astimezone(timezone.utc)


def review(payload: dict, *, now_utc: str, max_age_seconds: int) -> dict:
    """Inspect read-only probe *claims*, not live resources or evidence bytes.

    max_age_seconds is a caller-supplied candidate policy, NOT a team-approved SLA.
    An authenticated executor MUST verify evidence authenticity and actual state
    independently before permitting any mutation or user traffic change.
    """
    now = _utc(now_utc)
    if now is None or type(max_age_seconds) is not int or max_age_seconds <= 0:
        raise ValueError("Explicit UTC now and positive freshness policy required")
    if not isinstance(payload, dict):
        raise ValueError("Preflight record must be an object")

    run_id = payload.get("run_id")
    target = payload.get("target")
    valid_run = isinstance(run_id, str) and SAFE_ID.fullmatch(run_id) is not None
    valid_target = (isinstance(target, dict)
                    and isinstance(target.get("account_id"), str)
                    and re.fullmatch(r"[0-9]{12}", target["account_id"]) is not None
                    and target.get("region") == "ap-northeast-3")
    # A two-field legacy target may be useful for an STS-only diagnostic,
    # but must not qualify three PASS claims as a complete review target.
    # The canonical seven-field target is proposed in team DR contract 10.2.
    valid_canonical_target = (
        valid_target
        and isinstance(target.get("db_instance_id"), str)
        and RESOURCE.fullmatch(target["db_instance_id"]) is not None
        and isinstance(target.get("eks_cluster_name"), str)
        and CLUSTER.fullmatch(target["eks_cluster_name"]) is not None
        and isinstance(target.get("source_db_arn"), str)
        and (source_match := SOURCE_DB_ARN.fullmatch(target["source_db_arn"])) is not None
        and source_match.group(1) == target["account_id"]
        and isinstance(target.get("gitops_revision"), str)
        and GITOPS_SHA.fullmatch(target["gitops_revision"]) is not None
        and target.get("stage") in ("prepared", "active")
    )
    checks = payload.get("checks")
    if not isinstance(checks, list):
        checks = []

    # Unexpected or malformed checks must not be silently ignored when all
    # expected items claim PASS. Keep only a count; never echo raw evidence.
    unknown_checks = sum(
        not isinstance(item, dict)
        or not isinstance(item.get("check_id"), str)
        or item["check_id"] not in CHECK_SOURCES
        for item in checks
    )

    findings = []
    for name, expected_source in CHECK_SOURCES.items():
        matching = [c for c in checks if isinstance(c, dict) and c.get("check_id") == name]
        state, reason = "NOT_VERIFIED", "MISSING_CHECK"
        safe_probe_reason = None
        safe_observed_at = None
        claimed_evidence_sha256 = None
        if len(matching) > 1:
            reason = "DUPLICATE_CHECK"
        elif len(matching) == 1:
            c = matching[0]
            reason = "UNVERIFIED_INPUT"
            instant = _utc(c.get("observed_at_utc"))
            evidence = c.get("evidence")
            has_evidence = (isinstance(evidence, dict)
                            and isinstance(evidence.get("ref"), str)
                            and bool(evidence["ref"].strip())
                            and "PLACEHOLDER" not in evidence["ref"].upper()
                            and isinstance(evidence.get("sha256"), str)
                            and SHA256.fullmatch(evidence["sha256"]) is not None)
            if not valid_run or not valid_target:
                reason = "INVALID_RUN_OR_TARGET"
            elif c.get("run_id") != run_id or c.get("target") != target:
                reason = "RUN_OR_TARGET_MISMATCH"
            elif (c.get("source") != expected_source
                  and not (name == "TARGET_IDENTITY"
                           and c.get("source") == "AWS_STS"
                           and c.get("status") == "NOT_VERIFIED")):
                # Allow partial STS-only snapshots for diagnostics, but never
                # let them claim TARGET_IDENTITY PASS without RDS/EKS.
                reason = "SOURCE_MISMATCH"
            elif instant is None:
                reason = "INVALID_TIMESTAMP"
            elif (now - instant).total_seconds() > max_age_seconds or instant > now:
                reason = "STALE_OR_FUTURE_OBSERVATION"
            elif not has_evidence:
                reason = "EVIDENCE_MISSING_OR_INVALID"
            elif not isinstance(c.get("status"), str) or c["status"] not in STATUSES:
                reason = "UNKNOWN_STATUS"
            elif c["status"] == "FAIL":
                state, reason = "FAIL", "CONDITION_FAILED"
            elif c["status"] == "PASS":
                state, reason = "PASS", "CLAIM_PRESENT_NOT_ATTESTED"
            else:
                state, reason = "NOT_VERIFIED", "PROBE_UNVERIFIED"

            # Preserve only machine-safe diagnostics for the orchestrator's
            # HOLD/Evidence manifest. Never echo raw provider errors, URIs,
            # credentials, or arbitrary reason text into shared logs.
            if valid_run and valid_target and c.get("run_id") == run_id and c.get("target") == target:
                probe_reason = c.get("reason_code")
                if isinstance(probe_reason, str) and SAFE_REASON.fullmatch(probe_reason):
                    safe_probe_reason = probe_reason
                if instant is not None:
                    safe_observed_at = instant.isoformat().replace("+00:00", "Z")
                if has_evidence:
                    claimed_evidence_sha256 = evidence["sha256"]

        findings.append({
            "check_id": name,
            "status": state,
            "reason_code": reason,
            "probe_reason_code": safe_probe_reason,
            "observed_at_utc": safe_observed_at,
            "declared_evidence_sha256": claimed_evidence_sha256,
        })

    incomplete = [x for x in findings if x["status"] != "PASS"]
    return {
        "schema_version": "labbit.dr.preflight-contract.v0.1",
        "check_results": findings,
        "contract_review": "HOLD" if incomplete or unknown_checks or not valid_canonical_target else "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW",
        "unrecognized_check_count": unknown_checks,
        "execution_gate": "HOLD",  # No real-resource attestation or operator approval.
        "dr_approved": False,
        "live_cloud_state_verified": False,
        "reason": "OFFLINE_CLAIMS_ONLY",
    }
