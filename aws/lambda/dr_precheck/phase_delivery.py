"""Trial-bound imported phase observations. No cloud calls or recovery authority.

Metadata claims are not independently attested provider responses. Even complete
metadata leaves the four safety/function checks NOT_VERIFIED and the run HOLD.
"""
import copy
import json
import re

from . import contract as c
from .delivery_adapter import context, input_key
from .identity_adapter import normalized_time
from .storage import ConflictError

PHASES = {"pre-activation": "prepared", "post-activation": "active", "post-cleanup": "prepared"}
UNVERIFIED = {
    "REQUIRED_SETTINGS": "SECRET_EXISTENCE_AND_MOUNT_NOT_READ",
    "RUNTIME_PROVENANCE": "POD_OWNERSHIP_DIGEST_NOT_ATTESTED",
    "SERVICE_FUNCTIONS": "API_AUTH_DB_CONNECTOR_NOT_PROBED",
    "SINGLE_WRITER": "WRITE_FENCING_NOT_PROBED",
}
CHECK_IDS = ("PINNED_STANDBY_SOURCE", "ARGO_API", "NAMESPACE_ARGOCD", "NAMESPACE_LABBIT",
             "BACKEND_APPLICATION", "BACKEND_DEPLOYMENT", "BACKEND_PODS",
             "WEB_APPLICATION", "WEB_DEPLOYMENT", "WEB_PODS", *UNVERIFIED)
INPUT_SCHEMA = "labbit.dr.delivery-phase-report.v0.2-proposal"
SCHEMA = "labbit.dr.delivery-phase-evidence.v0.1-proposal"
CHECK_REASONS = {
    "GIT_REVISION_AND_ZERO_REPLICA_SOURCE_READ", "API_OR_NAMESPACE_UNVERIFIED",
    "NAMESPACE_NOT_ACTIVE", "NAMESPACE_PHASE_UNVERIFIED", "API_OR_NAMESPACE_OBSERVED",
    "APP_NOT_REGISTERED_IN_STANDBY", "REQUIRED_ACTIVE_OBJECT_ABSENT", "ABSENCE_CONTEXT_UNVERIFIED",
    "OBJECT_READ_UNVERIFIED", "DECLARED_OR_LIVE_MISMATCH", "OBJECT_FIELDS_UNVERIFIED", "SCOPED_METADATA_MATCH",
    "POD_LIST_UNVERIFIED", "COMPLETE_SELECTOR_LIST_EMPTY", "UNEXPECTED_STANDBY_APP_PODS",
    "POD_STATUS_UNVERIFIED", "SELECTOR_READY_COUNT_ONLY", "INSUFFICIENT_SELECTOR_READY_PODS", *UNVERIFIED.values(),
}


def valid_trial(trial, run_id, target):
    if (not isinstance(trial, dict) or set(trial) != {"trial_id", "phase", "run_ids", "activation_replicas"}
            or not c.valid_run_id(trial.get("trial_id")) or not isinstance(trial.get("phase"), str)
            or trial["phase"] not in PHASES
            or not isinstance(trial.get("run_ids"), dict) or set(trial["run_ids"]) != set(PHASES)
            or any(not c.valid_run_id(x) for x in trial["run_ids"].values())
            or len(set(trial["run_ids"].values())) != len(PHASES)
            or trial["run_ids"][trial["phase"]] != run_id
            or target.get("stage") != PHASES[trial["phase"]]):
        return False
    replicas = trial.get("activation_replicas")
    return (isinstance(replicas, dict) and set(replicas) == {"backend", "web"}
            and all(type(x) is int and 1 <= x <= 100000 for x in replicas.values()))


def anchor_key(trial):
    # No overlap with RUN/manifest.json, including a RUN literally named trials.
    return "trials/" + trial["trial_id"] + "/trial.json"


def anchor_value(request):
    trial = request["trial"]
    return {"schema_version": "labbit.dr.trial.v0.1-proposal", "trial_id": trial["trial_id"],
            "target_identity": {k: v for k, v in request["target"].items() if k != "stage"},
            "plan_ref": request["plan_ref"], "max_age_seconds": request["max_age_seconds"],
            "run_ids": copy.deepcopy(trial["run_ids"]),
            "activation_replicas": copy.deepcopy(trial["activation_replicas"])}


def bind_trial(request, store):
    key, raw = anchor_key(request["trial"]), c.encoded(anchor_value(request))
    try:
        store.put_once(key, raw)
    except ConflictError:
        pass
    if store.get(key) != raw:
        raise ConflictError("TRIAL_ID_ALREADY_BOUND_TO_DIFFERENT_PLAN")
    return {"ref": store.uri(key), "sha256": c.digest(raw)}


