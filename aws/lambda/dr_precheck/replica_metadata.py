"""Read-only Osaka replica/lag collector and pure verdict adapter. Always HOLD.

Maximum of one hour of 60-second Maximum samples; latest timestamp wins.
No database connection, promotion, source-region call or RPO/Writer assertion.
"""
import copy
from datetime import datetime, timedelta
import json
import math
import re

from dr_preflight_contract.replica_verdict import judge_osaka_replica
from . import contract as c
from .identity_adapter import normalized_time, REASONS
from .target_identity import aws_client, observe, selected_fields, query_error

SCHEMA = "labbit.dr.replica-observation.v0.1-proposal"
RDS_FIELDS = {
    "DBInstanceIdentifier": r"[A-Za-z][A-Za-z0-9-]{0,62}",
    "DBInstanceArn": r"arn:aws:rds:[a-z0-9-]+:[0-9]{12}:db:[A-Za-z][A-Za-z0-9-]{0,62}",
    "ReadReplicaSourceDBInstanceIdentifier": r"arn:aws:rds:[a-z0-9-]+:[0-9]{12}:db:[A-Za-z][A-Za-z0-9-]{0,62}",
    "Engine": r"[a-z][a-z0-9-]{0,63}", "DBInstanceStatus": r"[a-z][a-z0-9-]{0,63}"}


def valid_policy(policy):
    return (isinstance(policy, dict) and set(policy) == {"max_lag_seconds", "max_observation_age_seconds"}
            and not isinstance(policy["max_lag_seconds"], bool)
            and isinstance(policy["max_lag_seconds"], (int, float))
            and math.isfinite(policy["max_lag_seconds"]) and policy["max_lag_seconds"] >= 0
            and type(policy["max_observation_age_seconds"]) is int
            and 0 < policy["max_observation_age_seconds"] <= 86400)


def rds_data(value):
    value = value if isinstance(value, dict) else {}
    return {k: value[k] for k, pattern in RDS_FIELDS.items()
            if isinstance(value.get(k), str) and re.fullmatch(pattern, value[k], re.ASCII)}


def metric_data(response):
    """Do not select an older healthy sample when the latest sample is invalid."""
    points = response.get("Datapoints") if isinstance(response, dict) else None
    if not isinstance(points, list) or not points or len(points) > 1440:
        return {}
    rows = []
    for point in points:
        if not isinstance(point, dict):
            return {}
        try:
            if (not isinstance(point.get("Timestamp"), datetime) or point["Timestamp"].tzinfo is None
                    or point["Timestamp"].utcoffset() is None):
                return {}
            instant = c.stamp(point["Timestamp"])
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            return {}
        rows.append((instant, point))
    latest = max(rows, key=lambda row: c.parse_time(row[0]))
    if sum(row[0] == latest[0] for row in rows) != 1:
        return {}  # ambiguous duplicate timestamps
    point = latest[1]
    value = point.get("Maximum")
    metric = {"metric_name": response.get("Label"), "namespace": "AWS/RDS",
              "timestamp_utc": latest[0], "unit": point.get("Unit")}
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        metric["value"] = value
    return sanitize_metric(metric)


def sanitize_metric(metric):
    metric = metric if isinstance(metric, dict) else {}
    data = {k: metric[k] for k in ("metric_name", "namespace", "unit", "db_instance_identifier")
            if isinstance(metric.get(k), str) and re.fullmatch(r"[A-Za-z0-9_/-]{1,100}", metric[k])}
    at = normalized_time(metric.get("timestamp_utc"))
    if at is not None:
        data["timestamp_utc"] = at
    value = metric.get("value")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        data["value"] = value
    return data


def request_for(manifest):
    return {"run_id": manifest["run_id"], "target": copy.deepcopy(manifest["target"]),
            "plan_ref": manifest["extensions"]["plan_ref"], "replica_policy": copy.deepcopy(manifest["replica_policy"])}


def parameters(request, end):
    identifier = request["target"]["db_instance_id"]
    window = min(3600, request["replica_policy"]["max_observation_age_seconds"] + 120)
    return {"rds": {"DBInstanceIdentifier": identifier},
            "cloudwatch": {"Namespace": "AWS/RDS", "MetricName": "ReplicaLag",
                           "Dimensions": [{"Name": "DBInstanceIdentifier", "Value": identifier}],
                           "StartTime": c.stamp(end - timedelta(seconds=window)), "EndTime": c.stamp(end),
                           "Period": 60, "Statistics": ["Maximum"], "Unit": "Seconds"}}


