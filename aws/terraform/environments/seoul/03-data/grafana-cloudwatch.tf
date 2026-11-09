# Grafana native CloudWatch metrics only; no database credentials or exporter.
data "aws_caller_identity" "grafana_cloudwatch" {}
data "aws_partition" "grafana_cloudwatch" {}

data "aws_iam_policy_document" "grafana_cloudwatch_trust" {
  statement {
    sid     = "OnlySeoulGrafanaPodIdentity"
    effect  = "Allow"
    actions = ["sts:AssumeRole", "sts:TagSession"]
    principals {
      type        = "Service"
      identifiers = ["pods.eks.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/eks-cluster-arn"
      values   = ["arn:${data.aws_partition.grafana_cloudwatch.partition}:eks:ap-northeast-2:${data.aws_caller_identity.grafana_cloudwatch.account_id}:cluster/labbit-seoul-cluster"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/kubernetes-namespace"
      values   = ["observability"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/kubernetes-service-account"
      values   = ["kube-prometheus-stack-grafana"]
    }
  }
}

data "aws_iam_policy_document" "grafana_cloudwatch_metrics" {
  statement {
    sid     = "ReadSeoulCloudWatchMetricsOnly"
    effect  = "Allow"
    actions = ["cloudwatch:GetMetricData", "cloudwatch:ListMetrics"]
    # These API actions have no metric/dimension-level IAM resource restriction.
    # The dashboard's AWS/RDS + DB dimension is not an authorization boundary.
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = ["ap-northeast-2"]
    }
  }
}

resource "aws_iam_role" "grafana_cloudwatch" {
  name               = "labbit-seoul-grafana-cloudwatch"
  description        = "Grafana Seoul CloudWatch metrics via scoped EKS Pod Identity"
  assume_role_policy = data.aws_iam_policy_document.grafana_cloudwatch_trust.json
}

resource "aws_iam_policy" "grafana_cloudwatch" {
  name        = "labbit-seoul-grafana-cloudwatch-metrics"
  description = "Two read-only CloudWatch metric actions in Seoul; no logs or secret access"
  policy      = data.aws_iam_policy_document.grafana_cloudwatch_metrics.json
}

resource "aws_iam_role_policy_attachment" "grafana_cloudwatch" {
  role       = aws_iam_role.grafana_cloudwatch.name
  policy_arn = aws_iam_policy.grafana_cloudwatch.arn
}

resource "aws_eks_pod_identity_association" "grafana_cloudwatch" {
  cluster_name    = "labbit-seoul-cluster"
  namespace       = "observability"
  service_account = "kube-prometheus-stack-grafana"
  role_arn        = aws_iam_role.grafana_cloudwatch.arn

  depends_on = [
    aws_iam_role_policy_attachment.grafana_cloudwatch,
    aws_iam_role_policy_attachment.grafana_admin_secret,
  ]
}
