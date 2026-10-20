terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.13"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = "~> 0.29.2"
    }
  }
}

# 팀이 최초 한 번 설정한 Tailscale CI 신뢰 자격 증명을 환경변수로 사용한다.
provider "tailscale" {}

provider "aws" {
  region = "ap-northeast-2"
  default_tags {
    tags = {
      Project     = "labbit"
      Environment = "seoul"
    }
  }
}
