"""Bounded imported Delivery observations -> verdict -> Evidence, always HOLD.

Reads only this RUN's pre-uploaded input from the configured artifact store.
No Git/kubectl/network probe here; source authentication remains a separate gate.
"""
import copy
import json
import re

from dr_preflight_contract.delivery_verdict import judge_osaka_delivery
from . import contract as c
from .identity_adapter import normalized_time

INPUT_SCHEMA = "labbit.dr.delivery-input-preparation.v0.2-proposal"
SCHEMA = "labbit.dr.delivery-evidence.v0.1-proposal"
ROLES = ("backend", "web")
APP_FIELDS = ("revision", "sync_status", "health_status", "source_matches_pinned")
DEPLOY_FIELDS = ("image_tag", "image_repository", "spec_replicas", "ready_replicas", "secret_refs")
STATES = ("OBSERVED", "QUERY_FAILED", "NOT_QUERIED")
REASONS = ("QUERY_SUCCEEDED", "LIVE_READ_FAILED", "LIVE_READ_NOT_REQUESTED")


def context(target):
    return f"arn:aws:eks:ap-northeast-3:{target['account_id']}:cluster/{target['eks_cluster_name']}"


def valid_plan(plan, target):
    if (not isinstance(plan, dict) or set(plan) != {"account_id", "region", "gitops_revision", "stage", "workloads"}
            or any(plan.get(k) != target[k] for k in ("account_id", "region", "gitops_revision", "stage"))
            or not isinstance(plan["workloads"], dict) or set(plan["workloads"]) != set(ROLES)):
        return False
    for role in ROLES:
        item = plan["workloads"][role]
        keys = {"image_tag", "image_repository", "replicas", "secret_refs"}
        if target["stage"] == "active": keys.add("image_digest")
        if (not isinstance(item, dict) or set(item) != keys
                or not isinstance(item.get("image_repository"), str)
                or re.fullmatch(r"[a-z0-9][a-z0-9._:/-]{0,299}", item["image_repository"]) is None
                or not isinstance(item.get("secret_refs"), list) or not 0 < len(item["secret_refs"]) <= 20
                or any(not isinstance(x, str) or re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", x) is None for x in item["secret_refs"])
                or len(set(item["secret_refs"])) != len(item["secret_refs"])):
            return False
    # Pure predicate owns the tag/replica/stage/digest rules; empty observations cannot PASS.
    return judge_osaka_delivery(plan, {})["reason_code"] not in ("INVALID_PLAN", "INVALID_WORKLOAD_PLAN")


def input_key(manifest):
    return manifest["run_id"] + "/inputs/delivery.json"


def query_specs():
    return [(role, resource, namespace, name) for role in ROLES for resource, namespace, name in (
        ("applications.argoproj.io", "argocd", role), ("deployment", "labbit", role),
        ("pods", "labbit", f"app.kubernetes.io/instance={role}"))]


def scalar(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_./:@-]{1,300}", value) else None


def clean_field(key, value):
    if key == "source_matches_pinned": return value if type(value) is bool else None
    if key in ("spec_replicas", "ready_replicas"):
        return value if type(value) is int and -1 <= value <= 100000 else None
    if key == "secret_refs":
        if not isinstance(value, list) or len(value) > 20: return None
        return sorted(set(value)) if all(isinstance(x, str) and re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", x) for x in value) else None
    return scalar(value)


def normalize(snapshot, manifest):
    if (not isinstance(snapshot, dict) or snapshot.get("schema_version") != INPUT_SCHEMA
            or snapshot.get("run_id") != manifest["run_id"] or snapshot.get("target") != manifest["target"]
            or snapshot.get("plan_ref") != manifest["extensions"]["plan_ref"]
            or snapshot.get("requested_context") != context(manifest["target"])
            or snapshot.get("delivery_plan") != manifest["delivery_plan"]):
        raise ValueError("DELIVERY_INPUT_CONTEXT_MISMATCH")
    queries = snapshot.get("queries")
    if not isinstance(queries, list) or len(queries) != 6: raise ValueError("DELIVERY_QUERY_SET_INVALID")
    sources = snapshot.get("git_source_sha256")
    paths = {p for role in ROLES for p in (f"environments/aws-osaka/apps/{role}-values.yaml", f"apps/aws-osaka/{role}.yaml")}
    if (not isinstance(sources, dict) or set(sources) != paths
            or any(not isinstance(x, str) or re.fullmatch(r"[a-f0-9]{64}", x) is None for x in sources.values())):
        raise ValueError("DELIVERY_GIT_EVIDENCE_MISSING")
    observations = snapshot.get("observations")
    observations = observations if isinstance(observations, dict) else {}
    apps = observations.get("apps"); apps = apps if isinstance(apps, dict) else {}
    result = {"schema_version": INPUT_SCHEMA, "run_id": manifest["run_id"], "target": copy.deepcopy(manifest["target"]),
              "plan_ref": manifest["extensions"]["plan_ref"], "requested_context": context(manifest["target"]),
              "delivery_plan": copy.deepcopy(manifest["delivery_plan"]), "git_source_sha256": copy.deepcopy(sources),
              "collected_at_utc": normalized_time(snapshot.get("collected_at_utc")), "queries": [],
              "observations": {"gitops": {"revision": scalar(observations.get("gitops", {}).get("revision"))
                                        if isinstance(observations.get("gitops"), dict) else None}, "apps": {}}}
    for query, (role, resource, namespace, name) in zip(queries, query_specs()):
        if (not isinstance(query, dict) or any(query.get(k) != v for k,v in
                {"resource": resource, "namespace": namespace, "name_or_selector": name}.items())):
            raise ValueError("DELIVERY_QUERY_CONTEXT_MISMATCH")
        state = query.get("query_state"); state = state if state in STATES else "QUERY_FAILED"
        reason = query.get("reason_code"); reason = reason if reason in REASONS else "LIVE_READ_FAILED"
        result["queries"].append({"resource": resource, "namespace": namespace, "name_or_selector": name,
            "query_state": state, "reason_code": reason, "observed_at_utc": normalized_time(query.get("observed_at_utc"))})
        item = apps.get(role); item = item if isinstance(item, dict) else {}
        output = result["observations"]["apps"].setdefault(role, {})
        fields = APP_FIELDS if resource == "applications.argoproj.io" else DEPLOY_FIELDS if resource == "deployment" else ()
        if state == "OBSERVED": output.update({key: clean_field(key, item.get(key)) for key in fields})
        # Prepared input helper has no owner-bound active Pod/mount proof. Never infer it from bare claims.
        output.update(secret_mount_verified=False, running_image_digest=None)
    return result


def load_input(manifest, store):
    expected = manifest["delivery_input"]
    wrapper = {"schema_version": SCHEMA, "run_id": manifest["run_id"], "target": copy.deepcopy(manifest["target"]),
               "input_evidence": copy.deepcopy(expected), "input_state": "NOT_VERIFIED",
               "reason_code": "DELIVERY_INPUT_UNAVAILABLE", "snapshot": None}
    try: raw = store.get(input_key(manifest))
    except Exception: return wrapper
    if raw is None: return wrapper
    if not isinstance(raw, bytes) or not 0 < len(raw) <= c.MAX_BYTES: return wrapper
    if c.digest(raw) != expected["sha256"]:
        return {**wrapper, "input_state": "FAIL", "reason_code": "DELIVERY_INPUT_HASH_MISMATCH"}
    try: snapshot = normalize(json.loads(raw), manifest)
    except Exception: return {**wrapper, "reason_code": "DELIVERY_INPUT_CONTEXT_OR_FORMAT_INVALID"}
    return {**wrapper, "input_state": "OBSERVED", "reason_code": "DELIVERY_INPUT_BYTES_MATCH_ONLY", "snapshot": snapshot}


def verdict(wrapper, manifest, now):
    status, reason, observed = wrapper["input_state"], wrapper["reason_code"], None
    snapshot = wrapper["snapshot"]
    if status == "OBSERVED":
        assessed = judge_osaka_delivery(manifest["delivery_plan"], snapshot["observations"])
        status, reason = assessed["status"], assessed["reason_code"]
        missing, conflicts = False, False
        for role in ROLES:
            item = snapshot["observations"]["apps"][role]
            desired = manifest["delivery_plan"]["workloads"][role]
            for key, want in (("source_matches_pinned", True), ("image_repository", desired["image_repository"])):
                got = item.get(key)
                if got is None: missing = True
                elif got != want: conflicts = True
        times = [x["observed_at_utc"] for x in snapshot["queries"] if x["observed_at_utc"] is not None]
        observed = min(times, key=c.parse_time) if times else None
        valid = False
        try:
            end = c.parse_time(snapshot["collected_at_utc"])
            valid = c.valid_ttl(manifest["max_age_seconds"]) and end <= now
            for query in snapshot["queries"]:
                at = c.parse_time(query["observed_at_utc"])
                valid = valid and query["query_state"] == "OBSERVED" and at <= end and 0 <= (now-at).total_seconds() <= manifest["max_age_seconds"]
        except (TypeError, ValueError, OverflowError): valid = False
        if conflicts: status, reason = "FAIL", "DELIVERY_SOURCE_OR_REPOSITORY_MISMATCH"
        if (missing or not valid or manifest["target"]["stage"] == "active") and status != "FAIL":
            status, reason = "NOT_VERIFIED", "DELIVERY_METADATA_OR_ACTIVE_PROVENANCE_UNVERIFIED"
    return {"check_id": "DELIVERY_CONFIG", "run_id": manifest["run_id"], "target": copy.deepcopy(manifest["target"]),
            "source": "GITOPS_OR_K8S", "status": status, "reason_code": reason, "observed_at_utc": observed}


def collect_and_judge(manifest, store, *, now):
    wrapper = load_input(manifest, store)
    return verdict(wrapper, manifest, now), c.encoded(wrapper)


def review_bytes(raw, manifest, *, now, store):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= c.MAX_BYTES: raise ValueError("DELIVERY_EVIDENCE_SIZE_INVALID")
    wrapper = json.loads(raw)
    current = load_input(manifest, store)
    if c.encoded(current) == raw: return verdict(current, manifest, now)
    # Never upgrade an old record after the input changes or disappears.
    if (not isinstance(wrapper, dict) or wrapper.get("schema_version") != SCHEMA
            or wrapper.get("run_id") != manifest["run_id"] or wrapper.get("target") != manifest["target"]
            or wrapper.get("input_evidence") != manifest["delivery_input"]):
        raise ValueError("DELIVERY_EVIDENCE_CONTEXT_MISMATCH")
    if current["input_state"] == "FAIL": return verdict(current, manifest, now)
    result = verdict(current, manifest, now)
    return {**result, "status": "NOT_VERIFIED", "reason_code": "DELIVERY_INPUT_CHANGED_OR_UNAVAILABLE"}
