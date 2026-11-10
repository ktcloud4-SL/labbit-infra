"""Offline per-RUN evidence byte-integrity review; NEVER an execution gate.

Only compares bytes explicitly supplied by the caller against a declared
digest. The bytes, their storage location, uploader, capture time and identity
are not independently authenticated. Never log supplied raw evidence here.
"""
from __future__ import annotations

from preflight_contract import CHECK_SOURCES, review
from read_only_verdict import verify_evidence_bytes

MAX_INLINE_BYTES = 1024 * 1024  # Offline prototype bound; not an approved limit.


def inspect_evidence_bundle(payload: dict, evidence_bytes: dict, *,
                            now_utc: str, max_age_seconds: int) -> dict:
    """Combine claim/schema review with a separate local byte-integrity review.

    Results describe *untrusted input claims*. Missing/malformed/oversized or
    tampered bytes HOLD. Even all PASS never implies provenance or DR approval.
    """
    base = review(payload, now_utc=now_utc, max_age_seconds=max_age_seconds)
    checks = payload.get("checks") if isinstance(payload, dict) else []
    checks = checks if isinstance(checks, list) else []
    raw = evidence_bytes if isinstance(evidence_bytes, dict) else {}

    expected = set(CHECK_SOURCES)
    unsupported = [
        key for key in raw
        if not isinstance(key, str) or key not in expected
    ]
    findings = []
    for check_id in CHECK_SOURCES:
        matches = [
            c for c in checks
            if isinstance(c, dict) and c.get("check_id") == check_id
        ]
        if len(matches) != 1:
            status, reason = "NOT_VERIFIED", "MISSING_OR_DUPLICATE_CHECK_RECORD"
        elif not isinstance(matches[0].get("evidence"), dict):
            status, reason = "NOT_VERIFIED", "EVIDENCE_METADATA_MISSING"
        elif not isinstance(raw.get(check_id), bytes) or not raw[check_id]:
            status, reason = "NOT_VERIFIED", "EVIDENCE_BYTES_UNAVAILABLE"
        elif len(raw[check_id]) > MAX_INLINE_BYTES:
            status, reason = "NOT_VERIFIED", "EVIDENCE_BYTES_EXCEED_OFFLINE_LIMIT"
        else:
            declared = matches[0]["evidence"].get("sha256")
            result = verify_evidence_bytes(raw[check_id], declared)
            status = result["status"]
            reason = result["reason_code"]
        findings.append({
            "check_id": check_id, "status": status, "reason_code": reason,
            "source_authenticity_verified": False,
        })

    all_bytes_match = all(f["status"] == "PASS" for f in findings)
    all_claims_compatible = base["contract_review"] == "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW"
    return {
        "schema_version": "labbit.dr.evidence-bundle.v0.1",
        "contract_review": base["contract_review"],
        "check_results": base["check_results"],
        "evidence_results": findings,
        "unrecognized_evidence_count": len(unsupported),
        "evidence_review": (
            "LOCAL_BYTES_MATCH_CLAIMS_ONLY"
            if all_bytes_match and all_claims_compatible and not unsupported
            else "HOLD"
        ),
        "execution_gate": "HOLD",
        "dr_approved": False,
        "live_cloud_state_verified": False,
        "evidence_provenance_verified": False,
        "reason": "OFFLINE_INPUT_BYTES_ONLY",
    }
