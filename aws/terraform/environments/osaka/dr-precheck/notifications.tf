# Optional terminal-failure outbox only. Does NOT send Slack or start recovery.
variable "notification_terminal_monitor" {
  type    = bool
  default = false
}

resource "aws_cloudwatch_log_group" "notification_monitor" {
  count             = var.notification_terminal_monitor ? 1 : 0
  name              = "/aws/lambda/${var.deployment_name}-notification-monitor"
  retention_in_days = var.log_retention_days
}

resource "aws_iam_role" "notification_monitor" {
  count = var.notification_terminal_monitor ? 1 : 0
  name  = "${var.deployment_name}-notification-monitor"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole"
  }] })
}

resource "aws_iam_role_policy" "notification_monitor" {
  count = var.notification_terminal_monitor ? 1 : 0
  role  = aws_iam_role.notification_monitor[0].id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat([
    local.s3_statement,
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"],
    Resource = "${aws_cloudwatch_log_group.notification_monitor[0].arn}:*" }
  ], local.kms_statements) })
}

resource "aws_lambda_function" "notification_monitor" {
  count                          = var.notification_terminal_monitor ? 1 : 0
  function_name                  = "${var.deployment_name}-notification-monitor"
  role                           = aws_iam_role.notification_monitor[0].arn
  runtime                        = "python3.12"
  architectures                  = ["x86_64"]
  handler                        = "dr_precheck.handlers.terminal_notification_handler"
  filename                       = var.lambda_zip_path
  source_code_hash               = filebase64sha256(var.lambda_zip_path)
  timeout                        = 45
  memory_size                    = 256
  reserved_concurrent_executions = 1
  environment {
    variables = {
      DR_EVIDENCE_BUCKET            = var.evidence_bucket, DR_EVIDENCE_PREFIX = var.evidence_prefix,
      DR_NOTIFY_MONITOR_MACHINE_ARN = local.machine_arn
    }
  }
  depends_on = [aws_iam_role_policy.notification_monitor]
  lifecycle {
    precondition {
      condition     = local.package.sdk_vendored == true && local.package.sha256 == filesha256(var.lambda_zip_path) && data.aws_s3_bucket.evidence.region == "ap-northeast-3"
      error_message = "Verified SDK package and Osaka Evidence bucket required."
    }
  }
}

resource "aws_cloudwatch_event_rule" "notification_terminal" {
  count = var.notification_terminal_monitor ? 1 : 0
  name  = "${var.deployment_name}-terminal"
  event_pattern = jsonencode({ source = ["aws.states"], "detail-type" = ["Step Functions Execution Status Change"],
    account = [var.account_id], region = ["ap-northeast-3"],
    detail  = { stateMachineArn = [local.machine_arn], status = ["FAILED", "TIMED_OUT", "ABORTED"] }
  })
}

resource "aws_cloudwatch_event_target" "notification_terminal" {
  count = var.notification_terminal_monitor ? 1 : 0
  rule  = aws_cloudwatch_event_rule.notification_terminal[0].name
  arn   = aws_lambda_function.notification_monitor[0].arn
  retry_policy {
    maximum_event_age_in_seconds = 3600
    maximum_retry_attempts       = 2
  }
}

resource "aws_lambda_permission" "notification_terminal" {
  count          = var.notification_terminal_monitor ? 1 : 0
  statement_id   = "AllowExactTerminalRule"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.notification_monitor[0].function_name
  principal      = "events.amazonaws.com"
  source_arn     = aws_cloudwatch_event_rule.notification_terminal[0].arn
  source_account = var.account_id
}
