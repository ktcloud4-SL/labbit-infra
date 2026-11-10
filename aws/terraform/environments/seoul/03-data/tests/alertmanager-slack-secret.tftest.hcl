mock_provider "aws" {
  mock_data "aws_partition" { defaults = { partition = "aws", dns_suffix = "amazonaws.com" } }
  mock_data "aws_region" { defaults = { name = "ap-northeast-2" } }
  mock_data "aws_caller_identity" { defaults = { account_id = "111111111111" } }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
  mock_data "aws_security_group" { defaults = { vpc_id = "vpc-11111111" } }
}
mock_provider "random" {}
override_data {
  target = data.terraform_remote_state.network
  values = { outputs = { vpc_id = "vpc-11111111", database_subnet_group_name = "fixture-database" } }
}

override_data {
  target = data.terraform_remote_state.cluster
  values = { outputs = { node_security_group_id = "sg-44444444" } }
}

override_data {
  target = data.aws_security_group.source_nodes
  values = { id = "sg-44444444", vpc_id = "vpc-11111111" }
}
override_resource {
  target          = aws_security_group.rds_sg
  override_during = plan
  values          = { id = "sg-11111111" }
}
override_resource {
  target          = module.db_network_fence.aws_security_group.quarantine[0]
  override_during = plan
  values          = { id = "sg-33333333" }
}
run "alertmanager_reads_only_its_slack_secret" {
  command = plan
  assert {
    condition     = length(data.aws_iam_policy_document.alertmanager_slack_secret.statement) == 1 && toset(one(data.aws_iam_policy_document.alertmanager_slack_secret.statement).actions) == toset(["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"])
    error_message = "Alertmanager must not gain secret mutation/listing or unrelated AWS actions."
  }
  assert {
    condition     = toset(one(data.aws_iam_policy_document.alertmanager_slack_secret.statement).resources) == toset(["arn:aws:secretsmanager:ap-northeast-2:111111111111:secret:labbit/seoul/alertmanager-slack-??????"])
    error_message = "Secret access must be restricted to this account/region/name and AWS's six-character suffix."
  }
  assert {
    condition     = aws_iam_role_policy_attachment.alertmanager_slack_secret.role == aws_iam_role.alertmanager_slack.name && aws_eks_pod_identity_association.alertmanager_slack.namespace == "observability" && aws_eks_pod_identity_association.alertmanager_slack.service_account == "kube-prometheus-stack-alertmanager"
    error_message = "Webhook access must stay on the dedicated Alertmanager role/SA, not Grafana, Backend or node identity."
  }
}
