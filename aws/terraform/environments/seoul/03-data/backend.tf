terraform {
  backend "s3" {
    bucket       = "labbit-tfstate-ktcloud4-sl"
    key          = "seoul/03-data/terraform.tfstate"
    region       = "ap-northeast-2"
    encrypt      = true
    use_lockfile = true
  }
}