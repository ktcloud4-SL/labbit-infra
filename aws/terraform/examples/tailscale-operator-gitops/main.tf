# 실행 예시이며 기존 Seoul Terraform 스택에서 자동 호출되지 않는다.
# EKS와 Argo CD(Application CRD)를 먼저 준비한 CI 실행 단계에서 사용한다.
terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = "~> 0.29.2"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.38"
    }
  }
}

variable "cluster_name" {
  description = "재생성한 Seoul EKS 클러스터 이름."
  type        = string
  default     = "labbit-seoul-cluster"
}

variable "enable_ops_ui" {
  description = "AWS 운영 화면 Service가 설치된 뒤에만 true로 전환한다."
  type        = bool
  default     = false
}

variable "tailnet_dns_suffix" {
  description = "CI의 TF_VAR_tailnet_dns_suffix에 최초 한 번 등록한 Tailnet DNS 도메인."
  type        = string
}

provider "aws" {
  region = "ap-northeast-2"
}

# CI에 미리 연결한 Tailscale 신뢰 자격 증명을 환경변수로 사용한다.
# Local Operator의 OAuth Secret은 사용하지 않는다.
provider "tailscale" {}

data "aws_eks_cluster" "this" {
  name = var.cluster_name
}

provider "kubernetes" {
  host                   = data.aws_eks_cluster.this.endpoint
  cluster_ca_certificate = base64decode(data.aws_eks_cluster.this.certificate_authority[0].data)
  exec {
    api_version = "client.authentication.k8s.io/v1beta1"
    command     = "aws"
    args        = ["eks", "get-token", "--region", "ap-northeast-2", "--cluster-name", var.cluster_name]
  }
}

module "tailscale_gitops" {
  source              = "../../modules/tailscale-operator-gitops"
  eks_oidc_issuer_url = data.aws_eks_cluster.this.identity[0].oidc[0].issuer
  enable_ops_ui       = var.enable_ops_ui
  tailnet_dns_suffix  = var.tailnet_dns_suffix
}
