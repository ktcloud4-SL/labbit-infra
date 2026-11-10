# LBT-200: Alertmanager reads only its Slack webhook secret through a dedicated Pod Identity role.
# Separate from the Grafana, Backend and node roles. The Secret itself lives in 00-observability-secrets.
data "aws_iam_policy_document" "alertmanager_slack_trust" {
  statement {
    sid     = "OnlySeoulAlertmanagerPodIdentity"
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
      values   = ["kube-prometheus-stack-alertmanager"]
    }
  }
}

# The trailing six characters are the AWS Secrets Manager generated ARN suffix.
data "aws_iam_policy_document" "alertmanager_slack_secret" {
  statement {
    sid       = "ReadOnlySeoulAlertmanagerSlackWebhooks"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
    resources = ["arn:${data.aws_partition.grafana_cloudwatch.partition}:secretsmanager:ap-northeast-2:${data.aws_caller_identity.grafana_cloudwatch.account_id}:secret:labbit/seoul/alertmanager-slack-??????"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = ["ap-northeast-2"]
    }
  }
}

resource "aws_iam_role" "alertmanager_slack" {
  name               = "labbit-seoul-alertmanager-slack"
  description        = "Seoul Alertmanager Slack webhook secret read via scoped EKS Pod Identity"
  assume_role_policy = data.aws_iam_policy_document.alertmanager_slack_trust.json
}

resource "aws_iam_policy" "alertmanager_slack_secret" {
  name        = "labbit-seoul-alertmanager-slack-secret-read"
  description = "Only the persistent Seoul Alertmanager Slack secret; no mutation or secret listing"
  policy      = data.aws_iam_policy_document.alertmanager_slack_secret.json
}

resource "aws_iam_role_policy_attachment" "alertmanager_slack_secret" {
  role       = aws_iam_role.alertmanager_slack.name
  policy_arn = aws_iam_policy.alertmanager_slack_secret.arn
}

resource "aws_eks_pod_identity_association" "alertmanager_slack" {
  cluster_name    = "labbit-seoul-cluster"
  namespace       = "observability"
  service_account = "kube-prometheus-stack-alertmanager"
  role_arn        = aws_iam_role.alertmanager_slack.arn

  depends_on = [aws_iam_role_policy_attachment.alertmanager_slack_secret]
}
