# 01-network(VPC)의 상태(State) 데이터를 전역 S3에서 읽어옵니다.
data "terraform_remote_state" "network" {
  backend = "s3"
  config = {
    bucket = "labbit-tfstate-ktcloud4-sl"
    key    = "seoul/01-network/terraform.tfstate"
    region = "ap-northeast-2"
  }
}

# 2. 우리가 만든 커스텀 EKS 모듈을 호출합니다.
module "eks_cluster" {
  source = "../../../modules/eks"

  # 클러스터 기본 정보
  cluster_name = "labbit-seoul-cluster"
  # Next Seoul deployment recreates the cluster at 1.36 (not an in-place upgrade).
  cluster_version = "1.36"
  environment     = "seoul"

  # 01-network에서 뱉어낸(Outputs) VPC ID와 서브넷 ID를 동적으로 주입
  vpc_id     = data.terraform_remote_state.network.outputs.vpc_id
  subnet_ids = data.terraform_remote_state.network.outputs.private_subnets

  # 바깥에서 받은 var.whitelist_ips를 eks 모듈의 whitelist_ips로 넘겨줌                                                                                                                             
  whitelist_ips = var.whitelist_ips
}

# EKS 생성 이후 이 클러스터의 issuer를 Tailscale에 등록한다.
# Argo CD 또는 Kubernetes API의 Application CRD는 이 apply에 필요하지 않다.
module "tailscale_operator_identity" {
  source              = "../../../modules/tailscale-operator-gitops"
  eks_oidc_issuer_url = module.eks_cluster.cluster_oidc_issuer_url
}
