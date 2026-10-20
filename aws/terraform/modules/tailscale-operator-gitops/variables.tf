variable "eks_oidc_issuer_url" {
  description = "이번에 생성한 EKS의 identity.oidc.issuer 값. 고정 문자열이나 이전 클러스터 값을 재사용하지 않는다."
  type        = string
  validation {
    condition     = startswith(var.eks_oidc_issuer_url, "https://") && !strcontains(var.eks_oidc_issuer_url, "*")
    error_message = "EKS가 반환한 정확한 HTTPS OIDC issuer URL을 전달해야 한다."
  }
}
