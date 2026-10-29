module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 20.0"

  cluster_name           = var.cluster_name
  cluster_version        = var.cluster_version
  kms_key_administrators = var.kms_key_administrators
  access_entries = { for arn in var.cluster_admin_role_arns : arn => {
    principal_arn = arn
    policy_associations = {
      bootstrap = {
        policy_arn   = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy"
        access_scope = { type = "cluster" }
      }
    }
  } }

  cluster_addons = merge({
    eks-pod-identity-agent = {}
    # NetworkPolicy enforcement is opt-in for the EKS VPC CNI. Configure it
    # before managed node groups so application Pods never start on an
    # unconfigured CNI in a freshly recreated cluster.
    vpc-cni = {
      before_compute              = true
      most_recent                 = true
      resolve_conflicts_on_create = "OVERWRITE"
      configuration_values = jsonencode({
        enableNetworkPolicy = "true"
      })
    }
    }, var.enable_ebs_csi ? {
    aws-ebs-csi-driver = { configuration_values = var.ebs_csi_controller_configuration_values }
    } : {}, { for name, addon in var.system_addon_overrides : name => merge(
      name == "vpc-cni" ? { before_compute = true, resolve_conflicts_on_create = "OVERWRITE" } : {}, addon
  ) })
  # 클러스터 API 서버 엔드포인트 접근 설정
  # 관리자 > api서버
  cluster_endpoint_public_access = true
  # 워커노드 > api서버
  cluster_endpoint_private_access = true

  # 클러스터 API 서버 접근 허용IP(화이트리스트)
  cluster_endpoint_public_access_cidrs = var.whitelist_ips

  vpc_id     = var.vpc_id
  subnet_ids = var.subnet_ids

  # 쿠버네티스 서비스 계정에 IAM권한을 주기 위한 설정
  enable_irsa = true

  # Bastion대신 ssm사용. 모든 노드 그룹에 SSM 접근을 위한 IAM 정책 추가
  eks_managed_node_group_defaults = merge({
    iam_role_additional_policies = {
      AmazonSSMManagedInstanceCore = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
    }
    }, jsondecode(var.node_max_pods == null ? "{}" : jsonencode({
      ami_type = "AL2023_x86_64_STANDARD"
      cloudinit_pre_nodeadm = [{
        content_type = "application/node.eks.aws"
        content = yamlencode({
          apiVersion = "node.eks.aws/v1alpha1"
          kind       = "NodeConfig"
          spec       = { kubelet = { config = { maxPods = var.node_max_pods } } }
        })
      }]
  })), var.compute_subnet_ids == null ? {} : { subnet_ids = var.compute_subnet_ids })
  eks_managed_node_groups = {
    platform = {
      min_size       = var.node_group_configs["platform"].min_size
      max_size       = var.node_group_configs["platform"].max_size
      desired_size   = var.node_group_configs["platform"].desired_size
      instance_types = var.node_instance_types.platform
      capacity_type  = "ON_DEMAND"
      labels = {
        "labbit.io/node-role"   = "platform"
        "labbit.io/environment" = "prod"
      }
    }

    service = {
      min_size       = var.node_group_configs["service"].min_size
      max_size       = var.node_group_configs["service"].max_size
      desired_size   = var.node_group_configs["service"].desired_size
      instance_types = var.node_instance_types.service
      capacity_type  = var.service_capacity_type
      labels = {
        "labbit.io/node-role"   = "service"
        "labbit.io/environment" = "prod"
      }
    }

    observability = {
      min_size       = var.node_group_configs["observability"].min_size
      max_size       = var.node_group_configs["observability"].max_size
      desired_size   = var.node_group_configs["observability"].desired_size
      instance_types = var.node_instance_types.observability
      capacity_type  = "ON_DEMAND"
      labels = {
        "labbit.io/node-role"   = "observability"
        "labbit.io/environment" = "prod"
      }
    }
    gitops = {
      min_size       = var.node_group_configs["gitops"].min_size
      max_size       = var.node_group_configs["gitops"].max_size
      desired_size   = var.node_group_configs["gitops"].desired_size
      instance_types = var.node_instance_types.gitops
      capacity_type  = "ON_DEMAND"

      labels = {
        "labbit.io/node-role"   = "gitops"
        "labbit.io/environment" = "prod"
      }
    }
  }

  tags = {
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}

resource "aws_iam_role" "ebs_csi_role" {
  count = var.enable_ebs_csi ? 1 : 0
  name  = "${var.cluster_name}-ebs-csi-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "pods.eks.amazonaws.com" }
        Action    = ["sts:AssumeRole", "sts:TagSession"]
        Condition = { StringEquals = {
          "aws:RequestTag/eks-cluster-arn"            = module.eks.cluster_arn
          "aws:RequestTag/kubernetes-namespace"       = "kube-system"
          "aws:RequestTag/kubernetes-service-account" = "ebs-csi-controller-sa"
        } }
      }
    ]
  })
}
# AWS 공식 EBS CSI 드라이버 권한 연결
resource "aws_iam_role_policy_attachment" "ebs_csi_attach" {
  count      = var.enable_ebs_csi ? 1 : 0
  role       = aws_iam_role.ebs_csi_role[0].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"
}
# kube-system 네임스페이스의 ebs-csi-controller-sa 와 바인딩
resource "aws_eks_pod_identity_association" "ebs_csi" {
  count           = var.enable_ebs_csi ? 1 : 0
  cluster_name    = module.eks.cluster_name
  namespace       = "kube-system"
  service_account = "ebs-csi-controller-sa"
  role_arn        = aws_iam_role.ebs_csi_role[0].arn
}



# Istiod 사이드카 인젝션 웹훅(15017) 허용 규칙 (Cluster Control Plane -> Worker Nodes)
resource "aws_security_group_rule" "node_istiod_webhook" {
  description              = "Cluster API to Istiod webhook"
  type                     = "ingress"
  from_port                = 15017
  to_port                  = 15017
  protocol                 = "tcp"
  security_group_id        = module.eks.node_security_group_id
  source_security_group_id = module.eks.cluster_security_group_id
}

resource "aws_security_group_rule" "node_istiod_webhook_primary" {
  description              = "Cluster Primary API to Istiod webhook"
  type                     = "ingress"
  from_port                = 15017
  to_port                  = 15017
  protocol                 = "tcp"
  security_group_id        = module.eks.node_security_group_id
  source_security_group_id = module.eks.cluster_primary_security_group_id
}

moved {
  from = aws_iam_role.ebs_csi_role
  to   = aws_iam_role.ebs_csi_role[0]
}

moved {
  from = aws_iam_role_policy_attachment.ebs_csi_attach
  to   = aws_iam_role_policy_attachment.ebs_csi_attach[0]
}

moved {
  from = aws_eks_pod_identity_association.ebs_csi
  to   = aws_eks_pod_identity_association.ebs_csi[0]
}
