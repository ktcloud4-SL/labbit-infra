variable "eks_oidc_issuer_url" {
  description = "이번에 생성한 EKS의 identity.oidc.issuer 값. 고정 문자열이나 이전 클러스터 값을 재사용하지 않는다."
  type        = string
  validation {
    condition     = startswith(var.eks_oidc_issuer_url, "https://") && !strcontains(var.eks_oidc_issuer_url, "*")
    error_message = "EKS가 반환한 정확한 HTTPS OIDC issuer URL을 전달해야 한다."
  }
}

variable "gitops_repository" {
  description = "환경별 Operator values와 운영 화면 Manifest가 있는 GitOps 저장소."
  type        = string
  default     = "https://github.com/ktcloud4-SL/labbit-gitops.git"
}

variable "gitops_revision" {
  description = "검토 후 병합된 GitOps 리비전."
  type        = string
  default     = "main"
}

variable "argocd_namespace" {
  description = "먼저 설치된 Argo CD의 Namespace. Application CRD가 존재해야 한다."
  type        = string
  default     = "argocd"
}

variable "enable_ops_ui" {
  description = "AWS용 Argo CD와 Grafana Service를 먼저 준비한 후 두 운영 화면의 Tailnet 경로도 자동 배포한다."
  type        = bool
  default     = false
}

variable "tailnet_dns_suffix" {
  description = "초기 CI 설정에 저장한 Tailnet DNS 도메인. 삭제 대상을 이 Tailnet으로 한정한다."
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9-]+\\.ts\\.net$", var.tailnet_dns_suffix))
    error_message = "Tailnet DNS 도메인을 정확히 입력해야 한다."
  }
}
