#!/usr/bin/env python3
"""Read-only pre/post activation observations for Osaka's app-off standby.

Trial-bound v0.2 reports can feed DELIVERY_CONFIG but cannot authorize recovery.
Historical v0.1 reports remain supplemental. No sync/apply/scale, Secret read, kubeconfig update or HTTP
application probe. A post-activation invocation only observes manual activation.
"""
import argparse
import copy
import json
from pathlib import Path
import sys

import yaml

from dr_delivery_inputs import ROOT, ROLES, bounded, prepare, references
from dr_precheck import contract as c
from dr_precheck.delivery_adapter import context

PHASES = {"pre-activation": "prepared", "post-activation": "active", "post-cleanup": "prepared"}
ACTIVATION_PROFILES = ("git-source", "pinned-replica-override")


def mapping(value):
    return value if isinstance(value, dict) else {}


def sequence(value):
    return value if isinstance(value, list) else []


def pod_readiness(pod):
    status = mapping(pod.get("status")); phase = status.get("phase")
    if phase in ("Pending", "Succeeded", "Failed"): return False
    if phase != "Running": return None
    conditions = status.get("conditions")
    if not isinstance(conditions, list) or any(not isinstance(x, dict) for x in conditions): return None
    ready = [x.get("status") for x in conditions if x.get("type") == "Ready"]
    if len(ready) != 1 or ready[0] not in ("True", "False"): return None
    return ready[0] == "True" and not pod["metadata"].get("deletionTimestamp")


def secret_references(podspec):
    """Malformed reference structures are unknown, not confirmed missing refs."""
    pulls, volumes = podspec.get("imagePullSecrets", []), podspec.get("volumes", [])
    if not isinstance(pulls, list) or not isinstance(volumes, list): return None
    if any(not isinstance(x, dict) for x in pulls + volumes): return None
    if any("name" not in x or not isinstance(x["name"], str) for x in pulls): return None
    for volume in volumes:
        for key in ("secret", "csi"):
            if key in volume and not isinstance(volume[key], dict): return None
        csi = volume.get("csi", {})
        if "volumeAttributes" in csi and not isinstance(csi["volumeAttributes"], dict): return None
    return references(podspec)


def query_specs():
    return [("api", "", "argoproj.io/v1alpha1"),
            ("namespace", "", "argocd"), ("namespace", "", "labbit")] + [
        (resource, namespace, name) for role in ROLES for resource, namespace, name in (
            ("applications.argoproj.io", "argocd", role),
            ("deployment", "labbit", role),
            ("pods", "labbit", "app.kubernetes.io/instance=" + role))]


def kubectl_reader(executable, target):
    """Empty successful --ignore-not-found output is named-object absence only."""
    def read(resource, namespace, name):
        if (resource, namespace, name) not in query_specs():
            raise ValueError("QUERY_NOT_ALLOWED")
        args = [str(executable), "--context", context(target), "--request-timeout=15s"]
        if resource == "api":
            raw = bounded(args + ["get", "--raw", "/apis/argoproj.io/v1alpha1"])
        else:
            if namespace: args += ["-n", namespace]
            args += ["get", resource]
            args += ["-l", name] if resource == "pods" else [name, "--ignore-not-found"]
            raw = bounded(args + ["-o", "json"])
        if not raw.strip() and resource not in ("api", "pods"):
            return None
        return json.loads(raw)
    return read


def valid_object(obj, resource, namespace, name):
    if not isinstance(obj, dict): return False
    if resource == "api":
        resources = obj.get("resources")
        return (obj.get("groupVersion") == name and isinstance(resources, list)
                and any(isinstance(x, dict) and x.get("name") == "applications"
                        and x.get("namespaced") is True for x in resources))
    metadata = obj.get("metadata")
    if not isinstance(metadata, dict): return False
    if resource == "pods":
        items = obj.get("items")
        return (isinstance(items, list) and not metadata.get("continue")
                and all(isinstance(x, dict) and isinstance(x.get("metadata"), dict)
                        and x["metadata"].get("namespace") == namespace
                        and mapping(x["metadata"].get("labels")).get("app.kubernetes.io/instance") == name.split("=", 1)[1]
                        for x in items))
    return (metadata.get("name") == name
            and (not namespace or metadata.get("namespace") == namespace))


