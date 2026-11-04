terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region              = "ap-northeast-2"
  allowed_account_ids = ["299311846289"]
  default_tags {
    tags = {
      Project     = "labbit"
      Environment = "seoul"
    }
  }
}
