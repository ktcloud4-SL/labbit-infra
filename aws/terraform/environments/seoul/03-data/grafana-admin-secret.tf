# Extend the existing Grafana Pod Identity role, not the node or Backend role.
# The trailing six characters are the AWS Secrets Manager generated ARN suffix.
data "aws_iam_policy_document" "grafana_admin_secret" {
  statement {
    sid       = "ReadOnlySeoulGrafanaAdminPassword"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
    resources = ["arn:${data.aws_partition.grafana_cloudwatch.partition}:secretsmanager:ap-northeast-2:${data.aws_caller_identity.grafana_cloudwatch.account_id}:secret:labbit/seoul/grafana-admin-??????"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = ["ap-northeast-2"]
    }
  }
}

resource "aws_iam_policy" "grafana_admin_secret" {
  name        = "labbit-seoul-grafana-admin-secret-read"
  description = "Only the persistent Seoul Grafana admin secret; no mutation or secret listing"
  policy      = data.aws_iam_policy_document.grafana_admin_secret.json
}

resource "aws_iam_role_policy_attachment" "grafana_admin_secret" {
  role       = aws_iam_role.grafana_cloudwatch.name
  policy_arn = aws_iam_policy.grafana_admin_secret.arn
}
