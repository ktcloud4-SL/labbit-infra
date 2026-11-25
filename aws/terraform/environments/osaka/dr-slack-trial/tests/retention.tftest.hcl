# Synthetic local Mock State only. No backend, AWS identity or live provider calls.
mock_provider "aws" {}

variables {
  provision_trial      = true
  account_id           = "000000000000"
  deployment_name      = "labbit-dr-slack-trial"
  evidence_bucket_name = "labbit-osaka-dr-slack-000000000000-trial01"
  evidence_prefix      = "slack-trial/trial01"
  secret_name          = "labbit/osaka/dr-precheck/slack-trial"
}

run "seed_eight_in_synthetic_mock_state" {
  command = apply
  assert {
    condition     = !output.trial_resources.sender_provisioned && output.trial_resources.lambda_name == null && aws_cloudwatch_log_group.trial[0].retention_in_days == 30 && aws_secretsmanager_secret.trial[0].recovery_window_in_days == 30
    error_message = "Mock State must retain eight resources, no sender, no ZIP and the default 30-day policies."
  }
}

run "same_retention_inputs_keep_mock_state_unchanged" {
  command = plan
  assert {
    condition     = length(aws_lambda_function.sender) == 0 && length(aws_lambda_function_event_invoke_config.sender) == 0 && length(aws_iam_role.sender) == 0 && length(aws_iam_role_policy.sender) == 0 && output.trial_resources == run.seed_eight_in_synthetic_mock_state.trial_resources
    error_message = "Replanning retained Mock State must not restore a sender or change its outputs."
  }
}