def query_specs():
    return [("api", "", "argoproj.io/v1alpha1"), ("namespace", "", "argocd"),
            ("namespace", "", "labbit")] + [(resource, namespace, name)
        for role in ("backend", "web") for resource, namespace, name in (
            ("applications.argoproj.io", "argocd", role), ("deployment", "labbit", role),
            ("pods", "labbit", "app.kubernetes.io/instance=" + role))]


def normalize(snapshot, manifest):
    trial = manifest["trial"]
    active = trial["phase"] == "post-activation"
    if (not isinstance(snapshot, dict) or snapshot.get("schema_version") != INPUT_SCHEMA
            or any(snapshot.get(k) != manifest[k] for k in ("run_id", "target", "trial"))
            or snapshot.get("phase") != trial["phase"]
            or snapshot.get("plan_ref") != manifest["extensions"]["plan_ref"]
            or snapshot.get("requested_context") != context(manifest["target"])
            or snapshot.get("activation_profile") != ("pinned-replica-override" if active else "git-source")
            or snapshot.get("activation_replicas") != (trial["activation_replicas"] if active else None)
            or snapshot.get("execution_gate") != "HOLD"
            or snapshot.get("recovery_authorized") is not False or snapshot.get("cloud_verified") is not False):
        raise ValueError("PHASE_CONTEXT_INVALID")
    checks = snapshot.get("checks")
    if (not isinstance(checks, list) or len(checks) != len(CHECK_IDS)
            or any(not isinstance(x, dict) or x.get("check_id") != name
                   or x.get("status") not in c.STATUSES
                   or not isinstance(x.get("reason_code"), str)
                   or x["reason_code"] not in CHECK_REASONS
                   for x, name in zip(checks, CHECK_IDS))
            or any(x["status"] != "NOT_VERIFIED" or x["reason_code"] != UNVERIFIED[x["check_id"]]
                   for x in checks if x["check_id"] in UNVERIFIED)):
        raise ValueError("PHASE_CHECKS_INVALID")
    checks = [{k: x[k] for k in ("check_id", "status", "reason_code")} for x in checks]
    status = "FAIL" if any(x["status"] == "FAIL" for x in checks) else "NOT_VERIFIED"
    if snapshot.get("phase_status") != status or snapshot.get("delivery_config_status") != "NOT_VERIFIED":
        raise ValueError("PHASE_STATUS_INVALID")
    paths = {p for role in ("backend", "web") for p in
             (f"apps/aws-osaka/{role}.yaml", f"environments/aws-osaka/apps/{role}-values.yaml")}
    sources = snapshot.get("git_source_sha256")
    if (not isinstance(sources, dict) or set(sources) != paths
            or any(not isinstance(x, str) or re.fullmatch(r"[a-f0-9]{64}", x) is None for x in sources.values())):
        raise ValueError("PHASE_GIT_REFERENCES_INVALID")
    queries = snapshot.get("queries")
    if not isinstance(queries, list) or len(queries) != 9:
        raise ValueError("PHASE_QUERIES_INVALID")
    selected = []
    reasons = {"OBSERVED": "QUERY_SUCCEEDED", "ABSENT": "NAMED_OBJECT_NOT_FOUND",
               "QUERY_FAILED": "LIVE_READ_OR_RESPONSE_UNVERIFIED", "NOT_QUERIED": "LIVE_READ_NOT_REQUESTED"}
    for q, (resource, namespace, name) in zip(queries, query_specs()):
        if (not isinstance(q, dict) or any(q.get(k) != v for k, v in
                {"resource": resource, "namespace": namespace, "name_or_selector": name}.items())
                or q.get("query_state") not in reasons or q.get("reason_code") != reasons[q["query_state"]]
                or (q["query_state"] == "ABSENT" and resource in ("api", "pods"))):
            raise ValueError("PHASE_QUERY_CONTEXT_INVALID")
        selected.append({k: q.get(k) for k in
                         ("resource", "namespace", "name_or_selector", "query_state", "reason_code", "observed_at_utc")})
        selected[-1]["observed_at_utc"] = normalized_time(q.get("observed_at_utc"))
    # Deliberately do not import arbitrary fields, raw provider objects or secrets.
    return {"checks": checks, "queries": selected, "git_source_sha256": sources,
            "collected_at_utc": normalized_time(snapshot.get("collected_at_utc")), "phase_status": status}


