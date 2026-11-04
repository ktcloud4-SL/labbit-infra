"""Offline scheduling budget from actual Mock resources and pinned rendered charts.

No AWS writes. This checks requests/limits and configuration, not measured RSS,
load, OOM-free operation, or actual node joining. App values are a Delivery contract.
"""
import argparse
import base64
import copy
from email import message_from_bytes
import json
import math
from pathlib import Path
import subprocess
import tempfile

import jsonschema
import yaml


ROOT = Path(__file__).resolve().parents[1]
CAPACITY = ROOT / "aws/terraform/environments/osaka/capacity"


def memory(value):
    for unit, scale in (("Gi", 1024), ("Mi", 1), ("Ki", 1 / 1024)):
        if str(value).endswith(unit):
            return float(str(value)[:-len(unit)]) * scale
    return float(value) / 1048576


def cpu(value):
    return float(value[:-1]) if str(value).endswith("m") else float(value) * 1000


def pod_budget(spec):
    def container(c):
        r = c.get("resources", {})
        assert r.get("requests", {}).get("memory"), f"Missing memory request: {c['name']}"
        assert r.get("requests", {}).get("cpu"), f"Missing CPU request: {c['name']}"
        assert r.get("limits", {}).get("memory"), f"Missing memory limit: {c['name']}"
        result = (cpu(r["requests"]["cpu"]), memory(r["requests"]["memory"]), memory(r["limits"]["memory"]))
        assert result[1] <= result[2], c['name']
        return result
    regular = [container(c) for c in spec["containers"]]
    total = [sum(c[i] for c in regular) for i in range(3)]
    for c in spec.get("initContainers", []):
        # Argo's copyutil/redis init have no explicit budget; kubelet does not
        # reserve resources for them. Reserve 64Mi/10m here as an unmeasured bound.
        budget = container(c) if c.get("resources", {}).get("requests", {}).get("memory") else (10, 32, 64)
        total = [max(total[i], budget[i]) for i in range(3)]
    return total


def load_workloads(mode="standby"):
    assert mode in ("standby", "active"), mode
    workloads = json.loads((CAPACITY / "workloads.json").read_text())
    if mode == "active":
        overrides = json.loads((CAPACITY / "worker-active-overrides.json").read_text())
        assert set(overrides) == {"backend"} and set(overrides["backend"]) == {"env"}
        workloads["backend"].update(overrides["backend"])
    expected = "api,realtime,worker" if mode == "active" else "api,realtime"
    assert {e["name"]: e["value"] for e in workloads["backend"]["env"]}["LABBIT_RUNTIME_ROLES"] == expected
    return workloads


