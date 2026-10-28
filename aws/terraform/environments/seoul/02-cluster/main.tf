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
  cluster_name    = "labbit-seoul-cluster"
  # Next Seoul deployment recreates the cluster at 1.36 (not an in-place upgrade).
  cluster_version = "1.36"
  environment     = "seoul"

  # A stable team role, not the identity running Terraform today.
  kms_key_administrators = [aws_iam_role.eks_kms_admin.arn]

  # Seoul-only shared storage controller placement; per-node CSI stays on every node.
  ebs_csi_controller_configuration_values = trimspace(file("${path.module}/addon-values/ebs-csi-controller.json"))

  # 서울 환경: G4 Multi-AZ 및 관측성 활성화 (서비스 RollingUpdate 여유 포함)
  node_group_configs = {
    platform      = { min_size = 2, max_size = 4, desired_size = 2 }
    service       = { min_size = 2, max_size = 4, desired_size = 3 }
    observability = { min_size = 1, max_size = 2, desired_size = 1 }
    gitops        = { min_size = 1, max_size = 2, desired_size = 1 }
  }

  # 01-network에서 뱉어낸(Outputs) VPC ID와 서브넷 ID를 동적으로 주입
  vpc_id     = data.terraform_remote_state.network.outputs.vpc_id
  subnet_ids = data.terraform_remote_state.network.outputs.private_subnets

  # 바깥에서 받은 var.whitelist_ips를 eks 모듈의 whitelist_ips로 넘겨줌                                                                                                                             
  whitelist_ips = var.whitelist_ips
}
