# Every run is a plan with a mock provider. No AWS credentials or APIs.
mock_provider "aws" {
  override_during = plan
  mock_resource "aws_s3_bucket" {
    defaults = { id = "labbit-osaka-dr-slack-000000000000-trial01", arn = "arn:aws:s3:::labbit-osaka-dr-slack-000000000000-trial01" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:ap-northeast-3:000000000000:secret:labbit/osaka/dr-precheck/slack-trial-Ab1234" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:ap-northeast-3:000000000000:log-group:/aws/lambda/labbit-dr-slack-trial-sender" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::000000000000:role/labbit-dr-slack-trial-sender" }
  }
}

variables {
  account_id           = "000000000000"
  deployment_name      = "labbit-dr-slack-trial"
  evidence_bucket_name = "labbit-osaka-dr-slack-000000000000-trial01"
  evidence_prefix      = "slack-trial/trial01"
  secret_name          = "labbit/osaka/dr-precheck/slack-trial"
  lambda_zip_path      = "../../../../../.local/deployment-sdk.zip"
  log_retention_days   = 7
}

run "default_creates_nothing" {
  command = plan
  assert {
    condition     = length(aws_s3_bucket.trial) == 0 && length(aws_secretsmanager_secret.trial) == 0 && length(aws_lambda_function.sender) == 0 && length(aws_iam_role.sender) == 0 && length(aws_cloudwatch_log_group.trial) == 0
    error_message = "Default inputs must not provision trial infrastructure."
  }
}
run "provisioning_keeps_delivery_disabled_and_storage_retained" {
  command = plan
  variables {
    provision_trial  = true
    provision_sender = true
  }
  assert {
    condition     = aws_lambda_function.sender[0].environment[0].variables.DR_SLACK_DELIVERY_ENABLED == "false" && aws_lambda_function.sender[0].handler == "dr_precheck.handlers.slack_notification_handler" && aws_lambda_function.sender[0].reserved_concurrent_executions == 1 && aws_lambda_function_event_invoke_config.sender[0].maximum_retry_attempts == 0
    error_message = "A provisioned sender remains disabled with explicit handler, bounded concurrency and no function-error retry."
  }
  assert {
    condition     = !aws_s3_bucket.trial[0].force_destroy && aws_s3_bucket_versioning.trial[0].versioning_configuration[0].status == "Enabled" && one(aws_s3_bucket_server_side_encryption_configuration.trial[0].rule).apply_server_side_encryption_by_default[0].sse_algorithm == "AES256" && aws_secretsmanager_secret.trial[0].recovery_window_in_days == 30
    error_message = "Keep versioned encrypted evidence and recoverable Secret metadata."
  }
  assert {
    condition     = aws_s3_bucket_public_access_block.trial[0].block_public_acls && aws_s3_bucket_public_access_block.trial[0].block_public_policy && aws_s3_bucket_public_access_block.trial[0].ignore_public_acls && aws_s3_bucket_public_access_block.trial[0].restrict_public_buckets && jsondecode(aws_s3_bucket_policy.trial[0].policy).Statement[0].Condition.Bool["aws:SecureTransport"] == "false"
    error_message = "The evidence bucket must block public access and deny non-TLS requests."
  }
}
run "explicit_enable_one_secret_routes_and_scoped_permissions" {
  command = plan
  variables {
    provision_trial  = true
    provision_sender = true
    enable_delivery  = true
  }
  assert {
    condition     = aws_lambda_function.sender[0].environment[0].variables.DR_SLACK_DELIVERY_ENABLED == "true" && length(toset(values(jsondecode(aws_lambda_function.sender[0].environment[0].variables.DR_SLACK_SETTINGS_JSON).routes))) == 1 && toset(keys(jsondecode(aws_lambda_function.sender[0].environment[0].variables.DR_SLACK_SETTINGS_JSON).routes)) == toset(["info", "warning", "critical"])
    error_message = "Trial uses one Secret ARN across all three sender routes."
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.sender[0].policy).Statement[0].Resource == ["arn:aws:s3:::labbit-osaka-dr-slack-000000000000-trial01/slack-trial/trial01/*/manifest.json", "arn:aws:s3:::labbit-osaka-dr-slack-000000000000-trial01/slack-trial/trial01/*/notifications/*/notice.json", "arn:aws:s3:::labbit-osaka-dr-slack-000000000000-trial01/slack-trial/trial01/*/notifications/*/claim.json", "arn:aws:s3:::labbit-osaka-dr-slack-000000000000-trial01/slack-trial/trial01/*/notifications/*/result.json"] && jsondecode(aws_iam_role_policy.sender[0].policy).Statement[1].Action == ["s3:PutObject"] && length(jsondecode(aws_iam_role_policy.sender[0].policy).Statement[1].Resource) == 2
    error_message = "Sender must read only the trial outbox paths and write only claim/result."
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.sender[0].policy).Statement[2].Action == ["secretsmanager:GetSecretValue"] && jsondecode(aws_iam_role_policy.sender[0].policy).Statement[2].Resource == ["arn:aws:secretsmanager:ap-northeast-3:000000000000:secret:labbit/osaka/dr-precheck/slack-trial-Ab1234"] && length(jsondecode(aws_iam_role_policy.sender[0].policy).Statement) == 4
    error_message = "No DB/EKS/SSM/SFN mutation, Secret write, KMS or extra data privileges belong in the sender role."
  }
}
run "enable_without_provision_is_rejected" {
  command = plan
  variables { enable_delivery = true }
  expect_failures = [var.enable_delivery]
}
run "wildcard_prefix_is_rejected" {
  command = plan
  variables { evidence_prefix = "slack-trial/*" }
  expect_failures = [var.evidence_prefix]
}
run "foreign_account_bucket_is_rejected" {
  command = plan
  variables { evidence_bucket_name = "labbit-osaka-dr-slack-111111111111-trial01" }
  expect_failures = [var.evidence_bucket_name]
}
run "seoul_existing_secret_name_is_rejected" {
  command = plan
  variables { secret_name = "labbit/seoul/alertmanager-slack" }
  expect_failures = [var.secret_name]
}
run "code_only_zip_is_rejected" {
  command = plan
  variables {
    provision_trial  = true
    provision_sender = true
    lambda_zip_path  = "../../../../../.local/deployment-code-only.zip"
  }
  expect_failures = [aws_lambda_function.sender[0]]
}

