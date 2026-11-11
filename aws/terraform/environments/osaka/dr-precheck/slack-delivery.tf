# Opt-in sender only. No bucket notification, schedule or state-machine mutation.
variable "slack_delivery_enabled" {
  type    = bool
  default = false
}
variable "slack_secret_arns" {
  type    = map(string)
  default = {}
  validation {
    condition = !var.slack_delivery_enabled || (
      toset(keys(var.slack_secret_arns)) == toset(["info", "warning", "critical"]) &&
      alltrue([for arn in values(var.slack_secret_arns) : can(regex("^arn:aws:secretsmanager:ap-northeast-3:${var.account_id}:secret:labbit/osaka/dr-precheck/[a-z0-9_-]{1,40}-[A-Za-z0-9]{6}$", arn))])
    )
    error_message = "Enabled delivery needs three named routes with exact same-account Osaka Secret ARNs. Never pass webhook URLs."
  }
}
variable "slack_secret_kms_key_arn" {
  type     = string
  default  = null
  nullable = true
  validation {
    condition     = var.slack_secret_kms_key_arn == null ? true : can(regex("^arn:aws:kms:ap-northeast-3:${var.account_id}:key/[A-Za-z0-9-]+$", var.slack_secret_kms_key_arn))
    error_message = "Use a same-account Osaka Secret CMK ARN, or null for the AWS-managed Secrets Manager key."
  }
}

resource "aws_cloudwatch_log_group" "slack_delivery" {
  count             = var.slack_delivery_enabled ? 1 : 0
  name              = "/aws/lambda/${var.deployment_name}-slack-delivery"
  retention_in_days = var.log_retention_days
}
resource "aws_iam_role" "slack_delivery" {
  count = var.slack_delivery_enabled ? 1 : 0
  name  = "${var.deployment_name}-slack-delivery"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole"
  }] })
}
resource "aws_iam_role_policy" "slack_delivery" {
  count = var.slack_delivery_enabled ? 1 : 0
  role  = aws_iam_role.slack_delivery[0].id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat([
    { Effect = "Allow", Action = ["s3:GetObject"], Resource = [
      "arn:aws:s3:::${var.evidence_bucket}/${var.evidence_prefix}/*/manifest.json",
      "arn:aws:s3:::${var.evidence_bucket}/${var.evidence_prefix}/*/notifications/*/notice.json",
      "arn:aws:s3:::${var.evidence_bucket}/${var.evidence_prefix}/*/notifications/*/claim.json",
      "arn:aws:s3:::${var.evidence_bucket}/${var.evidence_prefix}/*/notifications/*/result.json"
    ] },
    { Effect = "Allow", Action = ["s3:PutObject"], Resource = [
      "arn:aws:s3:::${var.evidence_bucket}/${var.evidence_prefix}/*/notifications/*/claim.json",
      "arn:aws:s3:::${var.evidence_bucket}/${var.evidence_prefix}/*/notifications/*/result.json"
    ] },
    { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = distinct(values(var.slack_secret_arns)),
    Condition = { StringEquals = { "aws:RequestedRegion" = "ap-northeast-3" } } },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.slack_delivery[0].arn}:*" }
    ], local.kms_statements, var.slack_secret_kms_key_arn == null ? [] : [{
      Effect = "Allow", Action = ["kms:Decrypt"], Resource = var.slack_secret_kms_key_arn,
      Condition = { StringEquals = { "kms:ViaService" = "secretsmanager.ap-northeast-3.amazonaws.com",
      "kms:EncryptionContext:SecretARN" = distinct(values(var.slack_secret_arns)) } }
  }]) })
}
resource "aws_lambda_function" "slack_delivery" {
  count                          = var.slack_delivery_enabled ? 1 : 0
  function_name                  = "${var.deployment_name}-slack-delivery"
  role                           = aws_iam_role.slack_delivery[0].arn
  runtime                        = "python3.12"
  architectures                  = ["x86_64"]
  handler                        = "dr_precheck.handlers.slack_notification_handler"
  filename                       = var.lambda_zip_path
  source_code_hash               = filebase64sha256(var.lambda_zip_path)
  timeout                        = 120
  memory_size                    = 256
  reserved_concurrent_executions = 1
  environment {
    variables = {
      DR_EVIDENCE_BUCKET        = var.evidence_bucket, DR_EVIDENCE_PREFIX = var.evidence_prefix,
      DR_SLACK_DELIVERY_ENABLED = "true", DR_NOTIFY_ACCOUNT_ID = var.account_id,
      DR_SLACK_SETTINGS_JSON = jsonencode({ schema_version = "labbit.dr.slack-delivery.v1-proposal", transport = "SLACK_WEBHOOK",
      routes = var.slack_secret_arns, timeout_seconds = 5 })
    }
  }
  depends_on = [aws_iam_role_policy.slack_delivery]
  lifecycle {
    precondition {
      condition     = local.package.sdk_vendored == true && local.package.sha256 == filesha256(var.lambda_zip_path) && contains(keys(local.package.source_sha256), "dr_precheck/slack_delivery.py") && data.aws_s3_bucket.evidence.region == "ap-northeast-3"
      error_message = "Current verified SDK ZIP with Slack module and Osaka Evidence bucket required."
    }
  }
}
resource "aws_lambda_function_event_invoke_config" "slack_delivery" {
  count                        = var.slack_delivery_enabled ? 1 : 0
  function_name                = aws_lambda_function.slack_delivery[0].function_name
  maximum_event_age_in_seconds = 60
  maximum_retry_attempts       = 0
}

output "slack_delivery_lambda_arn" {
  value = var.slack_delivery_enabled ? aws_lambda_function.slack_delivery[0].arn : null
}
