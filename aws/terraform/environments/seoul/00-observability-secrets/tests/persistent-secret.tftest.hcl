mock_provider "aws" {}

run "metadata_only_persistent_secret" {
  command = plan
  assert {
    condition     = aws_secretsmanager_secret.grafana_admin.name == "labbit/seoul/grafana-admin" && aws_secretsmanager_secret.grafana_admin.recovery_window_in_days == 30
    error_message = "Grafana credential must use its persistent name and recoverable deletion window."
  }
}

run "metadata_only_alertmanager_slack_secret" {
  command = plan
  assert {
    condition     = aws_secretsmanager_secret.alertmanager_slack.name == "labbit/seoul/alertmanager-slack" && aws_secretsmanager_secret.alertmanager_slack.recovery_window_in_days == 30
    error_message = "Alertmanager Slack secret must use its persistent name and recoverable deletion window."
  }
}
