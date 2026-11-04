terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}
provider "aws" { region = "ap-northeast-2" }
module "cluster" {
  source          = "../../aws/terraform/modules/eks"
  cluster_name    = "fixture-existing-seoul"
  cluster_version = "1.36"
  vpc_id          = "vpc-11111111"
  subnet_ids      = ["subnet-11111111", "subnet-22222222"]
  whitelist_ips   = ["192.0.2.1/32"]
  environment     = "fixture"
  node_group_configs = {
    platform      = { min_size = 2, desired_size = 2, max_size = 3 }
    service       = { min_size = 1, desired_size = 1, max_size = 3 }
    gitops        = { min_size = 1, desired_size = 1, max_size = 2 }
    observability = { min_size = 1, desired_size = 1, max_size = 2 }
  }
}
