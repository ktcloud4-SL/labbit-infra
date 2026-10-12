terraform {
  backend "s3" {
    bucket       = "labbit-tfstate-ktcloud4-sl"
    key          = "seoul/02-cluster/terraform.tfstate"
    region       = "ap-northeast-2"
    encrypt      = true
    use_lockfile = true
  }
}