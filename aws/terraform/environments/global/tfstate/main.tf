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
  region = "ap-northeast-2"

  default_tags {
    tags = {
      Project     = "labbit"
      Environment = "global"
      ManagedBy   = "terraform"
    }
  }
}

# ① 테라폼 상태 파일(tfstate) 보관 전용 S3 버킷
module "tfstate_bucket" {
  source = "../../../modules/s3"

  bucket_name       = "labbit-tfstate-ktcloud4-sl"
  enable_versioning = true  # 상태 파일이 깨졌을 때 이전 버전으로 복구하기 위해 활성화
  force_destroy     = false # 실수로 삭제되지 않도록 보호
}