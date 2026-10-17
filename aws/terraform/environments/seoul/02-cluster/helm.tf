# aws/terraform/environments/seoul/02-cluster/helm.tf

# 1. Helm Provider 설정 (EKS 클러스터 API와 통신)
provider "helm" {
  kubernetes {
    host                   = module.eks_cluster.cluster_endpoint
    cluster_ca_certificate = base64decode(module.eks_cluster.cluster_certificate_authority_data)

    exec {
      api_version = "client.authentication.k8s.io/v1beta1"
      args        = ["eks", "get-token", "--cluster-name", module.eks_cluster.cluster_name]
      command     = "aws"
    }
  }
}

# 2. AWS Load Balancer Controller Helm 릴리즈 배포
resource "helm_release" "aws_load_balancer_controller" {
  name       = "aws-load-balancer-controller"
  repository = "https://aws.github.io/eks-charts"
  chart      = "aws-load-balancer-controller"
  namespace  = "kube-system"
  version    = "1.8.1"

  # EKS 클러스터 이름 전달
  set {
    name  = "clusterName" 
    value = module.eks_cluster.cluster_name
  }

  # alb.tf에 이미 선언된 Pod Identity ServiceAccount 매핑
  set {
    name  = "serviceAccount.create"
    value = "false"
  }

  set {
    name  = "serviceAccount.name"
    value = "aws-load-balancer-controller"
  }

  # EKS 클러스터와 IAM 권한이 완전히 준비된 후 배포되도록 명시적 의존성 지정
  depends_on = [
    module.eks_cluster,
    aws_eks_pod_identity_association.alb_controller
  ]
}