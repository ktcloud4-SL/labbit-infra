"""Offline-to-cluster check: Mock Terraform plans -> actual pinned Helm charts -> YAML assertions.

Requires Terraform 1.15, Helm 3, Python 3 and PyYAML. Downloads charts over HTTPS;
never executes aws/kubectl, real Terraform plan/apply or helm install/upgrade.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import yaml


def run(*args):
    result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"Command failed: {args}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--helm", default="helm")
    parser.add_argument("--terraform", default="terraform")
    parser.add_argument("--record-lock", action="store_true", help="Record reviewed first-download chart hashes")
    parser.add_argument("--output-json", help="Save fixture-only rendered objects for offline capacity analysis")
    parser.add_argument("--gitops-root", help="Read-only pinned GitOps PR89 snapshot for candidate namespace/SA/CSI contract checks; never activates it")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    events = [json.loads(line) for line in run(args.terraform, f"-chdir={root}", "test", "-json", "-verbose").splitlines()]
    summary = next(e for e in events if e["type"] == "test_summary")
    assert summary["test_summary"]["failed"] == 0, summary
    print(summary["@message"])
    dependency_plan = next(e["test_plan"] for e in events if e["type"] == "test_plan" and e["@testrun"] == "namespace_precedes_backend_contract")
    dependency_resources = {c["address"] for c in dependency_plan["resource_changes"]}
    assert {"helm_release.backend_contract", "helm_release.app_namespace"} <= dependency_resources, "Backend target must pull the app Namespace into its dependency closure"
    lock_path = root / "charts.lock.json"
    expected = json.loads(lock_path.read_text()) if lock_path.exists() else {}
    observed = {}
    resources = {}
    for event in events:
        if event["type"] == "test_plan" and event["@testrun"] in ("bootstrap_contract", "optional_alb_entry"):
            for change in event["test_plan"]["resource_changes"]:
                if change["type"] == "helm_release":
                    resources[change["address"]] = change["change"]["after"]
    documents = []
    with tempfile.TemporaryDirectory(prefix="osaka-render-") as tmp:
        cache = Path(tmp)
        for address, resource in resources.items():
            values = cache / "values.yaml"
            values.write_text(resource["values"][0] if resource.get("values") else "{}", encoding="utf-8")
            if resource.get("repository"):
                chart_id = f'{resource["repository"]}/{resource["chart"]}@{resource["version"]}'
                run(args.helm, "pull", resource["chart"], "--repo", resource["repository"], "--version", resource["version"], "--destination", str(cache))
                chart = cache / f'{resource["chart"]}-{resource["version"]}.tgz'
                digest = hashlib.sha256(chart.read_bytes()).hexdigest()
                observed[chart_id] = digest
                if not args.record_lock:
                    assert expected.get(chart_id) == digest, f"Chart checksum changed/unlocked: {chart_id}"
            else:
                chart = Path(resource["chart"])
                if not chart.is_absolute():
                    chart = root / chart
            run(args.helm, "lint", str(chart), "--strict", "--values", str(values))
            rendered = run(args.helm, "template", resource["name"], str(chart), "--namespace", resource["namespace"], "--kube-version", "1.36.0", "--include-crds", "--values", str(values))
            docs = [d for d in yaml.safe_load_all(rendered) if d]
            documents.extend(docs)
            print(f"PASS lint/render {address}: {len(docs)} objects")
    assert len(resources) == 11, f"Missing planned releases: {resources.keys()}"
    namespace = resources["helm_release.backend_contract"]["namespace"]
    app_ns = [d for d in documents if d.get("kind") == "Namespace" and d["metadata"]["name"] == namespace]
    assert len(app_ns) == 1, "App Namespace must have a single Infra owner"
    validate_app_namespace(app_ns[0], namespace)
    for key, value in (("pod-security.kubernetes.io/enforce", "privileged"), ("pod-security.kubernetes.io/enforce-version", "latest"), ("pod-security.kubernetes.io/audit", "baseline"), ("istio-injection", "disabled")):
        bad = copy.deepcopy(app_ns[0])
        bad["metadata"]["labels"][key] = value
        try:
            validate_app_namespace(bad, namespace)
        except AssertionError:
            pass
        else:
            raise AssertionError(f"Accepted Namespace security downgrade: {key}")
    csi = [d for d in documents if d.get("kind") == "CSIDriver" and d["metadata"]["name"] == "secrets-store.csi.k8s.io"]
    assert len(csi) == 1, "ASCP installed a duplicate CSI driver"
    assert "pods.eks.amazonaws.com" in [x["audience"] for x in csi[0]["spec"]["tokenRequests"]]
    contract = next(d for d in documents if d.get("kind") == "SecretProviderClass")
    assert contract["spec"]["parameters"]["usePodIdentity"] == "true"
    assert "secretObjects" not in contract["spec"], "Backend must consume file; no DSN copy into K8s Secret"
    secret_objects = yaml.safe_load(contract["spec"]["parameters"]["objects"])
    assert len(secret_objects) == 1 and secret_objects[0]["objectAlias"] == "db-dsn" and secret_objects[0]["objectVersionLabel"] == "AWSCURRENT" and "objectVersion" not in secret_objects[0]
    assert contract["metadata"]["namespace"] == namespace
    if args.gitops_root:
        proposal = Path(args.gitops_root) / "environments/aws-osaka/proposals/LBT-59-osaka-delivery"
        ns_candidate = yaml.safe_load((proposal / "networking/namespace-osaka-proposal.yaml").read_text(encoding="utf-8"))
        candidate = yaml.safe_load((proposal / "handoff-candidates/backend-handoff-values.yaml").read_text(encoding="utf-8"))
        service_account = next(d for d in documents if d.get("kind") == "ServiceAccount" and d["metadata"].get("namespace") == namespace)
        validate_delivery_candidate(app_ns[0], ns_candidate, service_account, contract, candidate)
        for case in ("sa", "file", "writable", "replicas"):
            bad = copy.deepcopy(candidate)
            if case == "sa":
                bad["serviceAccount"]["name"] = "wrong-owner"
            elif case == "file":
                next(e for e in bad["env"] if e["name"] == "LABBIT_DATABASE_DSN_FILE")["value"] = "/wrong/db-dsn"
            elif case == "writable":
                bad["secretFileMounts"][0]["csi"]["readOnly"] = False
            else:
                bad["replicaCount"] = 1
            try:
                validate_delivery_candidate(app_ns[0], ns_candidate, service_account, contract, bad)
            except AssertionError:
                pass
            else:
                raise AssertionError(f"Accepted invalid Delivery candidate: {case}")
        print("PASS pinned GitOps Namespace/SA/file-only CSI candidate parity (4 negatives); not actual Argo wiring or Secret read")
    driver_roles = [d for d in documents if d.get("kind") == "ClusterRole" and "secrets-store" in d["metadata"]["name"]]
    assert driver_roles, "Missing CSI RBAC to inspect"
    assert not any(set(rule.get("resources", [])) & {"secrets", "*"} and set(rule.get("verbs", [])) & {"create", "update", "patch", "delete", "deletecollection", "*"} for role in driver_roles for rule in role.get("rules", [])), "File-only CSI must not obtain Kubernetes Secret write privileges"
    assert not any(d.get("kind") in ("Application", "ApplicationSet") for d in documents), "No application auto-sync in bootstrap"
    assert not any(d.get("kind") == "Service" and d["spec"].get("type") in ("LoadBalancer", "NodePort") for d in documents), "Public service bypasses ALB ownership"
    ingress = next(d for d in documents if d.get("kind") == "Ingress")
    assert ingress["spec"]["ingressClassName"] == "alb"
    assert ingress["metadata"]["annotations"]["alb.ingress.kubernetes.io/healthcheck-port"] == "15021"
    assert ingress["spec"]["rules"][0]["http"]["paths"][0]["backend"]["service"]["name"] == "istio-ingressgateway"
    assert not any("external-dns" in k for k in ingress["metadata"]["annotations"])
    assert all("sshPrivateKey" not in str(d) and "dockerconfigjson" not in str(d) for d in documents)
    for name in ("csi-secrets-store-secrets-store-csi-driver", "secrets-provider-aws-secrets-store-csi-driver-provider-aws"):
        # DaemonSets must not be limited to platform; backend may run on service nodes.
        matching = [d for d in documents if d.get("kind") == "DaemonSet" and d["metadata"]["name"] == name]
        assert matching, f"Missing node-wide driver/provider {name}"
        assert "labbit.io/node-role" not in matching[0]["spec"]["template"]["spec"].get("nodeSelector", {})
    if args.record_lock:
        lock_path.write_text(json.dumps(observed, indent=2) + "\n", encoding="utf-8")
    else:
        assert expected == observed, "Unexpected/missing chart dependency"
    print("PASS rendered contracts: Restricted1.36 Namespace (4 downgrade negatives), AWSCURRENT file-only CSI, Pod Identity, no app sync/DNS/credential material/public Service; 8 upstream checksums")
    if args.output_json:
        Path(args.output_json).write_text(json.dumps(documents, indent=2) + "\n", encoding="utf-8")


def validate_app_namespace(document, namespace):
    assert document["kind"] == "Namespace" and document["metadata"]["name"] == namespace
    labels = document["metadata"]["labels"]
    for mode in ("enforce", "warn", "audit"):
        assert labels[f"pod-security.kubernetes.io/{mode}"] == "restricted"
        assert labels[f"pod-security.kubernetes.io/{mode}-version"] == "v1.36"
    assert labels["istio-injection"] == "enabled"
    assert document["metadata"]["annotations"]["helm.sh/resource-policy"] == "keep"


def validate_delivery_candidate(infra_namespace, proposal_namespace, service_account, spc, values):
    assert infra_namespace["metadata"]["name"] == proposal_namespace["metadata"]["name"] == service_account["metadata"]["namespace"] == spc["metadata"]["namespace"]
    for key, value in proposal_namespace["metadata"]["labels"].items():
        assert infra_namespace["metadata"]["labels"].get(key) == value
    assert values["replicaCount"] == 0 and values["serviceAccount"]["create"] is False
    assert values["serviceAccount"]["name"] == service_account["metadata"]["name"]
    assert len(values["secretFileMounts"]) == 1
    mount = values["secretFileMounts"][0]
    assert mount["readOnly"] is True and mount["csi"]["readOnly"] is True
    assert mount["csi"]["driver"] == "secrets-store.csi.k8s.io"
    assert mount["csi"]["volumeAttributes"]["secretProviderClass"] == spc["metadata"]["name"]
    obj = yaml.safe_load(spc["spec"]["parameters"]["objects"])[0]
    env = {e["name"]: e.get("value") for e in values["env"]}
    assert env["LABBIT_DATABASE_DSN_FILE"] == mount["mountPath"].rstrip("/") + "/" + obj["objectAlias"]


if __name__ == "__main__":
    main()
