# 1. 01-network(VPC)의 상태(State) 데이터를 읽어옵니다.
data "terraform_remote_state" "network" {
  backend = "local"
  config = {
    # 01-network 폴더에 있는 tfstate 파일 경로
    path = "../01-network/terraform.tfstate"
  }
}

# 2. 우리가 만든 커스텀 EKS 모듈을 호출합니다.
module "eks_cluster" {
  source = "../../../modules/eks"

  # 클러스터 기본 정보
  cluster_name    = "labbit-seoul-cluster"
  cluster_version = "1.34"
  environment     = "seoul"

  # 01-network에서 뱉어낸(Outputs) VPC ID와 서브넷 ID를 동적으로 주입
  vpc_id     = data.terraform_remote_state.network.outputs.vpc_id
  subnet_ids = data.terraform_remote_state.network.outputs.private_subnets

  # 바깥에서 받은 var.whitelist_ips를 eks 모듈의 whitelist_ips로 넘겨줌                                                                                                                             
  whitelist_ips = var.whitelist_ips        
} 
 
 
 