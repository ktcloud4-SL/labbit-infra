"""Shared task implementation. Step Functions owns orchestration, not this module."""
import copy
import json
import re
import uuid

from .contract import (CHECKS, SOURCES, STATUSES, digest, encoded,
                       parse_time, review, safe_code, stamp, utcnow, valid_run_id,
                       valid_target, valid_ttl)
from .storage import ConflictError

SCENARIOS = ("not-verified", "all-pass", "fail", "timeout", "permission-denied")


def load_json(store, key):
    raw = store.get(key)
    if raw is None:
        return None
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("INVALID_STORED_RECORD")
    return value


def manifest_for(handle, store):
    if (not isinstance(handle, dict) or not valid_run_id(handle.get("run_id"))
            or not isinstance(handle.get("owner"), str) or not re.fullmatch(r"[a-f0-9]{64}", handle["owner"])):
        raise ValueError("INVALID_RUN_HANDLE")
    manifest = load_json(store, handle["run_id"] + "/manifest.json")
    if manifest is None or manifest.get("owner") != handle["owner"] or manifest.get("run_id") != handle["run_id"]:
        raise ValueError("RUN_OWNER_MISMATCH")
    return manifest


def begin(request, execution_id, store, *, now=None):
    now = now or utcnow()
    allowed = {"run_id", "target", "plan_ref", "max_age_seconds", "scenario", "mode", "replica_policy", "delivery_plan", "delivery_input", "trial"}
    if (not isinstance(request, dict) or set(request) - allowed
            or not valid_run_id(request.get("run_id")) or not valid_target(request.get("target"))):
        raise ValueError("INVALID_RUN_REQUEST")
    if not isinstance(execution_id, str) or not 1 <= len(execution_id) <= 512:
        raise ValueError("EXECUTION_ID_REQUIRED")
    scenario = request.get("scenario", "not-verified")
    if not isinstance(scenario, str) or scenario not in SCENARIOS:
        raise ValueError("INVALID_SCENARIO")
    plan_ref = request.get("plan_ref")
    if plan_ref is not None and (not isinstance(plan_ref, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", plan_ref)):
        raise ValueError("INVALID_PLAN_REF")
    ttl = request.get("max_age_seconds")
    if ttl is not None and not valid_ttl(ttl):
        raise ValueError("INVALID_TTL")
    mode = request.get("mode", "SIMULATION")
    if mode not in ("SIMULATION", "READ_ONLY"):
        raise ValueError("INVALID_MODE")
    if mode == "READ_ONLY" and ("scenario" in request or plan_ref is None or not valid_ttl(ttl)):
        raise ValueError("READ_ONLY_PLAN_AND_TTL_REQUIRED_NO_SCENARIO")
    replica_policy = request.get("replica_policy")
    if replica_policy is not None:
        from .replica_metadata import valid_policy
        if mode != "READ_ONLY" or not valid_policy(replica_policy):
            raise ValueError("INVALID_REPLICA_POLICY")
    delivery_plan, delivery_input = request.get("delivery_plan"), request.get("delivery_input")
    trial = request.get("trial")
    if "trial" in request:
        from .phase_delivery import valid_trial
        if (mode != "READ_ONLY" or not valid_trial(trial, request["run_id"], request["target"])
                or "delivery_plan" in request):
            raise ValueError("INVALID_TRIAL_REQUEST")
    if "delivery_plan" in request or "delivery_input" in request:
        from .delivery_adapter import valid_plan
        if (mode != "READ_ONLY" or (trial is None and not valid_plan(delivery_plan, request["target"]))
                or not isinstance(delivery_input, dict) or set(delivery_input) != {"ref", "sha256"}
                or delivery_input.get("ref") != store.uri(request["run_id"] + "/inputs/delivery.json")
                or not isinstance(delivery_input.get("sha256"), str)
                or re.fullmatch(r"[a-f0-9]{64}", delivery_input["sha256"]) is None):
            raise ValueError("INVALID_DELIVERY_PLAN_OR_INPUT")
    if trial is not None and delivery_input is None:
        raise ValueError("TRIAL_PHASE_INPUT_REQUIRED")
    owner = digest(execution_id.encode("utf-8"))
    planned = {"run_id": request["run_id"], "target": copy.deepcopy(request["target"]),
               "owner": owner, "scenario": scenario, "max_age_seconds": ttl,
               "extensions": {"schema_version": "labbit.dr.preflight.v0.1-proposal",
                              "plan_ref": plan_ref, "policy_version": "EXPLICIT_PREFLIGHT_ONLY" if mode == "READ_ONLY" else "UNAPPROVED_SIMULATION"},
               "mode": mode, "replica_policy": copy.deepcopy(replica_policy),
               "delivery_plan": copy.deepcopy(delivery_plan), "delivery_input": copy.deepcopy(delivery_input),
               "execution_gate": "HOLD", "recovery_authorized": False}
    if trial is not None:
        from .phase_delivery import bind_trial
        planned.update(trial=copy.deepcopy(trial), trial_evidence=bind_trial(request, store))
    key = request["run_id"] + "/manifest.json"
    existing = load_json(store, key)
    if existing is None:
        try:
            store.put_once(key, encoded({**planned, "created_at_utc": stamp(now)}))
        except ConflictError:
            pass  # Concurrent begin: compare the winning immutable manifest below.
        existing = load_json(store, key)
    if not isinstance(existing, dict) or any(existing.get(k) != v for k, v in planned.items()):
        raise ConflictError("RUN_ALREADY_OWNED_OR_PLAN_CHANGED")
    from .notifications import try_enqueue
    return {"run": {"run_id": planned["run_id"], "owner": owner}, "execution_gate": "HOLD",
            "notification": try_enqueue(existing, store)}


def synthetic_probe(check_id, manifest, now):
    """SIMULATION-only fixture. READ_ONLY never uses this result or its evidence."""
    scenario = manifest["scenario"]
    if check_id == CHECKS[1] and scenario == "timeout":
        raise TimeoutError()
    if check_id == CHECKS[1] and scenario == "permission-denied":
        raise PermissionError()
    status = "NOT_VERIFIED" if scenario == "not-verified" else "PASS"
    if check_id == CHECKS[1] and scenario == "fail":
        status = "FAIL"
    at = stamp(now)
    raw = encoded({"synthetic": True, "run_id": manifest["run_id"], "target": manifest["target"],
                   "check_id": check_id, "scenario": scenario, "status": status, "observed_at_utc": at})
    return {"check_id": check_id, "run_id": manifest["run_id"], "target": copy.deepcopy(manifest["target"]),
            "source": SOURCES[check_id], "status": status, "reason_code": "SYNTHETIC_" + status,
            "observed_at_utc": at}, raw


def check_and_record(handle, check_id, store, *, now=None, probe=None, identity_collector=None, replica_collector=None):
    clock = utcnow if now is None else lambda: now
    now = now or utcnow()
    if not isinstance(check_id, str) or check_id not in CHECKS:
        raise ValueError("UNKNOWN_CHECK")
    manifest = manifest_for(handle, store)
    real = manifest["mode"] == "READ_ONLY"
    if real and probe is not None:
        raise ValueError("READ_ONLY_CUSTOM_PROBE_FORBIDDEN")
    key = manifest["run_id"] + "/checks/" + check_id + ".json"
    existing = load_json(store, key)
    if existing is not None:
        return existing["claim"]  # Same-run delivery retry, always rechecked at finalize.
    raw = None
    issues = []
    value = {}
    try:
        if real:
            if check_id == "TARGET_IDENTITY":
                from .identity_adapter import collect_and_judge
                value, raw = collect_and_judge(manifest, now=clock, collector=identity_collector, clock=clock)
            elif check_id == "OSAKA_REPLICA_METADATA" and manifest.get("replica_policy") is not None:
                from .replica_metadata import collect_and_judge
                value, raw = collect_and_judge(manifest, now=clock, collector=replica_collector, clock=clock)
            elif check_id == "DELIVERY_CONFIG" and manifest.get("trial") is not None:
                from .phase_delivery import collect_and_judge
                value, raw = collect_and_judge(manifest, store, now=clock())
            elif check_id == "DELIVERY_CONFIG" and manifest.get("delivery_plan") is not None:
                from .delivery_adapter import collect_and_judge
                value, raw = collect_and_judge(manifest, store, now=clock())
            else:
                value, raw = unavailable_probe(check_id, manifest)
        else:
            value, raw = (probe or synthetic_probe)(check_id, copy.deepcopy(manifest), now)
        if not isinstance(value, dict):
            raise ValueError("INVALID_PROBE_RESPONSE")
    except TimeoutError:
        issues.append("PROBE_TIMEOUT")
    except PermissionError:
        issues.append("PROBE_ACCESS_DENIED")
    except Exception:
        issues.append("PROBE_ERROR")
    value = value if isinstance(value, dict) else {}
    try:
        observed = stamp(parse_time(value.get("observed_at_utc")))
    except (TypeError, ValueError, OverflowError):
        observed = None
    if real and not issues:
        expected = review_read_only(check_id, raw, manifest, clock(), store=store)
        expected_raw = raw
    elif real:
        expected, expected_raw = unavailable_probe(check_id, manifest)
    else:
        expected, expected_raw = synthetic_probe_for_comparison(check_id, manifest, now)
    if not issues and (raw != expected_raw or value.get("status") != expected["status"]):
        issues.append("UNREVIEWED_OR_CONTRADICTORY_EVIDENCE")
        if real and expected.get("status") == "FAIL":
            value = {**value, "status": "FAIL", "reason_code": expected.get("reason_code")}
    if not issues and any(value.get(k) != expected[k] for k in ("check_id", "run_id", "target", "source", "observed_at_utc")):
        issues.append("PROBE_CONTEXT_MISMATCH")
    status = value.get("status")
    status = status if isinstance(status, str) and status in STATUSES else "NOT_VERIFIED"
    if issues and status != "FAIL":
        status = "NOT_VERIFIED"
    claim = {"check_id": check_id, "run_id": manifest["run_id"], "target": copy.deepcopy(manifest["target"]),
             "source": SOURCES[check_id], "status": status,
             "reason_code": safe_code(value.get("reason_code")),
             "observed_at_utc": observed,
             "evidence": {"ref": None, "sha256": None}}
    if not issues:
        evidence_key = manifest["run_id"] + "/evidence/" + check_id + ".json"
        store.put_once(evidence_key, raw)
        claim["evidence"] = {"ref": store.uri(evidence_key), "sha256": digest(raw)}
    record = {"claim": claim, "executor_issues": issues, "collected_at_utc": stamp(clock())}
    store.put_once(key, encoded(record))
    return claim


def unavailable_probe(check_id, manifest):
    """Explicit negative evidence for unimplemented live checks; never a fixture PASS."""
    value = {"check_id": check_id, "run_id": manifest["run_id"], "target": copy.deepcopy(manifest["target"]),
             "source": SOURCES[check_id], "status": "NOT_VERIFIED",
             "reason_code": "REPLICA_POLICY_REQUIRED" if check_id == "OSAKA_REPLICA_METADATA" else "DELIVERY_PLAN_AND_INPUT_REQUIRED", "observed_at_utc": None}
    return value, encoded({**value, "mode": "READ_ONLY", "query_state": "NOT_QUERIED"})


def review_read_only(check_id, raw, manifest, now, *, store=None):
    if check_id == "DELIVERY_CONFIG" and manifest.get("trial") is not None:
        from .phase_delivery import review_bytes
        return review_bytes(raw, manifest, now=now, store=store)
    if check_id == "TARGET_IDENTITY":
        from .identity_adapter import review_bytes
        return review_bytes(raw, manifest, now=now)
    if check_id == "OSAKA_REPLICA_METADATA" and manifest.get("replica_policy") is not None:
        from .replica_metadata import review_bytes
        return review_bytes(raw, manifest, now=now)
    if check_id == "DELIVERY_CONFIG" and manifest.get("delivery_plan") is not None:
        from .delivery_adapter import review_bytes
        return review_bytes(raw, manifest, now=now, store=store)
    value, expected = unavailable_probe(check_id, manifest)
    if raw != expected:
        raise ValueError("UNIMPLEMENTED_PROBE_EVIDENCE_MISMATCH")
    return value


def synthetic_probe_for_comparison(check_id, manifest, now):
    try:
        return synthetic_probe(check_id, manifest, now)
    except (TimeoutError, PermissionError):
        return {}, None


def finalize(handle, store, *, now=None):
    now = now or utcnow()
    manifest = manifest_for(handle, store)
    payload = {"run_id": manifest["run_id"], "target": manifest["target"], "checks": []}
    records = []
    for check in CHECKS:
        record = load_json(store, manifest["run_id"] + "/checks/" + check + ".json")
        if record is None:
            record = {"claim": {"check_id": check, "status": "NOT_VERIFIED", "reason_code": "CHECK_NOT_RUN"},
                      "executor_issues": ["CHECK_NOT_RUN"]}
        records.append(record)
        payload["checks"].append(record["claim"])
    result = review(payload, now=now, max_age_seconds=manifest["max_age_seconds"])
    byte_results = []
    for check_id, record, ledger in zip(CHECKS, records, result["checks"]):
        claim = record["claim"]
        key = manifest["run_id"] + "/evidence/" + check_id + ".json"
        evidence = claim.get("evidence")
        evidence = evidence if isinstance(evidence, dict) else {}
        state = "NOT_VERIFIED"
        reason = "EVIDENCE_UNAVAILABLE"
        try:
            raw = store.get(key)
            if evidence.get("ref") != store.uri(key):
                reason = "EVIDENCE_RUN_BINDING_MISMATCH"
            elif raw is not None:
                if digest(raw) != evidence.get("sha256"):
                    state, reason = "FAIL", "EVIDENCE_HASH_MISMATCH"
                else:
                    state, reason = "PASS", "LOCAL_BYTES_MATCH_CLAIMS_ONLY"
                    if manifest["mode"] == "READ_ONLY":
                        verified = review_read_only(check_id, raw, manifest, now, store=store)
                        if any(claim.get(k) != verified[k] for k in verified):
                            state = "FAIL" if verified["status"] == "FAIL" else "NOT_VERIFIED"
                            reason = "READ_ONLY_VERDICT_OR_METADATA_MISMATCH"
                            ledger["status"] = "FAIL" if verified["status"] == "FAIL" or ledger["status"] == "FAIL" else "NOT_VERIFIED"
                            ledger["reason_code"] = reason
        except Exception:
            state = "NOT_VERIFIED"
            reason = "EVIDENCE_READ_FAILED"
        issues = record.get("executor_issues", [])
        if issues or state != "PASS":
            ledger["status"] = "FAIL" if ledger["status"] == "FAIL" or state == "FAIL" else "NOT_VERIFIED"
            ledger["reason_code"] = safe_code(issues[0]) if issues else reason
        byte_results.append({"check_id": check_id, "status": state, "reason_code": reason})
    contract_complete = not result["contract_issues"] and all(not item["contract_issues"] for item in result["checks"])
    claims_complete = all(item["status"] == "PASS" for item in result["checks"]) and not result["contract_issues"]
    bytes_complete = all(item["status"] == "PASS" for item in byte_results)
    result.update(review_status="CLAIMS_COMPLETE_FOR_HUMAN_REVIEW" if claims_complete else "HOLD",
                  evidence_review="LOCAL_BYTES_MATCH_CLAIMS_ONLY" if bytes_complete and contract_complete else "HOLD",
                  precheck_status="READY_FOR_HUMAN_REVIEW" if claims_complete and bytes_complete else "HOLD",
                  evidence_checks=byte_results, mode=manifest["mode"], reviewed_at_utc=stamp(now),
                  extensions=manifest["extensions"])
    if manifest.get("trial") is not None:
        from .phase_delivery import summary
        result["phase_evidence"] = summary(manifest, store, now)
    return record_report(manifest, result, store)


def record_report(manifest, report, store):
    key = manifest["run_id"] + "/reports/" + uuid.uuid4().hex + ".json"
    raw = encoded(report)
    store.put_once(key, raw)
    from .notifications import try_enqueue
    result = {"report": report, "report_ref": store.uri(key), "report_sha256": digest(raw)}
    result["notification"] = try_enqueue(manifest, store, report_result=result)
    return result


def hold(handle, store, *, now=None):
    manifest = manifest_for(handle, store)
    report = {"run_id": manifest["run_id"], "precheck_status": "HOLD", "execution_gate": "HOLD",
              "recovery_authorized": False, "cloud_verified": False, "mode": manifest["mode"],
              "reason_code": "WORKFLOW_TASK_FAILED", "reviewed_at_utc": stamp(now or utcnow())}
    if manifest.get("trial") is not None:
        from .phase_delivery import summary
        report["phase_evidence"] = summary(manifest, store, now or utcnow())
    return record_report(manifest, report, store)
