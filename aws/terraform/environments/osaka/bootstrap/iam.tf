locals {
  upstream_alb_policy = jsondecode(file("${path.module}/policies/alb-v2.8.1.json"))
  # Official controller policy, further restrict the existing tag-presence guards to this cluster.
  alb_statements = [for s in local.upstream_alb_policy.Statement : merge(s, {
    for k, v in { Condition = merge(try(s.Condition, {}), {
      for sk, sv in { StringEquals = merge(try(s.Condition.StringEquals, {}),
        try(s.Condition.Null["aws:ResourceTag/elbv2.k8s.aws/cluster"], "true") == "false" ? { "aws:ResourceTag/elbv2.k8s.aws/cluster" = var.cluster_name } : {},
        try(s.Condition.Null["aws:RequestTag/elbv2.k8s.aws/cluster"], "true") == "false" ? { "aws:RequestTag/elbv2.k8s.aws/cluster" = var.cluster_name } : {}
      ) } : sk => sv if length(sv) > 0
    }) } : k => v if can(s.Condition)
  })]
}
resource "aws_iam_role" "alb" {
  name = "${var.cluster_name}-alb"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow", Principal = { Service = "pods.eks.amazonaws.com" }, Action = ["sts:AssumeRole", "sts:TagSession"]
      Condition = { StringEquals = {
        "aws:RequestTag/eks-cluster-arn"            = "arn:aws:eks:ap-northeast-3:${var.account_id}:cluster/${var.cluster_name}"
        "aws:RequestTag/kubernetes-namespace"       = "kube-system"
        "aws:RequestTag/kubernetes-service-account" = "aws-load-balancer-controller"
      } }
    }]
  })
}
resource "aws_iam_role_policy" "alb" {
  role   = aws_iam_role.alb.id
  policy = jsonencode({ Version = "2012-10-17", Statement = local.alb_statements })
}
resource "aws_eks_pod_identity_association" "alb" {
  cluster_name    = var.cluster_name
  namespace       = "kube-system"
  service_account = "aws-load-balancer-controller"
  role_arn        = aws_iam_role.alb.arn
  depends_on      = [aws_iam_role_policy.alb]
}