run "retained_eight_without_zip_or_sender" {
  command = plan
  variables {
    provision_trial    = true
    lambda_zip_path    = null
    log_retention_days = 30
  }
  assert {
    condition     = length(aws_s3_bucket.trial) + length(aws_s3_bucket_public_access_block.trial) + length(aws_s3_bucket_ownership_controls.trial) + length(aws_s3_bucket_versioning.trial) + length(aws_s3_bucket_server_side_encryption_configuration.trial) + length(aws_s3_bucket_policy.trial) + length(aws_secretsmanager_secret.trial) + length(aws_cloudwatch_log_group.trial) == 8
    error_message = "Retain the same eight resource addresses; no state moves or imports."
  }
  assert {
    condition     = length(aws_lambda_function.sender) == 0 && length(aws_lambda_function_event_invoke_config.sender) == 0 && length(aws_iam_role.sender) == 0 && length(aws_iam_role_policy.sender) == 0 && output.trial_resources.lambda_name == null && !output.trial_resources.sender_provisioned && !output.trial_resources.delivery_enabled
    error_message = "Old provision_trial=true inputs must not recreate any sender or expose a stale Lambda name."
  }
  assert {
    condition     = aws_cloudwatch_log_group.trial[0].retention_in_days == 30 && aws_secretsmanager_secret.trial[0].recovery_window_in_days == 30 && !aws_s3_bucket.trial[0].force_destroy && aws_s3_bucket_versioning.trial[0].versioning_configuration[0].status == "Enabled" && one(aws_s3_bucket_server_side_encryption_configuration.trial[0].rule).apply_server_side_encryption_by_default[0].sse_algorithm == "AES256"
    error_message = "Retain 30-day logs, existing Secret recovery and encrypted versioned evidence."
  }
}
run "retained_eight_ignores_obsolete_zip_path" {
  command = plan
  variables {
    provision_trial    = true
    lambda_zip_path    = "not-present/obsolete.zip"
    log_retention_days = 30
  }
  assert {
    condition     = !output.trial_resources.sender_provisioned && output.trial_resources.lambda_name == null
    error_message = "Retention must not read old deployment ZIPs or manifests."
  }
}
run "retained_delivery_enable_is_rejected" {
  command = plan
  variables {
    provision_trial    = true
    enable_delivery    = true
    log_retention_days = 30
  }
  expect_failures = [var.enable_delivery]
}
run "sender_without_trial_is_rejected" {
  command = plan
  variables { provision_sender = true }
  expect_failures = [var.provision_sender]
}
run "retained_old_seven_day_logs_are_rejected" {
  command = plan
  variables {
    provision_trial    = true
    log_retention_days = 7
  }
  expect_failures = [var.log_retention_days]
}