def collect(repo, request, phase, *, reader=None, activation_replicas=None,
            activation_profile="git-source", clock=c.utcnow):
    trial = request.get("trial")
    if trial is not None:
        from dr_precheck.phase_delivery import valid_trial
        if (not valid_trial(trial, request.get("run_id"), request.get("target", {}))
                or trial["phase"] != phase
                or (phase == "post-activation" and (activation_profile != "pinned-replica-override"
                    or activation_replicas != trial["activation_replicas"]))):
            raise ValueError("TRIAL_PHASE_PLAN_MISMATCH")
    if phase not in PHASES or request.get("target", {}).get("stage") != PHASES[phase]:
        raise ValueError("PHASE_TARGET_STAGE_MISMATCH")
    if activation_profile not in ACTIVATION_PROFILES:
        raise ValueError("UNKNOWN_ACTIVATION_PROFILE")
    if phase != "post-activation" and activation_profile != "git-source":
        raise ValueError("ACTIVATION_PROFILE_NOT_APPLICABLE")
    if phase == "post-activation":
        if (not isinstance(activation_replicas, dict) or set(activation_replicas) != set(ROLES)
                or any(type(x) is not int or not 1 <= x <= 100000 for x in activation_replicas.values())):
            raise ValueError("EXPLICIT_ACTIVATION_REPLICAS_REQUIRED")
    elif activation_replicas is not None:
        raise ValueError("ACTIVATION_PLAN_NOT_APPLICABLE")
    # Keep the pinned standby source at replicas0. An activation plan is separate;
    # reading post-activation must never edit Git or require changing its baseline.
    source_request = copy.deepcopy(request)
    source_request.pop("trial", None)
    source_request["target"]["stage"] = "prepared"
    source = prepare(repo, source_request)
    expected = source["delivery_plan"]["workloads"]
    app_sources = {}
    for role in ROLES:
        path = f"apps/aws-osaka/{role}.yaml"
        raw = bounded(["git", "show", f"{request['target']['gitops_revision']}:{path}"], cwd=repo)
        if c.digest(raw) != source["git_source_sha256"][path]: raise ValueError("GIT_BYTES_CHANGED")
        app_spec = yaml.safe_load(raw)["spec"]
        if "sources" in app_spec: raise ValueError("MULTI_SOURCE_GIT_NOT_SUPPORTED")
        app_sources[role] = app_spec["source"]
        if activation_profile == "pinned-replica-override":
            # Only this explicit deviation from the pinned standby source is
            # accepted. Full equality below still rejects all other overrides.
            app_sources[role]["targetRevision"] = request["target"]["gitops_revision"]
            app_sources[role]["helm"]["parameters"] = [
                {"name": "replicaCount", "value": str(activation_replicas[role])}]
    checks, queries, objects = [], [], {}

    def check(name, status, reason):
        checks.append({"check_id": name, "status": status, "reason_code": reason})

    check("PINNED_STANDBY_SOURCE", "PASS", "GIT_REVISION_AND_ZERO_REPLICA_SOURCE_READ")
    for resource, namespace, name in query_specs():
        key = (resource, namespace, name)
        entry = {"resource": resource, "namespace": namespace, "name_or_selector": name,
                 "query_state": "NOT_QUERIED", "observed_at_utc": None,
                 "reason_code": "LIVE_READ_NOT_REQUESTED"}
        if reader is not None:
            try:
                obj = reader(*key)
                if obj is None and resource not in ("api", "pods"):
                    entry.update(query_state="ABSENT", reason_code="NAMED_OBJECT_NOT_FOUND")
                elif valid_object(obj, *key):
                    entry.update(query_state="OBSERVED", reason_code="QUERY_SUCCEEDED")
                    objects[key] = obj
                    if resource == "pods": entry["pod_count"] = len(obj["items"])
                else:
                    raise ValueError("INVALID_OR_INCOMPLETE_RESPONSE")
                entry["observed_at_utc"] = c.stamp(clock())
            except Exception:
                entry.update(query_state="QUERY_FAILED", reason_code="LIVE_READ_OR_RESPONSE_UNVERIFIED")
        queries.append(entry)
    by_key = {(x["resource"], x["namespace"], x["name_or_selector"]): x for x in queries}
    for key in query_specs()[:3]:
        obj = objects.get(key)
        name = "ARGO_API" if key[0] == "api" else "NAMESPACE_" + key[2].upper()
        if obj is None:
            check(name, "NOT_VERIFIED", "API_OR_NAMESPACE_UNVERIFIED")
        elif key[0] == "namespace" and mapping(obj.get("status")).get("phase") != "Active":
            known = mapping(obj.get("status")).get("phase") == "Terminating"
            check(name, "FAIL" if known else "NOT_VERIFIED",
                  "NAMESPACE_NOT_ACTIVE" if known else "NAMESPACE_PHASE_UNVERIFIED")
        else:
            check(name, "PASS", "API_OR_NAMESPACE_OBSERVED")
    for role in ROLES:
        prefix = role.upper()
        for resource, namespace in (("applications.argoproj.io", "argocd"), ("deployment", "labbit")):
            key = (resource, namespace, role)
            query = by_key[key]; obj = objects.get(key)
            label = prefix + ("_APPLICATION" if resource.startswith("applications") else "_DEPLOYMENT")
            if query["query_state"] == "ABSENT":
                # A missing API/namespace cannot masquerade as an absent workload.
                prerequisites = (objects.get(query_specs()[0]) is not None
                                 and all(mapping(mapping(objects.get(x)).get("status")).get("phase") == "Active"
                                         for x in query_specs()[1:3]))
                if phase != "post-activation" and prerequisites:
                    check(label, "PASS", "APP_NOT_REGISTERED_IN_STANDBY")
                else:
                    check(label, "FAIL" if phase == "post-activation" and prerequisites else "NOT_VERIFIED",
                          "REQUIRED_ACTIVE_OBJECT_ABSENT" if prerequisites else "ABSENCE_CONTEXT_UNVERIFIED")
                continue
            if obj is None:
                check(label, "NOT_VERIFIED", "OBJECT_READ_UNVERIFIED"); continue
            missing, conflict = False, False
            def compare(got, want):
                nonlocal missing, conflict
                if got is None: missing = True
                elif type(got) is not type(want) or got != want: conflict = True
            if resource.startswith("applications"):
                # Argo's multi-source configuration can supersede source. This
                # single-source profile must not attest an ignored declaration.
                if "sources" in mapping(obj.get("spec")): conflict = True
                compare(mapping(obj.get("spec")).get("source"), app_sources[role])
                compare(mapping(obj.get("spec")).get("destination"),
                        {"server": "https://kubernetes.default.svc", "namespace": "labbit"})
                if phase == "post-activation":
                    status = mapping(obj.get("status"))
                    compare(mapping(status.get("sync")).get("revision"), request["target"]["gitops_revision"])
                    compare(mapping(status.get("sync")).get("status"), "Synced")
                    compare(mapping(status.get("health")).get("status"), "Healthy")
            else:
                spec = mapping(obj.get("spec")); status = mapping(obj.get("status"))
                podspec = mapping(mapping(spec.get("template")).get("spec"))
                compare(spec.get("replicas"), 0 if phase != "post-activation" else activation_replicas[role])
                containers = sequence(podspec.get("containers"))
                selected = [x for x in containers if isinstance(x, dict) and x.get("name") == "common-app"]
                compare(selected[0].get("image") if len(selected) == 1 else None,
                        expected[role]["image_repository"] + ":" + expected[role]["image_tag"])
                refs = secret_references(podspec) if podspec else None
                if refs is None: missing = True
                elif not set(expected[role]["secret_refs"]).issubset(refs): conflict = True
                generation = obj["metadata"].get("generation"); observed = status.get("observedGeneration")
                if type(generation) is not int or type(observed) is not int or observed < generation:
                    missing = True
                else:
                    compare(status.get("readyReplicas", 0), 0 if phase != "post-activation" else activation_replicas[role])
                    if phase == "post-activation":
                        compare(status.get("availableReplicas", 0), activation_replicas[role])
            check(label, "FAIL" if conflict else "NOT_VERIFIED" if missing else "PASS",
                  "DECLARED_OR_LIVE_MISMATCH" if conflict else "OBJECT_FIELDS_UNVERIFIED" if missing else "SCOPED_METADATA_MATCH")
        key = ("pods", "labbit", "app.kubernetes.io/instance=" + role)
        pods = objects.get(key)
        if pods is None:
            check(prefix + "_PODS", "NOT_VERIFIED", "POD_LIST_UNVERIFIED")
        elif phase != "post-activation":
            check(prefix + "_PODS", "PASS" if not pods["items"] else "FAIL",
                  "COMPLETE_SELECTOR_LIST_EMPTY" if not pods["items"] else "UNEXPECTED_STANDBY_APP_PODS")
        else:
            readiness = [pod_readiness(p) for p in pods["items"]]
            unknown = any(x is None for x in readiness)
            enough = readiness.count(True) >= activation_replicas[role]
            check(prefix + "_PODS", "NOT_VERIFIED" if unknown else "PASS" if enough else "FAIL",
                  "POD_STATUS_UNVERIFIED" if unknown else "SELECTOR_READY_COUNT_ONLY" if enough else "INSUFFICIENT_SELECTOR_READY_PODS")
    for name, reason in (("REQUIRED_SETTINGS", "SECRET_EXISTENCE_AND_MOUNT_NOT_READ"),
                         ("RUNTIME_PROVENANCE", "POD_OWNERSHIP_DIGEST_NOT_ATTESTED"),
                         ("SERVICE_FUNCTIONS", "API_AUTH_DB_CONNECTOR_NOT_PROBED"),
                         ("SINGLE_WRITER", "WRITE_FENCING_NOT_PROBED")):
        check(name, "NOT_VERIFIED", reason)
    end = c.stamp(clock())
    return {"schema_version": "labbit.dr.delivery-phase-report.v0.2-proposal" if trial is not None else "labbit.dr.delivery-phase-report.v0.1-proposal",
            **copy.deepcopy(request), "phase": phase, "requested_context": context(request["target"]),
            "activation_replicas": copy.deepcopy(activation_replicas),
            "activation_profile": activation_profile,
            "git_source_sha256": source["git_source_sha256"], "standby_workloads": expected,
            "checks": checks, "queries": queries, "collected_at_utc": end,
            "phase_status": "FAIL" if any(x["status"] == "FAIL" for x in checks) else "NOT_VERIFIED",
            "delivery_config_status": "NOT_VERIFIED", "legacy_adapter_compatible": False,
            "freshness_policy_verified": False,
            "execution_gate": "HOLD", "recovery_authorized": False, "cloud_verified": False,
            "post_activation_execution": "DEFERRED_UNTIL_MANUAL_ACTIVATION" if phase == "pre-activation" else "READ_ONLY_OBSERVATION"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--phase", choices=PHASES, required=True)
    parser.add_argument("--activation-replicas", type=Path)
    parser.add_argument("--activation-profile", choices=ACTIVATION_PROFILES, default="git-source")
    parser.add_argument("--kubectl", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.request.stat().st_size > c.MAX_BYTES: raise ValueError()
        request = json.loads(args.request.read_bytes())
        activation = None
        if args.activation_replicas:
            if args.activation_replicas.stat().st_size > c.MAX_BYTES: raise ValueError()
            activation = json.loads(args.activation_replicas.read_bytes())
        output = args.output.resolve()
        if not output.is_relative_to((ROOT / ".local").resolve()): raise ValueError()
        reader = kubectl_reader(args.kubectl, request["target"]) if args.kubectl else None
        result = collect(args.repo, request, args.phase, reader=reader, activation_replicas=activation,
                         activation_profile=args.activation_profile)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream: stream.write(c.encoded(result))
        print(json.dumps({"phase": args.phase, "phase_status": result["phase_status"], "execution_gate": "HOLD"}))
        return 0
    except Exception:
        print("DELIVERY_PHASE_READ_FAILED", file=sys.stderr); return 2


if __name__ == "__main__": raise SystemExit(main())
