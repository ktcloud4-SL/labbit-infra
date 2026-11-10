"""OFFLINE bridge for osaka_prepare.py inventory snapshots into claim inputs.

No AWS/DB/K8s calls; never asserts that an inventory file is authentic.
Does not infer Osaka replica health or actual Argo/Pod health from this snapshot.
"""
from __future__ import annotations

import hashlib
import json
import re

REGION = "ap-northeast-3"
MAX_SNAPSHOT_BYTES = 1024 * 1024


def _unique_pairs(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError("DUPLICATE_JSON_KEY")
        values[key] = value
    return values


def _parse_snapshot(raw):
    if not isinstance(raw, bytes) or len(raw) == 0 or len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("SNAPSHOT_SIZE_OR_TYPE")
    try:
        result = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("MALFORMED_SNAPSHOT") from exc
    if not isinstance(result, dict):
        raise ValueError("SNAPSHOT_NOT_OBJECT")
    return result


def adapt_target_identity(raw: bytes, *, run_id: str, account_id: str,
                          evidence_ref: str) -> dict:
    """Create one claim from a saved osaka_prepare inventory; NOT a live proof.

    RUN_ID is assigned at review/import time; the legacy snapshot did NOT carry
    RUN_ID. The caller must bind the artifact to the appropriate run separately.
    The sha256 describes *input bytes*, not the origin or integrity of a file in
    remote storage. The evidence ref is also supplied and not dereferenced.
    """
    target = {"account_id": account_id, "region": REGION}
    digest = hashlib.sha256(raw).hexdigest() if isinstance(raw, bytes) else "0" * 64
    check = {
        "check_id": "TARGET_IDENTITY",
        "run_id": run_id,
        "target": target,
        "source": "AWS_STS",
        "status": "NOT_VERIFIED",
        "observed_at_utc": "",
        "evidence": {"ref": evidence_ref if isinstance(evidence_ref, str) else "",
                     "sha256": digest},
        "probe_reason": "UNVERIFIED",
    }

    if not isinstance(account_id, str) or re.fullmatch(r"[0-9]{12}", account_id) is None:
        check["probe_reason"] = "INVALID_EXPECTED_ACCOUNT"
        return check
    if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", run_id):
        check["probe_reason"] = "INVALID_RUN_ID"
        return check
    if not isinstance(evidence_ref, str) or not evidence_ref.strip():
        check["probe_reason"] = "NO_EVIDENCE_REFERENCE"
        return check

    try:
        snapshot = _parse_snapshot(raw)
    except ValueError as exc:
        check["probe_reason"] = str(exc)
        return check

    request = snapshot.get("request")
    identity = snapshot.get("identity")
    observed = snapshot.get("observed_at")
    if not isinstance(request, dict) or not isinstance(identity, dict):
        check["probe_reason"] = "MISSING_IDENTITY_RECORD"
        return check
    if (request.get("account_id") != account_id
            or request.get("region") != REGION
            or identity.get("account_id") != account_id):
        check["probe_reason"] = "ACCOUNT_OR_REGION_MISMATCH"
        return check
    if not isinstance(observed, str) or not observed.strip():
        check["probe_reason"] = "OBSERVED_AT_MISSING"
        return check

    check["observed_at_utc"] = observed
    # TARGET_IDENTITY in the shared design also requires actual DB/EKS
    # resource identity. A saved STS-only snapshot cannot fulfill that check.
    check["status"] = "NOT_VERIFIED"
    check["probe_reason"] = "STS_ACCOUNT_MATCH_ONLY_RESOURCE_IDS_NOT_VERIFIED"
    return check


def adapt_preflight_record(raw: bytes, *, run_id: str,
                           account_id: str, evidence_ref: str) -> dict:
    """Only a recorded STS account claim can be derived from legacy osaka_prepare.

    Replica lineage / Replay / Lag and actual Argo/Pod/digest must come from
    independent trusted read-only probes, never inferred from Seoul source_db.
    The preflight contract review therefore MUST remain HOLD.
    """
    target = {"account_id": account_id, "region": REGION}
    return {
        "run_id": run_id,
        "target": target,
        "checks": [adapt_target_identity(raw, run_id=run_id, account_id=account_id,
                                         evidence_ref=evidence_ref)],
    }
