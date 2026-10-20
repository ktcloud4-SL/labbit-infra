# Terraform 생성 단계에서 EKS ServiceAccount와 Tailscale 사이의 신뢰만 만든다.
# Argo CD Application은 설치 이후 별도 bootstrap 단계에서 생성한다.
resource "tailscale_federated_identity" "operator" {
  description = "labbit-aws-operator"
  issuer      = var.eks_oidc_issuer_url
  subject     = "system:serviceaccount:tailscale:operator"
  scopes      = ["services", "devices:core", "auth_keys"]
  tags        = ["tag:labbit-aws-operator"]
}
