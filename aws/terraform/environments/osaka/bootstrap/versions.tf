terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws  = { source = "hashicorp/aws", version = "~> 5.0" }
    helm = { source = "hashicorp/helm", version = "~> 2.17.0" }
  }
  backend "s3" {
    key = "osaka/bootstrap/terraform.tfstate"
  }
}
provider "aws" {
  region              = "ap-northeast-3"
  allowed_account_ids = [var.account_id]
}
provider "helm" {
  kubernetes {
    host                   = var.cluster_endpoint
    cluster_ca_certificate = base64decode(var.cluster_ca_data)
    exec {
      api_version = "client.authentication.k8s.io/v1beta1"
      command     = "aws"
      args        = ["eks", "get-token", "--region", "ap-northeast-3", "--cluster-name", var.cluster_name, "--role-arn", var.bootstrap_role_arn]
    }
  }
}
