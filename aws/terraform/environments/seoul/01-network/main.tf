module "seoul_vpc" {
  
  source = "../../../modules/vpc"


  vpc_name   = "labbit-seoul-vpc"
  cidr_block = "10.0.0.0/16"
  
  azs              = ["ap-northeast-2a", "ap-northeast-2c"]
  public_subnets   = ["10.0.0.0/24", "10.0.1.0/24"]
  private_subnets  = ["10.0.16.0/20", "10.0.32.0/20"]
  database_subnets = ["10.0.200.0/24", "10.0.201.0/24"]
}