def analyze(documents, plan, helm, mode="standby", chart=None):
    changes = plan["resource_changes"]
    groups = {c["change"]["after"]["labels"]["labbit.io/node-role"]: c["change"]["after"] for c in changes if c["type"] == "aws_eks_node_group"}
    assert {k: v["scaling_config"][0]["desired_size"] for k, v in groups.items()} == {"platform": 1, "gitops": 1, "service": 1, "observability": 0}
    assert all(groups[k]["instance_types"] == ["t3.medium"] for k in groups)
    for k in ("platform", "gitops", "service"):
        assert groups[k]["capacity_type"] == ("SPOT" if k == "service" else "ON_DEMAND")
        assert len(groups[k]["subnet_ids"]) == 1, groups[k]
    assert not any(c["type"] == "aws_eks_addon" and c["change"]["after"]["addon_name"] == "aws-ebs-csi-driver" for c in changes)
    launch_templates = [c["change"]["after"] for c in changes if c["type"] == "aws_launch_template"]
    assert len(launch_templates) == 4
    for lt in launch_templates:
        msg = message_from_bytes(base64.b64decode(lt["user_data"]))
        configs = [yaml.safe_load(p.get_payload(decode=True)) for p in msg.walk() if p.get_content_type() == "application/node.eks.aws"]
        assert any(c["spec"].get("kubelet", {}).get("config", {}).get("maxPods") == 17 for c in configs)
    addons = json.loads((CAPACITY / "addons.json").read_text())
    assert addons["vpc-cni"]["configuration"]["enableNetworkPolicy"] == "true"
    assert addons["vpc-cni"]["configuration"]["env"]["NETWORK_POLICY_ENFORCING_MODE"] == "standard"
    actual_addons = {c["change"]["after"]["addon_name"]: c for c in changes if c["type"] == "aws_eks_addon"}
    assert set(actual_addons) == set(addons)
    for name, addon in addons.items():
        jsonschema.validate(addon["configuration"], json.loads((CAPACITY / f"{name}-schema.json").read_text()))
        a = actual_addons[name]["change"]["after"]
        assert a["addon_version"] == addon["version"]
        assert json.loads(a["configuration_values"]) == addon["configuration"]
    assert 'before_compute' in actual_addons['vpc-cni']['address']
    # Managed add-on manifests are not Helm charts: budget exact configured
    # containers; defaults without a version-specific manifest remain unverified.
    for name, addon in addons.items():
        conf = addon["configuration"]
        containers = [{"name": name, "resources": conf["resources"]}]
        if name == "vpc-cni":
            containers.append({"name": "network-policy-agent", "resources": conf["nodeAgent"]["resources"]})
        spec = {"containers": containers}
        if name == "vpc-cni":
            spec["initContainers"] = [{"name": "cni-init", "resources": conf["init"]["resources"]}]
        if name == "coredns":
            spec["nodeSelector"] = conf["nodeSelector"]
        documents.append({"kind": "Deployment" if name == "coredns" else "DaemonSet", "metadata": {"name": name}, "spec": {"replicas": conf.get("replicaCount", 1), "template": {"spec": spec}}})
    workloads = load_workloads(mode)
    with tempfile.TemporaryDirectory() as tmp:
        for name, values in workloads.items():
            assert values["replicaCount"] == 1 and values["podAnnotations"]["sidecar.istio.io/inject"] == "true"
            assert not any(values[k] for k in ("extraInitContainers", "extraVolumes", "extraObjects"))
            values_path = Path(tmp) / "values.json"
            values_path.write_text(json.dumps(values))
            result = subprocess.run([helm, "template", name, str(chart or CAPACITY / "upstream/charts/common-app"), "--values", str(values_path)], capture_output=True, encoding="utf-8", check=True)
            for doc in yaml.safe_load_all(result.stdout):
                if not doc:
                    continue
                if doc.get("kind") == "Deployment":
                    if name == "backend":
                        assert doc["spec"].get("strategy") == {"type": "Recreate"}, "Backend strategy not rendered"
                        actual_env = {e["name"]: e.get("value") for e in doc["spec"]["template"]["spec"]["containers"][0].get("env", [])}
                        assert actual_env["LABBIT_RUNTIME_ROLES"] == ("api,realtime,worker" if mode == "active" else "api,realtime")
                    # Budget explicit injector annotations; this is not a live
                    # admission webhook test or an istioctl injection render.
                    a = doc["spec"]["template"]["metadata"]["annotations"]
                    doc["spec"]["template"]["spec"]["containers"].append({"name": "istio-proxy-budget", "resources": {"requests": {"cpu": a["sidecar.istio.io/proxyCPU"], "memory": a["sidecar.istio.io/proxyMemory"]}, "limits": {"memory": a["sidecar.istio.io/proxyMemoryLimit"]}}})
                documents.append(doc)
    roles = {k: [] for k in ("platform", "gitops", "service")}
    surges = {k: [] for k in roles}
    hooks = []
    for doc in documents:
        assert doc.get("kind") != "PersistentVolumeClaim", "EBS disabled: PVC requires re-review"
        if doc.get("kind") not in ("Deployment", "DaemonSet", "StatefulSet", "Job"):
            continue
        spec = doc["spec"]["template"]["spec"]
        assert not any("persistentVolumeClaim" in v for v in (spec.get("volumes") or []))
        assert not spec.get("affinity", {}).get("podAntiAffinity", {}).get("requiredDuringSchedulingIgnoredDuringExecution"), doc["metadata"]["name"]
        budget = pod_budget(spec)
        if doc["kind"] == "Job":
            hooks.append(budget)
            continue
        targets = list(roles) if doc["kind"] == "DaemonSet" else [spec.get("nodeSelector", {}).get("labbit.io/node-role")]
        for role in targets:
            assert role in roles, (doc["metadata"]["name"], role)
            for _ in range(doc["spec"].get("replicas", 1)):
                roles[role].append({"name": doc["metadata"]["name"], "kind": doc["kind"], "budget": budget})
            if doc["kind"] == "Deployment" and doc["spec"].get("strategy", {}).get("type", "RollingUpdate") != "Recreate":
                surge = doc["spec"].get("strategy", {}).get("rollingUpdate", {}).get("maxSurge", "25%")
                count = math.ceil(doc["spec"].get("replicas", 1) * float(surge[:-1]) / 100) if isinstance(surge, str) and surge.endswith("%") else int(surge)
                surges[role].extend([budget] * count)
    report = {"status": "OFFLINE_REQUEST_BUDGET_PASS_RUNTIME_NOT_VERIFIED", "node_budget": {"pods": 17, "cpu_m": 1930, "memory_mi": 3200}, "roles": {}, "limitations": ["3200Mi conservative budget below Seoul observed 3293Mi allocatable, not an Osaka measurement", "No load/RSS/OOM/scheduling/node-join test", "Argo init container bounds are planning reserves, not enforced limits", "Managed addon budgets use versioned API schema/config rather than fetched rendered manifests", "Application values are an explicit Delivery capacity contract, not a change to external GitOps sentinel/replicas", "All rendered Deployment surges plus all chart hooks reserved concurrently; add-on manifest defaults and terminating-Pod overlap remain unverified", "Memory limits are caps, not observed usage; unknown init-container consumption and runtime OOM remain unverified", "Kyverno/monitoring/Tailscale/migration excluded; Worker co-located in Backend for active mode, no extra Pod; local Windows load evidence is separate from this budget. Actual injection, Linux quota/OOM and full node runtime unverified."]}
    report["runtime_mode"] = mode
    for role, pods in roles.items():
        sums = [sum(p["budget"][i] for p in pods) for i in range(3)]
        surge = [sum(b[i] for b in surges[role]) for i in range(3)]
        peak_requests = [sums[i] + surge[i] + sum(h[i] for h in hooks) for i in range(2)]
        assert len(pods) + len(surges[role]) + len(hooks) <= 17, (role, len(pods), len(hooks))
        assert peak_requests[0] <= 1930 and peak_requests[1] + 256 <= 3200, (role, peak_requests)
        assert sums[2] <= 3200, (role, "steady memory limit sum", sums[2])
        peak_limits = sums[2] + surge[2] + sum(h[2] for h in hooks)
        assert peak_limits <= 3200, (role, "peak memory limit budget", peak_limits)
        report["roles"][role] = {"steady_pods": len(pods), "peak_pods_all_surges_hooks": len(pods)+len(surges[role])+len(hooks), "cpu_request_m": sums[0], "memory_request_mi": sums[1], "steady_memory_limits_mi": sums[2], "peak_memory_limits_mi": peak_limits, "peak_cpu_request_m": peak_requests[0], "peak_memory_request_mi": peak_requests[1], "pods": pods}
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--plan", required=True)
    p.add_argument("--rendered", required=True)
    p.add_argument("--helm", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--negative-tests", action="store_true")
    p.add_argument("--mode", choices=("standby", "active"), default="standby")
    p.add_argument("--chart", help="Actual modified GitOps common-app chart; defaults to annotated local fixture")
    args = p.parse_args()
    events = [json.loads(line) for line in Path(args.plan).read_text(encoding="utf-8-sig").splitlines()]
    summary = next(e["test_summary"] for e in events if e["type"] == "test_summary")
    assert summary["failed"] == 0 and summary["errored"] == 0
    plan = next(e["test_plan"] for e in events if e["type"] == "test_plan" and e["@testrun"] == "full_module_composition")
    documents = json.loads(Path(args.rendered).read_text())
    result = analyze(copy.deepcopy(documents), plan, args.helm, args.mode, args.chart)
    if args.negative_tests:
        passed = []
        for case in ("missing_memory_request", "excess_replicas", "new_pvc", "missing_nodeadm_limit", "disabled_network_policy", "wrong_enforcing_mode"):
            bad_docs, bad_plan = copy.deepcopy(documents), copy.deepcopy(plan)
            if case in ("missing_memory_request", "excess_replicas"):
                target = next(d for d in bad_docs if d.get("kind") == "Deployment" and "argocd-repo-server" in d["metadata"]["name"])
                if case == "missing_memory_request":
                    target["spec"]["template"]["spec"]["containers"][0]["resources"] = {}
                else:
                    target["spec"]["replicas"] = 30
            elif case == "new_pvc":
                bad_docs.append({"kind": "PersistentVolumeClaim", "metadata": {"name": "unreviewed-storage"}})
            elif case == "missing_nodeadm_limit":
                target = next(c for c in bad_plan["resource_changes"] if c["type"] == "aws_launch_template")
                target["change"]["after"]["user_data"] = base64.b64encode(b"missing kubelet maxPods").decode()
            else:
                target = next(c for c in bad_plan["resource_changes"] if c["type"] == "aws_eks_addon" and c["change"]["after"]["addon_name"] == "vpc-cni")
                config = json.loads(target["change"]["after"]["configuration_values"])
                if case == "disabled_network_policy":
                    config["enableNetworkPolicy"] = "false"
                else:
                    config["env"]["NETWORK_POLICY_ENFORCING_MODE"] = "strict"
                target["change"]["after"]["configuration_values"] = json.dumps(config)
            try:
                analyze(bad_docs, bad_plan, args.helm, args.mode, args.chart)
            except AssertionError:
                passed.append(case)
            else:
                raise AssertionError(f"Regression accepted: {case}")
        result["negative_tests_passed"] = passed
    Path(args.output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({role: {k: v for k, v in item.items() if k != "pods"} for role, item in result["roles"].items()}, indent=2))


if __name__ == "__main__":
    main()
