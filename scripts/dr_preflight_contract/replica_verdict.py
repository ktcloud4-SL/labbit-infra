"""Synthetic/offline verdict for RDS PostgreSQL cross-Region replica metadata.

Input is a *claimed* RDS DescribeDBInstances and CloudWatch observation.
No AWS, database, storage, DNS, or DR mutation occurs here. PASS means
field consistency under an explicit candidate policy, NOT safe failover.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
import re

ACCOUNT = re.compile(r"^[0-9]{12}$")
REPLICA_ID = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,62}$")
SOURCE_ARN = re.compile(r"^arn:aws:rds:ap-northeast-2:([0-9]{12}):db:([A-Za-z][A-Za-z0-9-]{0,62})$")
TARGET_REGION = "ap-northeast-3"


def _utc(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def judge_osaka_replica(plan: dict, observations: dict, *, now_utc: str) -> dict:
    """Judge identity, available state, and a fresh ReplicaLag metric claim.

    Required plan values are explicit; no production lag limit or freshness
    threshold is inferred. Read replica metadata/lag never proves Fencing,
    ACK replay, RPO, Single Writer, or permission to PromoteDBReadReplica.
    """
    def result(status, reason, checked=()):
        return {
            "check_id": "OSAKA_REPLICA_METADATA",
            "source": "AWS_RDS",
            "status": status,
            "reason_code": reason,
            "verified_fields": list(checked),
            "dr_approved": False,
            "live_cloud_state_verified": False,
        }

    if not isinstance(plan, dict):
        return result("NOT_VERIFIED", "INVALID_PLAN")
    account = plan.get("account_id")
    region = plan.get("region")
    replica_id = plan.get("replica_id")
    source_arn = plan.get("source_db_arn")
    max_lag = plan.get("max_lag_seconds")
    max_age = plan.get("max_observation_age_seconds")
    now = _utc(now_utc)
    if (
        not isinstance(account, str) or not ACCOUNT.fullmatch(account)
        or region != TARGET_REGION
        or not isinstance(replica_id, str) or not REPLICA_ID.fullmatch(replica_id)
        or not isinstance(source_arn, str) or not SOURCE_ARN.fullmatch(source_arn)
        or SOURCE_ARN.fullmatch(source_arn).group(1) != account
        or isinstance(max_lag, bool) or not isinstance(max_lag, (int, float))
        or not math.isfinite(max_lag) or max_lag < 0
        or type(max_age) is not int or max_age <= 0 or now is None
    ):
        return result("NOT_VERIFIED", "INVALID_OR_UNAPPROVED_POLICY")

    if not isinstance(observations, dict):
        return result("NOT_VERIFIED", "OBSERVATIONS_MISSING")

    missing, conflict, checked = [], [], []

    def record(name, actual, expected):
        if not isinstance(actual, str) or not actual.strip():
            missing.append(name)
        elif actual != expected:
            conflict.append(name)
        else:
            checked.append(name)

    rds = observations.get("rds")
    instances = rds.get("DBInstances") if isinstance(rds, dict) else None
    if not isinstance(instances, list) or len(instances) != 1:
        missing.append("rds_single_replica")
    elif not isinstance(instances[0], dict):
        missing.append("rds_replica_record")
    else:
        obj = instances[0]
        record("replica_id", obj.get("DBInstanceIdentifier"), replica_id)
        record("replica_arn", obj.get("DBInstanceArn"),
               f"arn:aws:rds:{region}:{account}:db:{replica_id}")
        # For cross-Region RDS replica, the source identifier is the source ARN.
        record("source_db_arn", obj.get("ReadReplicaSourceDBInstanceIdentifier"),
               source_arn)
        record("db_engine", obj.get("Engine"), "postgres")
        record("db_instance_status", obj.get("DBInstanceStatus"), "available")

    metric = observations.get("replica_lag")
    lag = None
    if not isinstance(metric, dict):
        missing.append("replica_lag_metric")
    else:
        record("metric_name", metric.get("metric_name"), "ReplicaLag")
        record("metric_namespace", metric.get("namespace"), "AWS/RDS")
        record("metric_dimension_db", metric.get("db_instance_identifier"), replica_id)
        record("metric_unit", metric.get("unit"), "Seconds")
        ts = _utc(metric.get("timestamp_utc"))
        if ts is None:
            missing.append("lag_observation_timestamp")
        elif ts > now or (now - ts).total_seconds() > max_age:
            missing.append("lag_observation_stale_or_future")
        else:
            checked.append("lag_observation_fresh")
        value = metric.get("value")
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value < 0):
            # Negative lag is not an acceptable zero. A sentinel or absent
            # CloudWatch data point cannot prove replication is healthy.
            missing.append("lag_value_unavailable")
        else:
            lag = value
            checked.append("lag_value_nonnegative")

    # Proven contradictions are FAIL even if another read-only query timed out.
    if conflict:
        return result("FAIL", "REPLICA_IDENTITY_OR_STATE_MISMATCH", checked)
    metric_complete = all(field in checked for field in (
        "metric_name", "metric_namespace", "metric_dimension_db", "metric_unit",
        "lag_observation_fresh", "lag_value_nonnegative"))
    if metric_complete and lag > max_lag:
        return result("FAIL", "LAG_EXCEEDS_EXPLICIT_POLICY", checked)
    if missing:
        return result("NOT_VERIFIED", "REPLICA_OBSERVATION_INCOMPLETE", checked)
    if lag is None:
        return result("NOT_VERIFIED", "LAG_UNAVAILABLE", checked)
    if lag > max_lag:
        return result("FAIL", "LAG_EXCEEDS_EXPLICIT_POLICY", checked)
    return result("PASS", "REPLICA_METADATA_AND_LAG_FIELDS_CONSISTENT_ONLY", checked)


def build_replica_check(plan: dict, observations: dict, *, run_id: str,
                        observed_at_utc: str, evidence_ref: str,
                        evidence_sha256: str, now_utc: str) -> dict:
    """Map a pure verdict into the DRAFT common check wire format."""
    verdict = judge_osaka_replica(plan, observations, now_utc=now_utc)
    target = {
        "account_id": plan.get("account_id") if isinstance(plan, dict) else None,
        "region": plan.get("region") if isinstance(plan, dict) else None,
        "replica_id": plan.get("replica_id") if isinstance(plan, dict) else None,
        "source_db_arn": plan.get("source_db_arn") if isinstance(plan, dict) else None,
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
