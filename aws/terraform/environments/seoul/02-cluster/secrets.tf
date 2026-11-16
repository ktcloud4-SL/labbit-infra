# aws/terraform/environments/seoul/02-cluster/secrets.tf

# ------------------------------------------------------------------
# 1. AWS Secrets Manager에서 민감 정보 조회
# ------------------------------------------------------------------
data "aws_secretsmanager_secret_version" "ghcr_token" {
  secret_id = "labbit/common/ghcr-token"
}

data "aws_secretsmanager_secret_version" "argocd_deploy_key" {
  secret_id = "labbit/common/argocd-deploy-key"
}

data "aws_secretsmanager_secret_version" "tailscale_oauth" {
  secret_id = "labbit/common/tailscale-oauth"
}

# ------------------------------------------------------------------
# 2. 필수 네임스페이스 선언
# ------------------------------------------------------------------
resource "kubernetes_namespace" "labbit" {
  metadata {
    name = "labbit"
    # Keep the namespace contract aligned with GitOps apps/aws-seoul/namespace.yaml.
    labels = {
      name              = "labbit"
      "istio-injection" = "enabled"
    }
  }

  lifecycle {
    # Argo CD owns its tracking value; do not hardcode it or ignore all metadata.
    ignore_changes = [metadata[0].annotations["argocd.argoproj.io/tracking-id"]]
  }
  depends_on = [module.eks_cluster]
}

resource "kubernetes_namespace" "argocd" {
  metadata {
    name = "argocd"
  }
  depends_on = [module.eks_cluster]
}

# ------------------------------------------------------------------
# 3. GHCR Image Pull Secret 생성 (labbit 네임스페이스)
# ------------------------------------------------------------------
resource "kubernetes_secret" "ghcr_secret" {
  metadata {
    name      = "ghcr-secret"
    namespace = kubernetes_namespace.labbit.metadata[0].name
  }

  type = "kubernetes.io/dockerconfigjson"

  data = {
    ".dockerconfigjson" = jsonencode({
      auths = {
        "ghcr.io" = {
          "username" = "jinwook2416"
          "password" = data.aws_secretsmanager_secret_version.ghcr_token.secret_string
          "auth"     = base64encode("jinwook2416:${data.aws_secretsmanager_secret_version.ghcr_token.secret_string}")
        }
      }
    })
  }

  depends_on = [module.eks_cluster]
}

# ------------------------------------------------------------------
# 4. ArgoCD GitOps Repo 연동 Secret 생성 (argocd 네임스페이스)
# ------------------------------------------------------------------
resource "kubernetes_secret" "argocd_repo_secret" {
  metadata {
    name      = "repo-labbit-gitops"
    namespace = kubernetes_namespace.argocd.metadata[0].name
    labels = {
      # ArgoCD가 자동으로 레포지토리 시크릿으로 인식하게 만드는 필수 라벨
      "argocd.argoproj.io/secret-type" = "repository"
    }
  }

  type = "Opaque"

  data = {
    type          = "git"
    url           = "git@github.com:ktcloud4-SL/labbit-gitops.git"
    sshPrivateKey = data.aws_secretsmanager_secret_version.argocd_deploy_key.secret_string
  }

  depends_on = [module.eks_cluster]
}

# ------------------------------------------------------------------
# 5. Backend 애플리케이션 및 마이그레이션 전용 ServiceAccount 생성
# ------------------------------------------------------------------
# AWS Secrets Manager Pod Identity Association(03-data)과 1:1 바인딩되는 사전 필수 SA
resource "kubernetes_service_account" "backend" {
  metadata {
    name      = "backend"
    namespace = kubernetes_namespace.labbit.metadata[0].name
    labels = {
      "app.kubernetes.io/name"      = "backend"
      "app.kubernetes.io/component" = "api"
    }
  }

  lifecycle {
    # Argo CD가 추적 어노테이션을 부여하더라도 Terraform diff가 발생하지 않도록 보호
    ignore_changes = [metadata[0].annotations["argocd.argoproj.io/tracking-id"]]
  }

  depends_on = [kubernetes_namespace.labbit]
}

# ------------------------------------------------------------------
# 6. Tailscale Operator 전용 네임스페이스 및 OAuth Secret
# ------------------------------------------------------------------
resource "kubernetes_namespace" "tailscale" {
  metadata {
    name = "tailscale"
  }
  depends_on = [module.eks_cluster]
}

resource "kubernetes_secret" "tailscale_operator_oauth" {
  metadata {
    name      = "operator-oauth"
    namespace = kubernetes_namespace.tailscale.metadata[0].name
  }
  type = "Opaque"

  data = {
    client_id     = jsondecode(data.aws_secretsmanager_secret_version.tailscale_oauth.secret_string)["client_id"]
    client_secret = jsondecode(data.aws_secretsmanager_secret_version.tailscale_oauth.secret_string)["client_secret"]
  }

  depends_on = [kubernetes_namespace.tailscale]
}