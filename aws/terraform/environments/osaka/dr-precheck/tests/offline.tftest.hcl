mock_provider "aws" {
  override_during = plan
  mock_data "aws_s3_bucket" { defaults = { region = "ap-northeast-3" } }
  mock_resource "aws_iam_role" { defaults = { arn = "arn:aws:iam::000000000000:role/synthetic-dr" } }
  mock_resource "aws_cloudwatch_log_group" { defaults = { arn = "arn:aws:logs:ap-northeast-3:000000000000:log-group:synthetic" } }
  mock_resource "aws_lambda_function" { defaults = { arn = "arn:aws:lambda:ap-northeast-3:000000000000:function:synthetic" } }
}

variables {
  account_id         = "000000000000"
  deployment_name    = "labbit-dr-offline"
  evidence_bucket    = "synthetic-dr-evidence"
  evidence_prefix    = "precheck"
  db_instance_id     = "synthetic-osaka-replica"
  eks_cluster_name   = "synthetic-osaka-eks"
  lambda_zip_path    = "../../../../../.local/deployment-sdk.zip"
  log_retention_days = 7
}

run "read_only_deployment" {
  command = plan
  assert {
    condition     = length(aws_lambda_function.notification_monitor) == 0 && length(aws_cloudwatch_event_rule.notification_terminal) == 0 && length(aws_lambda_function.slack_delivery) == 0
    error_message = "Terminal monitor is opt-in; no real Slack delivery is provisioned."
  }
  assert {
    condition     = length(aws_lambda_function.task) == 4 && aws_lambda_function.task["check"].timeout == 150 && aws_lambda_function.task["check"].runtime == "python3.12"
    error_message = "Four bounded Python task functions are required."
  }
  assert {
    condition     = local.package.sdk_vendored && filesha256(var.lambda_zip_path) == local.package.sha256
    error_message = "Deployment requires the SDK-vendored package."
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.check_reads.policy).Statement[2].Action == ["cloudwatch:GetMetricStatistics"] && jsondecode(aws_iam_role_policy.check_reads.policy).Statement[0].Resource == "arn:aws:rds:ap-northeast-3:000000000000:db:synthetic-osaka-replica"
    error_message = "Only scoped Osaka RDS/EKS and regional CloudWatch reads are allowed."
  }
  assert {
    condition     = aws_sfn_state_machine.precheck.type == "STANDARD" && jsondecode(aws_sfn_state_machine.precheck.definition).States.Held.Type == "Succeed"
    error_message = "Standard workflow must finish at human-review/HOLD only."
  }
}

run "task_list_is_bucket_and_nested_prefix_scoped" {
  command = plan
  variables { evidence_prefix = "precheck/trial01" }
  assert {
    condition = alltrue([for role in aws_iam_role_policy.task :
      length(jsondecode(role.policy).Statement) == 3 &&
      jsondecode(role.policy).Statement[0].Action == ["s3:GetObject", "s3:PutObject"] &&
      jsondecode(role.policy).Statement[0].Resource == "arn:aws:s3:::synthetic-dr-evidence/precheck/trial01/*" &&
      jsondecode(role.policy).Statement[1] == {
        Effect    = "Allow", Action = ["s3:ListBucket"],
        Resource  = "arn:aws:s3:::synthetic-dr-evidence",
        Condition = { StringLike = { "s3:prefix" = ["precheck/trial01/*"] } }
      }
    ])
    error_message = "All four task policies must keep object access scoped and ListBucket conditional on the exact nested prefix."
  }
  assert {
    condition     = toset(keys(aws_iam_role_policy.task)) == toset(["begin", "check", "finalize", "hold"]) && alltrue([for role in aws_iam_role_policy.task : jsondecode(role.policy).Statement[2].Action == ["logs:CreateLogStream", "logs:PutLogEvents"]])
    error_message = "Only the four existing tasks receive this policy; logging remains unchanged."
  }
}

run "task_list_preserves_service_scoped_optional_kms" {
  command = plan
  variables {
    evidence_prefix      = "precheck/trial02"
    evidence_kms_key_arn = "arn:aws:kms:ap-northeast-3:000000000000:key/synthetic-key"
  }
  assert {
    condition = alltrue([for role in aws_iam_role_policy.task :
      length(jsondecode(role.policy).Statement) == 4 &&
      jsondecode(role.policy).Statement[1].Condition.StringLike["s3:prefix"] == ["precheck/trial02/*"] &&
      jsondecode(role.policy).Statement[3].Action == ["kms:Decrypt", "kms:GenerateDataKey"] &&
      jsondecode(role.policy).Statement[3].Resource == var.evidence_kms_key_arn &&
      jsondecode(role.policy).Statement[3].Condition.StringEquals["kms:ViaService"] == "s3.ap-northeast-3.amazonaws.com"
    ])
    error_message = "Optional KMS must remain exact-key/service scoped when the ListBucket statement is added."
  }
}

