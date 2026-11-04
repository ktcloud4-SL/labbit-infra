terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
  # Supply approved bucket/region/locking settings at init; never reuse Seoul's key.
  backend "s3" { key = "osaka/warm-standby/terraform.tfstate" }
}
provider "aws" {
  region              = "ap-northeast-3"
  allowed_account_ids = [var.account_id]
  default_tags { tags = { Environment = "osaka", ManagedBy = "Terraform", Jira = "LBT-57" } }
}
provider "aws" {
  alias               = "seoul"
  region              = "ap-northeast-2"
  allowed_account_ids = [var.account_id]
}
