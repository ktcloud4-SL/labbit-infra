module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 5.0" # 공식 VPC 모듈의 버전

  name = var.vpc_name
  cidr = var.cidr_block
  azs  = var.azs

  public_subnets   = var.public_subnets
  private_subnets  = var.private_subnets
  database_subnets = var.database_subnets

  # Private Subnet에 있는 EKS Pod들이 외부 인터넷(예: 도커 이미지 다운로드)과 통신하기 위해 필수입니다.
  enable_nat_gateway = true

  # 실무(Production)에서는 고가용성을 위해 false로 두어 AZ마다 NAT를 만들지만, 
  # 사전 검증 환경에서는 비용 절감을 위해 1개만(single) 만듭니다.
  single_nat_gateway = var.single_nat_gateway

  # DNS 설정 (EKS와 RDS 통신에 주로 필요함)
  enable_dns_hostnames = true
  enable_dns_support   = true

  # EKS가 Load Balancer를 어느 서브넷에 만들지 자동으로 찾게 해주는 태그
  public_subnet_tags = {
    "kubernetes.io/role/elb" = 1
  }
  private_subnet_tags = {
    "kubernetes.io/role/internal-elb" = 1
  }
}
