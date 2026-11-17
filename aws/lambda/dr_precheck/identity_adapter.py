"""Collector -> Heecheol predicate -> canonical check; no recovery permission.

Evidence is an allowlisted observation, not a signed AWS response. Re-evaluate
the stored observation at finalize rather than trusting a mutable verdict claim.
"""
import copy
import json

from dr_preflight_contract.read_only_verdict import judge_target_identity

from .contract import MAX_BYTES, encoded, parse_time, stamp, valid_ttl
from .target_identity import (OPERATIONS, REGION, collect_target_identity,
                              selected_fields)

REASONS = {"QUERY_SUCCEEDED", "REQUIRED_FIELDS_UNAVAILABLE", "ACCESS_DENIED", "NOT_FOUND",
           "AUTHENTICATION_FAILED", "THROTTLED", "SERVICE_UNAVAILABLE", "CREDENTIALS_UNAVAILABLE",
           "TIMEOUT", "CONNECTION_FAILED", "QUERY_FAILED", "CALLER_SCOPE_UNCONFIRMED"}
STATES = ("OBSERVED", "INVALID_RESPONSE", "QUERY_FAILED", "NOT_QUERIED")


def request_for(manifest):
    return {"run_id": manifest["run_id"], "target": copy.deepcopy(manifest["target"]),
            "plan_ref": manifest["extensions"]["plan_ref"]}


def normalized_time(value):
    try:
        return stamp(parse_time(value))
    except (TypeError, ValueError, OverflowError):
        return None


def normalize(snapshot, manifest):
    """Never persist provider extras, exception text, unbounded values or new context."""
    request = request_for(manifest)
    if (not isinstance(snapshot, dict) or any(snapshot.get(k) != v for k, v in request.items())
            or snapshot.get("schema_version") != "labbit.dr.target-identity-observation.v0.1-proposal"
            or snapshot.get("check_id") != "TARGET_IDENTITY" or snapshot.get("source") != "AWS_STS_RDS_EKS"):
        raise ValueError("IDENTITY_CONTEXT_MISMATCH")
    observations = snapshot.get("observations")
    if not isinstance(observations, dict) or set(observations) != set(OPERATIONS):
        raise ValueError("IDENTITY_QUERY_SET_INVALID")
    result = {**request, "schema_version": snapshot["schema_version"], "check_id": "TARGET_IDENTITY",
              "source": "AWS_STS_RDS_EKS", "started_at_utc": normalized_time(snapshot.get("started_at_utc")),
              "collected_at_utc": normalized_time(snapshot.get("collected_at_utc")),
              "observations": {}, "execution_gate": "HOLD", "recovery_authorized": False}
    for service in OPERATIONS:
        item = observations[service]
        params = {} if service == "sts" else ({"DBInstanceIdentifier": request["target"]["db_instance_id"]}
                                              if service == "rds" else {"name": request["target"]["eks_cluster_name"]})
        if (not isinstance(item, dict) or item.get("operation") != OPERATIONS[service]
                or item.get("requested_region") != REGION or item.get("parameters") != params):
            raise ValueError("IDENTITY_QUERY_CONTEXT_MISMATCH")
        state = item.get("query_state")
        state = state if state in STATES else "QUERY_FAILED"
        data = item.get("data")
        shape = data if service == "sts" else ({"DBInstances": [data]} if service == "rds" else {"cluster": data})
        data, missing = selected_fields(service, shape)
        if state in ("QUERY_FAILED", "NOT_QUERIED"):
            data, missing = {}, []  # failed reads cannot carry stale successful data
        elif missing:
            state = "INVALID_RESPONSE"
        reason = item.get("reason_code")
        reason = reason if isinstance(reason, str) and reason in REASONS else "QUERY_FAILED"
        result["observations"][service] = {
            "operation": OPERATIONS[service], "requested_region": REGION, "parameters": params,
            "query_state": state, "reason_code": reason, "retryable": item.get("retryable") is True,
            "data": data, "missing_fields": missing,
            **{name: normalized_time(item.get(name)) for name in
               ("started_at_utc", "observed_at_utc", "completed_at_utc")}}
    result["collection_complete"] = all(x["query_state"] == "OBSERVED" for x in result["observations"].values())
    return result


def verdict(snapshot, manifest, now):
    """Keep known FAIL when timing/other queries are unknown; no synthetic fill-in."""
    target = manifest["target"]
    plan = {key: target[key] for key in ("account_id", "region", "db_instance_id", "eks_cluster_name")}
    queries = snapshot["observations"]
    observations = {"sts": queries["sts"]["data"],
                    "rds": {"DBInstances": [queries["rds"]["data"]]},
                    "eks": {"cluster": queries["eks"]["data"]}}
    assessed = judge_target_identity(plan, observations)
    at = [x["observed_at_utc"] for x in queries.values() if x["observed_at_utc"] is not None]
    observed = min(at, key=parse_time) if at else None
    timing_valid = True
    try:
        start, end = parse_time(snapshot["started_at_utc"]), parse_time(snapshot["collected_at_utc"])
        ttl = manifest["max_age_seconds"]
        timing_valid = valid_ttl(ttl) and start <= end <= now
        for item in queries.values():
            if item["query_state"] in ("OBSERVED", "INVALID_RESPONSE"):
                begin, receive, finish = (parse_time(item[k]) for k in ("started_at_utc", "observed_at_utc", "completed_at_utc"))
                timing_valid = timing_valid and start <= begin <= receive <= finish <= end and 0 <= (now - receive).total_seconds() <= ttl
    except (TypeError, ValueError, OverflowError):
        timing_valid = False
    status, reason = assessed["status"], assessed["reason_code"]
    if (not timing_valid or not snapshot["collection_complete"]) and status != "FAIL":
        status = "NOT_VERIFIED"
        if not timing_valid:
            reason = "IDENTITY_METADATA_UNVERIFIED"
    return {"check_id": "TARGET_IDENTITY", "run_id": manifest["run_id"], "target": copy.deepcopy(target),
            "source": "AWS_STS_RDS_EKS", "status": status, "reason_code": reason, "observed_at_utc": observed}


def collect_and_judge(manifest, *, now, collector=None, clock=None):
    kwargs = {"clock": clock} if clock is not None else {}
    snapshot = (collector or collect_target_identity)(request_for(manifest), **kwargs)
    safe = normalize(snapshot, manifest)
    return verdict(safe, manifest, now()), encoded(safe)


def review_bytes(raw, manifest, *, now):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("IDENTITY_EVIDENCE_SIZE_INVALID")
    snapshot = json.loads(raw)
    safe = normalize(snapshot, manifest)
    if encoded(safe) != raw:
        raise ValueError("IDENTITY_EVIDENCE_NOT_CANONICAL")
    return verdict(safe, manifest, now)
