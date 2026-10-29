terraform {
  backend "s3" {
    bucket       = "labbit-tfstate-ktcloud4-sl"
    key          = "global/budgets/terraform.tfstate"
    region       = "ap-northeast-2"
    use_lockfile = true
  }
}