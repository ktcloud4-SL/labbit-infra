"""Pure, offline verdicts for read-only AWS response *claims*.

No SDK calls and no operational attestation. The caller must authenticate the
observation sources, bind plan/RUN_ID, and verify evidence storage separately.
"""
from __future__ import annotations

import hashlib
import re

ACCOUNT = re.compile(r"^[0-9]{12}$")
RESOURCE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9-]{0,62}$")
CLUSTER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
REGION = "ap-northeast-3"


def judge_target_identity(plan: dict, observations: dict) -> dict:
    """Assess claimed STS, RDS DescribeDBInstances, EKS DescribeCluster output.

    PASS indicates *response-field consistency only*. It cannot attest the
    authenticity of read-only AWS calls, plan approval or service readiness.
    """
    def outcome(status, reason, verified=()):
        return {
            "check_id": "TARGET_IDENTITY",
            "source": "AWS_STS_RDS_EKS",
            "status": status,
            "reason_code": reason,
            "verified_fields": list(verified),
            "live_cloud_state_verified": False,
            "dr_approved": False,
        }

    if not isinstance(plan, dict):
        return outcome("NOT_VERIFIED", "INVALID_PLAN")
    account = plan.get("account_id")
    region = plan.get("region")
    db_id = plan.get("db_instance_id")
    cluster = plan.get("eks_cluster_name")
    if (not isinstance(account, str) or not ACCOUNT.fullmatch(account)
            or region != REGION
            or not isinstance(db_id, str) or not RESOURCE.fullmatch(db_id)
            or not isinstance(cluster, str) or not CLUSTER.fullmatch(cluster)):
        return outcome("NOT_VERIFIED", "INVALID_PLAN")

    if not isinstance(observations, dict):
        return outcome("NOT_VERIFIED", "MISSING_READONLY_OBSERVATIONS")

    missing, mismatched, verified = [], [], []

    def record(field, actual, expected):
        if not isinstance(actual, str) or not actual.strip():
            missing.append(field)
        elif actual != expected:
            mismatched.append(field)
        else:
            verified.append(field)

    sts = observations.get("sts")
    if not isinstance(sts, dict):
        missing.append("sts_response")
    else:
        record("sts_account", sts.get("Account"), account)
        arn = sts.get("Arn")
        if not isinstance(arn, str) or not arn:
            missing.append("sts_arn")
        else:
            # STS caller identity can be an assumed role or an IAM principal.
            match = re.fullmatch(
                r"arn:aws:(?:sts|iam)::([0-9]{12}):[^\s]+", arn
            )
            if not match:
                missing.append("sts_arn")
            elif match.group(1) != account:
                mismatched.append("sts_arn_account")
            else:
                verified.append("sts_arn_account")

    rds = observations.get("rds")
    instances = rds.get("DBInstances") if isinstance(rds, dict) else None
    if not isinstance(instances, list) or len(instances) != 1:
        missing.append("rds_single_instance")
    elif not isinstance(instances[0], dict):
        missing.append("rds_instance")
    else:
        db = instances[0]
        record("rds_instance_id", db.get("DBInstanceIdentifier"), db_id)
        record("rds_instance_arn", db.get("DBInstanceArn"),
               f"arn:aws:rds:{region}:{account}:db:{db_id}")

    eks = observations.get("eks")
    c = eks.get("cluster") if isinstance(eks, dict) else None
    if not isinstance(c, dict):
        missing.append("eks_cluster")
    else:
        record("eks_cluster_name", c.get("name"), cluster)
        record("eks_cluster_arn", c.get("arn"),
               f"arn:aws:eks:{region}:{account}:cluster/{cluster}")

    # A known identity conflict must not be hidden by an unrelated timeout.
    if mismatched:
        return outcome("FAIL", "KNOWN_IDENTITY_MISMATCH", verified)
    if missing:
        return outcome("NOT_VERIFIED", "READONLY_OBSERVATION_INCOMPLETE", verified)
    return outcome("PASS", "SNAPSHOT_FIELDS_CONSISTENT_ONLY", verified)


def build_target_identity_check(plan: dict, observations: dict, *,
                                run_id: str, observed_at_utc: str,
                                evidence_ref: str, evidence_sha256: str) -> dict:
    """Bridge a pure verdict to the DRAFT preflight check wire shape.

    The provided RUN_ID, clock and evidence reference are *unattested claims*.
    Validation and source provenance still belong to the orchestrator.
    """
    verdict = judge_target_identity(plan, observations)
    target = {
        "account_id": plan.get("account_id") if isinstance(plan, dict) else None,
        "region": plan.get("region") if isinstance(plan, dict) else None,
        "db_instance_id": plan.get("db_instance_id") if isinstance(plan, dict) else None,
        "eks_cluster_name": plan.get("eks_cluster_name") if isinstance(plan, dict) else None,
    }
    return {
        "check_id": verdict["check_id"],
        "run_id": run_id,
        "target": target,
        "source": verdict["source"],
        "status": verdict["status"],
        "reason_code": verdict["reason_code"],
        "observed_at_utc": observed_at_utc,
        "evidence": {"ref": evidence_ref, "sha256": evidence_sha256},
    }


def verify_evidence_bytes(content: bytes | None, declared_sha256: str | None) -> dict:
    """Validate provided bytes against a supplied digest; NOT provenance/Seal.

    No object-storage retrieval, identity verification, signature or uploader
    authentication is performed. Do not use this result as a DR execution gate.
    """
    if not isinstance(content, bytes) or not content:
        status, reason = "NOT_VERIFIED", "EVIDENCE_BYTES_UNAVAILABLE"
    elif not isinstance(declared_sha256, str) or not SHA256.fullmatch(declared_sha256):
        status, reason = "NOT_VERIFIED", "MISSING_OR_INVALID_DIGEST"
    elif hashlib.sha256(content).hexdigest() != declared_sha256:
        status, reason = "FAIL", "EVIDENCE_BYTE_DIGEST_MISMATCH"
    else:
        status, reason = "PASS", "LOCAL_BYTES_MATCH_DECLARED_DIGEST_ONLY"
    return {
        "status": status,
        "reason_code": reason,
        "source_authenticity_verified": False,
        "seal_verified": False,
        "dr_approved": False,
    }
