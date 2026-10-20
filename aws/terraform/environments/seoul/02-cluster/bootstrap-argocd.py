#!/usr/bin/env python3
"""Install the Tailscale Argo CD Application after Terraform and Argo CD setup."""

import argparse
import json
import subprocess
import sys


GITOPS_REPOSITORY = "https://github.com/ktcloud4-SL/labbit-gitops.git"
CHART_REPOSITORY = "https://pkgs.tailscale.com/helmcharts"
CHART_VERSION = "1.104.1"


def command(*args, input_text=None):
    result = subprocess.run(
        args, input=input_text, text=True, capture_output=True, check=False
    )
    if result.returncode:
        raise RuntimeError(f"명령 실패: {' '.join(args)} (exit {result.returncode})")
    return result.stdout


def terraform_values():
    raw = json.loads(command("terraform", "output", "-json"))
    keys = (
        "cluster_name",
        "cluster_endpoint",
        "cluster_oidc_issuer_url",
        "tailscale_operator_client_id",
        "tailscale_operator_audience",
    )
    values = {}
    for key in keys:
        value = raw.get(key, {}).get("value")
        if not isinstance(value, str) or not value:
            raise RuntimeError(f"Terraform output {key} 값이 없다. 02-cluster apply를 확인하세요.")
        values[key] = value
    if values["cluster_name"] != "labbit-seoul-cluster":
        raise RuntimeError("예상한 Seoul EKS 클러스터가 아니다.")
    if not values["cluster_oidc_issuer_url"].startswith("https://oidc.eks.ap-northeast-2.amazonaws.com/id/"):
        raise RuntimeError("EKS OIDC issuer가 Seoul 클러스터 형식과 다르다.")
    return values


def check_cluster(values, with_ops_ui):
    config = json.loads(command("kubectl", "config", "view", "--minify", "-o", "json"))
    clusters = config.get("clusters", [])
    if len(clusters) != 1 or clusters[0].get("cluster", {}).get("server") != values["cluster_endpoint"]:
        raise RuntimeError("kubectl의 현재 클러스터가 Terraform EKS endpoint와 다르다.")
    command("kubectl", "get", "crd", "applications.argoproj.io", "-o", "name")
    command("kubectl", "get", "namespace", "argocd", "-o", "name")
    if with_ops_ui:
        command("kubectl", "-n", "argocd", "get", "service", "argocd-server", "-o", "name")
        command("kubectl", "-n", "observability", "get", "service", "kube-prometheus-stack-grafana", "-o", "name")


def applications(values, with_ops_ui):
    operator = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Application",
        "metadata": {
            "name": "tailscale-operator",
            "namespace": "argocd",
            "finalizers": ["resources-finalizer.argocd.argoproj.io"],
        },
        "spec": {
            "project": "default",
            "sources": [
                {
                    "repoURL": CHART_REPOSITORY,
                    "chart": "tailscale-operator",
                    "targetRevision": CHART_VERSION,
                    "helm": {
                        "releaseName": "tailscale-operator",
                        "valueFiles": ["$values/environments/aws-seoul/platform/tailscale-operator-values.yaml"],
                        "parameters": [
                            {"name": "oauth.clientId", "value": values["tailscale_operator_client_id"], "forceString": True},
                            {"name": "oauth.audience", "value": values["tailscale_operator_audience"], "forceString": True},
                        ],
                    },
                },
                {"repoURL": GITOPS_REPOSITORY, "targetRevision": "main", "ref": "values"},
            ],
            "destination": {"server": "https://kubernetes.default.svc", "namespace": "tailscale"},
            "syncPolicy": {
                "automated": {"prune": True, "selfHeal": True},
                "syncOptions": ["CreateNamespace=true", "ServerSideApply=true"],
            },
        },
    }
    result = [operator]
    if with_ops_ui:
        result.append({
            "apiVersion": "argoproj.io/v1alpha1",
            "kind": "Application",
            "metadata": {
                "name": "labbit-aws-ops-access",
                "namespace": "argocd",
                "finalizers": ["resources-finalizer.argocd.argoproj.io"],
            },
            "spec": {
                "project": "default",
                "source": {
                    "repoURL": GITOPS_REPOSITORY,
                    "targetRevision": "main",
                    "path": "platform/04-ops-access/aws",
                },
                "destination": {"server": "https://kubernetes.default.svc", "namespace": "argocd"},
                "syncPolicy": {"automated": {"prune": True, "selfHeal": True}},
            },
        })
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="확인한 EKS에 Argo CD Application을 적용한다.")
    parser.add_argument("--with-ops-ui", action="store_true", help="Argo CD와 Grafana Service 확인 후 Tailnet Ingress도 생성한다.")
    args = parser.parse_args()
    try:
        values = terraform_values()
        check_cluster(values, args.with_ops_ui)
        manifests = applications(values, args.with_ops_ui)
        payload = "\n---\n".join(json.dumps(manifest, ensure_ascii=False) for manifest in manifests) + "\n"
        if args.apply:
            command("kubectl", "apply", "-f", "-", input_text=payload)
            print(f"Argo CD Application {len(manifests)}개 적용 완료")
        else:
            print(payload, end="")
            print("조회만 완료했다. 적용하려면 --apply를 지정하세요.", file=sys.stderr)
        return 0
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print(f"Argo CD bootstrap 중단: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