def collect_replica_metadata(request, *, client_factory=None, clock=c.utcnow):
    if (not isinstance(request, dict) or set(request) != {"run_id", "target", "plan_ref", "replica_policy"}
            or not c.valid_run_id(request.get("run_id")) or not c.valid_target(request.get("target"))
            or not isinstance(request.get("plan_ref"), str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", request["plan_ref"]) is None
            or not valid_policy(request.get("replica_policy")) or len(c.encoded(request)) > c.MAX_BYTES):
        raise ValueError("INVALID_REPLICA_REQUEST")
    factory = client_factory or aws_client
    start = clock()
    params = parameters(request, start)
    queries = {"sts": observe("sts", {}, factory, clock)}
    sts = queries["sts"]
    scope = (sts["query_state"] == "OBSERVED" and sts["data"].get("Account") == request["target"]["account_id"]
             and sts["data"].get("Arn", "").split(":")[4:5] == [request["target"]["account_id"]])
    for service, operation in (("rds", "describe_db_instances"), ("cloudwatch", "get_metric_statistics")):
        item = {"operation": operation, "requested_region": "ap-northeast-3", "parameters": params[service],
                "started_at_utc": None, "observed_at_utc": None, "completed_at_utc": None, "data": {},
                "query_state": "NOT_QUERIED", "reason_code": "CALLER_SCOPE_UNCONFIRMED", "retryable": False}
        if scope:
            client = None
            item["started_at_utc"] = c.stamp(clock())
            try:
                client = factory(service, "ap-northeast-3")
                args = copy.deepcopy(params[service])
                if service == "cloudwatch":
                    args.update(StartTime=c.parse_time(args["StartTime"]), EndTime=c.parse_time(args["EndTime"]))
                response = getattr(client, operation)(**args)
                item["observed_at_utc"] = c.stamp(clock())
                if service == "rds":
                    instances = response.get("DBInstances") if isinstance(response, dict) else None
                    data = rds_data(instances[0]) if isinstance(instances, list) and len(instances) == 1 else {}
                else:
                    data = metric_data(response)
                    data["db_instance_identifier"] = request["target"]["db_instance_id"]
                item.update(data=data, query_state="OBSERVED", reason_code="QUERY_SUCCEEDED")
            except Exception as error:
                reason, retryable = query_error(error)
                item.update(query_state="QUERY_FAILED", reason_code=reason, retryable=retryable)
            finally:
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass
                item["completed_at_utc"] = c.stamp(clock())
        queries[service] = item
    return {**copy.deepcopy(request), "schema_version": SCHEMA, "check_id": "OSAKA_REPLICA_METADATA",
            "source": "AWS_RDS", "started_at_utc": c.stamp(start), "collected_at_utc": c.stamp(clock()),
            "observations": queries, "execution_gate": "HOLD", "recovery_authorized": False}


def normalize(snapshot, manifest):
    expected = request_for(manifest)
    if (not isinstance(snapshot, dict) or any(snapshot.get(k) != v for k, v in expected.items())
            or snapshot.get("schema_version") != SCHEMA or snapshot.get("check_id") != "OSAKA_REPLICA_METADATA"
            or snapshot.get("source") != "AWS_RDS"):
        raise ValueError("REPLICA_CONTEXT_MISMATCH")
    start = normalized_time(snapshot.get("started_at_utc"))
    if start is None:
        raise ValueError("REPLICA_QUERY_TIME_UNAVAILABLE")
    params = {"sts": {}, **parameters(expected, c.parse_time(start))}
    queries = snapshot.get("observations")
    if not isinstance(queries, dict) or set(queries) != set(params):
        raise ValueError("REPLICA_QUERY_SET_INVALID")
    safe = {**expected, "schema_version": SCHEMA, "check_id": "OSAKA_REPLICA_METADATA", "source": "AWS_RDS",
            "started_at_utc": start, "collected_at_utc": normalized_time(snapshot.get("collected_at_utc")),
            "observations": {}, "execution_gate": "HOLD", "recovery_authorized": False}
    operations = {"sts": "get_caller_identity", "rds": "describe_db_instances", "cloudwatch": "get_metric_statistics"}
    for service, query_params in params.items():
        item = queries[service]
        if (not isinstance(item, dict) or item.get("parameters") != query_params
                or item.get("operation") != operations[service] or item.get("requested_region") != "ap-northeast-3"):
            raise ValueError("REPLICA_QUERY_CONTEXT_MISMATCH")
        state = item.get("query_state")
        state = state if state in ("OBSERVED", "INVALID_RESPONSE", "QUERY_FAILED", "NOT_QUERIED") else "QUERY_FAILED"
        data = item.get("data")
        data = selected_fields("sts", data)[0] if service == "sts" else rds_data(data) if service == "rds" else sanitize_metric(data)
        reason = item.get("reason_code")
        safe["observations"][service] = {"operation": operations[service], "requested_region": "ap-northeast-3",
            "parameters": query_params, "query_state": state, "data": {} if state in ("QUERY_FAILED", "NOT_QUERIED") else data,
            "reason_code": reason if isinstance(reason, str) and reason in REASONS else "QUERY_FAILED",
            "retryable": item.get("retryable") is True,
            **{k: normalized_time(item.get(k)) for k in ("started_at_utc", "observed_at_utc", "completed_at_utc")}}
    return safe


def verdict(snapshot, manifest, now):
    target, policy, queries = manifest["target"], manifest["replica_policy"], snapshot["observations"]
    plan = {"account_id": target["account_id"], "region": target["region"], "replica_id": target["db_instance_id"],
            "source_db_arn": target["source_db_arn"], **policy}
    assessed = judge_osaka_replica(plan, {"rds": {"DBInstances": [queries["rds"]["data"]]},
                                        "replica_lag": queries["cloudwatch"]["data"]}, now_utc=c.stamp(now))
    sts = queries["sts"]["data"]
    account = sts.get("Account")
    arn_account = sts.get("Arn", "").split(":")[4:5]
    mismatch = (account is not None and account != target["account_id"]) or (bool(arn_account) and arn_account != [target["account_id"]])
    status, reason = assessed["status"], assessed["reason_code"]
    if mismatch:
        status, reason = "FAIL", "CALLER_ACCOUNT_MISMATCH"
    valid = account == target["account_id"] and arn_account == [account]
    timestamps = [item["observed_at_utc"] for item in queries.values() if item["observed_at_utc"] is not None]
    if queries["cloudwatch"]["data"].get("timestamp_utc") is not None:
        timestamps.append(queries["cloudwatch"]["data"]["timestamp_utc"])
    observed = min(timestamps, key=c.parse_time) if timestamps else None
    try:
        start, end = c.parse_time(snapshot["started_at_utc"]), c.parse_time(snapshot["collected_at_utc"])
        valid = valid and start <= end <= now
        for item in queries.values():
            begin, at, finish = (c.parse_time(item[k]) for k in ("started_at_utc", "observed_at_utc", "completed_at_utc"))
            valid = valid and item["query_state"] == "OBSERVED" and start <= begin <= at <= finish <= end and 0 <= (now-at).total_seconds() <= manifest["max_age_seconds"]
    except (TypeError, ValueError, OverflowError):
        valid = False
    if not valid and status != "FAIL":
        status, reason = "NOT_VERIFIED", "REPLICA_QUERY_METADATA_UNVERIFIED"
    return {"check_id": "OSAKA_REPLICA_METADATA", "run_id": manifest["run_id"], "target": copy.deepcopy(target),
            "source": "AWS_RDS", "status": status, "reason_code": reason, "observed_at_utc": observed}


def collect_and_judge(manifest, *, now, collector=None, clock=None):
    snapshot = (collector or collect_replica_metadata)(request_for(manifest), **({"clock": clock} if clock else {}))
    safe = normalize(snapshot, manifest)
    return verdict(safe, manifest, now()), c.encoded(safe)


def review_bytes(raw, manifest, *, now):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= c.MAX_BYTES:
        raise ValueError("REPLICA_EVIDENCE_SIZE_INVALID")
    safe = normalize(json.loads(raw), manifest)
    if c.encoded(safe) != raw:
        raise ValueError("REPLICA_EVIDENCE_NOT_CANONICAL")
    return verdict(safe, manifest, now)