run "list_prefix_wildcard_injection_is_rejected" {
  command = plan
  variables { evidence_prefix = "precheck/*" }
  expect_failures = [var.evidence_prefix]
}

run "list_prefix_traversal_is_rejected" {
  command = plan
  variables { evidence_prefix = "precheck/../archive" }
  expect_failures = [var.evidence_prefix]
}

run "opt_in_slack_delivery_scoped_and_no_trigger" {
  command = plan
  variables {
    slack_delivery_enabled = true
    slack_secret_arns = {
      info     = "arn:aws:secretsmanager:ap-northeast-3:000000000000:secret:labbit/osaka/dr-precheck/info-Ab1234"
      warning  = "arn:aws:secretsmanager:ap-northeast-3:000000000000:secret:labbit/osaka/dr-precheck/warning-Ab1234"
      critical = "arn:aws:secretsmanager:ap-northeast-3:000000000000:secret:labbit/osaka/dr-precheck/critical-Ab1234"
    }
    slack_secret_kms_key_arn = "arn:aws:kms:ap-northeast-3:000000000000:key/synthetic-key"
  }
  assert {
    condition     = aws_lambda_function.slack_delivery[0].handler == "dr_precheck.handlers.slack_notification_handler" && aws_lambda_function.slack_delivery[0].reserved_concurrent_executions == 1 && aws_lambda_function_event_invoke_config.slack_delivery[0].maximum_retry_attempts == 0
    error_message = "Delivery is single-concurrency, explicit invocation, no automatic retry."
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.slack_delivery[0].policy).Statement[2].Action == ["secretsmanager:GetSecretValue"] && length(jsondecode(aws_iam_role_policy.slack_delivery[0].policy).Statement[2].Resource) == 3 && jsondecode(aws_iam_role_policy.slack_delivery[0].policy).Statement[1].Action == ["s3:PutObject"] && length(jsondecode(aws_iam_role_policy.slack_delivery[0].policy).Statement[1].Resource) == 2
    error_message = "Only exact webhook secrets and notification claim/result writes are allowed."
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.slack_delivery[0].policy).Statement[4].Condition.StringEquals["kms:ViaService"] == "secretsmanager.ap-northeast-3.amazonaws.com" && aws_lambda_function.slack_delivery[0].environment[0].variables.DR_SLACK_DELIVERY_ENABLED == "true"
    error_message = "Optional Secret CMK decryption must be service scoped; delivery only enabled by opt-in."
  }
}

run "foreign_slack_secret_is_rejected" {
  command = plan
  variables {
    slack_delivery_enabled = true
    slack_secret_arns = {
      info     = "arn:aws:secretsmanager:ap-northeast-2:000000000000:secret:labbit/osaka/dr-precheck/info-Ab1234"
      warning  = "arn:aws:secretsmanager:ap-northeast-3:111111111111:secret:labbit/osaka/dr-precheck/warning-Ab1234"
      critical = "arn:aws:secretsmanager:ap-northeast-3:000000000000:secret:labbit/osaka/dr-precheck/critical-Ab1234"
    }
  }
  expect_failures = [var.slack_secret_arns]
}

run "terminal_outbox_monitor_only" {
  command = plan
  variables { notification_terminal_monitor = true }
  assert {
    condition     = aws_lambda_function.notification_monitor[0].handler == "dr_precheck.handlers.terminal_notification_handler" && aws_lambda_function.notification_monitor[0].reserved_concurrent_executions == 1
    error_message = "Monitor must be a bounded outbox handler."
  }
  assert {
    condition     = jsondecode(aws_cloudwatch_event_rule.notification_terminal[0].event_pattern).detail.status == ["FAILED", "TIMED_OUT", "ABORTED"] && jsondecode(aws_cloudwatch_event_rule.notification_terminal[0].event_pattern).detail.stateMachineArn == [local.machine_arn] && aws_lambda_permission.notification_terminal[0].source_account == var.account_id
    error_message = "Only this Osaka machine's terminal events may invoke the monitor."
  }
  assert {
    condition     = length(jsondecode(aws_iam_role_policy.notification_monitor[0].policy).Statement) == 2 && jsondecode(aws_iam_role_policy.notification_monitor[0].policy).Statement[0].Resource == "arn:aws:s3:::synthetic-dr-evidence/precheck/*" && aws_cloudwatch_event_target.notification_terminal[0].retry_policy[0].maximum_retry_attempts == 2
    error_message = "Monitor can only write/read scoped Evidence and logs, with bounded event replay."
  }
}

run "code_only_package_is_rejected" {
  command = plan
  variables { lambda_zip_path = "../../../../../.local/deployment-code-only.zip" }
  expect_failures = [aws_lambda_function.task]
}

run "foreign_bucket_region_is_rejected" {
  command = plan
  override_data {
    target = data.aws_s3_bucket.evidence
    values = { region = "ap-northeast-2" }
  }
  expect_failures = [aws_lambda_function.task]
}
