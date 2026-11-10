# aws/terraform/environments/osaka/warm-standby/access_entries.tf

locals {
  # 클러스터 최고 관리자 권한을 부여할 IAM 사용자 목록 (root 및 admin1 ~ admin8)
  cluster_admins = concat(
    ["root"],
    [for i in range(1, 9) : "admin${i}"]
  )
}

# 1. EKS Access Entry 등록 (root 및 admin1~admin8)
resource "aws_eks_access_entry" "admins" {
  for_each      = toset(local.cluster_admins)
  cluster_name  = module.cluster.cluster_name
  principal_arn = each.value == "root" ? "arn:aws:iam::${var.account_id}:root" : "arn:aws:iam::${var.account_id}:user/${each.value}"
  type          = "STANDARD"
}

# 2. 관리자 정책(AmazonEKSClusterAdminPolicy) 연결
resource "aws_eks_access_policy_association" "admins" {
  for_each      = toset(local.cluster_admins)
  cluster_name  = module.cluster.cluster_name
  policy_arn    = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy"
  principal_arn = aws_eks_access_entry.admins[each.key].principal_arn

  access_scope {
    type = "cluster"
  }
}