def load_input(manifest, store):
    wrapper = {"schema_version": SCHEMA, "run_id": manifest["run_id"], "target": manifest["target"],
               "trial": manifest["trial"], "input_evidence": manifest["delivery_input"],
               "trial_evidence": manifest["trial_evidence"], "input_state": "NOT_VERIFIED",
               "reason_code": "PHASE_INPUT_UNAVAILABLE", "snapshot": None}
    try:
        anchor = store.get(anchor_key(manifest["trial"]))
        if anchor != c.encoded(anchor_value({**manifest, "plan_ref": manifest["extensions"]["plan_ref"]})):
            return {**wrapper, "reason_code": "TRIAL_ANCHOR_UNAVAILABLE_OR_CHANGED"}
        raw = store.get(input_key(manifest))
        if not isinstance(raw, bytes) or not 0 < len(raw) <= c.MAX_BYTES:
            return wrapper
        if c.digest(raw) != manifest["delivery_input"]["sha256"]:
            return {**wrapper, "input_state": "FAIL", "reason_code": "PHASE_INPUT_HASH_MISMATCH"}
        snapshot = normalize(json.loads(raw), manifest)
    except Exception:
        return {**wrapper, "reason_code": "PHASE_INPUT_CONTEXT_OR_FORMAT_INVALID"}
    return {**wrapper, "input_state": "OBSERVED", "reason_code": "PHASE_IMPORTED_METADATA_ONLY", "snapshot": snapshot}


def verdict(wrapper, manifest, now):
    status, reason, observed = wrapper["input_state"], wrapper["reason_code"], None
    snapshot = wrapper["snapshot"]
    if snapshot is not None:
        status, reason = snapshot["phase_status"], "PHASE_FOUR_REQUIRED_CHECKS_UNVERIFIED"
        if status == "FAIL": reason = "PHASE_METADATA_FAILURE_RECORDED"
        times = []
        fresh = True
        try:
            end = c.parse_time(snapshot["collected_at_utc"])
            fresh = end <= now and c.valid_ttl(manifest["max_age_seconds"])
            for q in snapshot["queries"]:
                if q["query_state"] not in ("OBSERVED", "ABSENT"):
                    fresh = False
                    continue
                at = c.parse_time(q["observed_at_utc"])
                times.append(at)
                fresh = fresh and at <= end and 0 <= (now - at).total_seconds() <= manifest["max_age_seconds"]
        except (TypeError, ValueError, OverflowError):
            fresh = False
        observed = c.stamp(min(times)) if times else None
        if not fresh and status != "FAIL": reason = "PHASE_OBSERVATION_NOT_FRESH_OR_INCOMPLETE"
    return {"check_id": "DELIVERY_CONFIG", "run_id": manifest["run_id"], "target": manifest["target"],
            "source": "GITOPS_OR_K8S", "status": "NOT_VERIFIED" if status == "OBSERVED" else status,
            "reason_code": reason, "observed_at_utc": observed}


def collect_and_judge(manifest, store, *, now):
    wrapper = load_input(manifest, store)
    return verdict(wrapper, manifest, now), c.encoded(wrapper)


def review_bytes(raw, manifest, *, now, store):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= c.MAX_BYTES:
        raise ValueError("PHASE_EVIDENCE_SIZE_INVALID")
    current = load_input(manifest, store)
    if c.encoded(current) == raw:
        return verdict(current, manifest, now)
    old = json.loads(raw)
    if (not isinstance(old, dict) or any(old.get(k) != current[k] for k in
            ("schema_version", "run_id", "target", "trial", "input_evidence", "trial_evidence"))):
        raise ValueError("PHASE_EVIDENCE_CONTEXT_INVALID")
    assessed = verdict(current, manifest, now)
    return {**assessed, "status": "FAIL" if assessed["status"] == "FAIL" else "NOT_VERIFIED",
            "reason_code": "PHASE_INPUT_CHANGED_OR_UNAVAILABLE"}


def summary(manifest, store, now):
    current = load_input(manifest, store)
    assessed = verdict(current, manifest, now)
    return {"trial": copy.deepcopy(manifest["trial"]), "trial_evidence": manifest["trial_evidence"],
            "input_evidence": manifest["delivery_input"], "input_state": current["input_state"],
            "status": assessed["status"], "reason_code": assessed["reason_code"],
            "observed_at_utc": assessed["observed_at_utc"],
            "collected_at_utc": current["snapshot"]["collected_at_utc"] if current["snapshot"] else None,
            "required_unverified_checks": [{"check_id": k, "status": "NOT_VERIFIED", "reason_code": v}
                                           for k, v in UNVERIFIED.items()],
            "provider_provenance_verified": False, "cleanup_ownership_verified": False,
            "cross_phase_order_verified": False}
