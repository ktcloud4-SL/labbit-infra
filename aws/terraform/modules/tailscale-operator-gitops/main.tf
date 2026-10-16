# AWS에는 장기 OAuth Secret을 만들지 않는다.
# 새 EKS issuer와 정확한 ServiceAccount만 신뢰하는 관계를 Terraform이 관리한다.
resource "tailscale_federated_identity" "operator" {
  description = "labbit-aws-operator"
  issuer      = var.eks_oidc_issuer_url
  subject     = "system:serviceaccount:tailscale:operator"
  scopes      = ["services", "devices:core", "auth_keys"]
  tags        = ["tag:labbit-aws-operator"]
}

# destroy 순서: 운영 화면 -> Operator -> 남은 AWS 기기 -> OIDC 신뢰 관계.
# 실행 중인 CI의 자격 증명만 환경변수로 상속하며 Terraform state에 저장하지 않는다.
resource "terraform_data" "tailnet_cleanup" {
  input = {
    tailnet_dns_suffix = var.tailnet_dns_suffix
  }
  provisioner "local-exec" {
    when    = destroy
    command = "python \"${path.module}/cleanup-tailnet.py\" --apply"
    environment = {
      TAILSCALE_CLEANUP_DNS_SUFFIX = self.input.tailnet_dns_suffix
    }
  }
  depends_on = [tailscale_federated_identity.operator]
}

# Terraform은 비밀값이 아닌 client ID와 audience를 Application에 전달한다.
# Operator의 Helm 자원과 Pod는 Argo CD가 배포하고 복구한다.
resource "kubernetes_manifest" "operator_application" {
  manifest = {
    apiVersion = "argoproj.io/v1alpha1"
    kind       = "Application"
    metadata = {
      name       = "tailscale-operator"
      namespace  = var.argocd_namespace
      finalizers = ["resources-finalizer.argocd.argoproj.io"]
    }
    spec = {
      project = "default"
      sources = [
        {
          repoURL        = "https://pkgs.tailscale.com/helmcharts"
          chart          = "tailscale-operator"
          targetRevision = "1.104.1"
          helm = {
            releaseName = "tailscale-operator"
            valueFiles  = ["$values/environments/aws-seoul/platform/tailscale-operator-values.yaml"]
            parameters = [
              { name = "oauth.clientId", value = tailscale_federated_identity.operator.id, forceString = true },
              { name = "oauth.audience", value = tailscale_federated_identity.operator.audience, forceString = true }
            ]
          }
        },
        {
          repoURL        = var.gitops_repository
          targetRevision = var.gitops_revision
          ref            = "values"
        }
      ]
      destination = {
        server    = "https://kubernetes.default.svc"
        namespace = "tailscale"
      }
      syncPolicy = {
        automated   = { prune = true, selfHeal = true }
        syncOptions = ["CreateNamespace=true", "ServerSideApply=true"]
      }
    }
  }
  # destroy 때에는 Operator 종료 후 남은 AWS 기기를 정리한다.
  depends_on = [terraform_data.tailnet_cleanup]
}

resource "kubernetes_manifest" "ops_ui_application" {
  count = var.enable_ops_ui ? 1 : 0
  manifest = {
    apiVersion = "argoproj.io/v1alpha1"
    kind       = "Application"
    metadata = {
      name       = "labbit-aws-ops-access"
      namespace  = var.argocd_namespace
      finalizers = ["resources-finalizer.argocd.argoproj.io"]
    }
    spec = {
      project = "default"
      source = {
        repoURL        = var.gitops_repository
        targetRevision = var.gitops_revision
        path           = "platform/04-ops-access/aws"
      }
      destination = {
        server    = "https://kubernetes.default.svc"
        namespace = var.argocd_namespace
      }
      syncPolicy = {
        automated = { prune = true, selfHeal = true }
      }
    }
  }
  # destroy 시에는 운영 화면과 프록시를 먼저 정리하고 Operator를 종료한다.
  depends_on = [kubernetes_manifest.operator_application]
}
