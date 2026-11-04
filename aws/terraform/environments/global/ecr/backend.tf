terraform {
    backend "s3" {
        bucket  = "labbit-tfstate-ktcloud4-sl"
        key     = "global/ecr/terraform.tfstate"
        region  = "ap-northeast-2"
        encrypt = true
        use_lockfile = true
    }
}