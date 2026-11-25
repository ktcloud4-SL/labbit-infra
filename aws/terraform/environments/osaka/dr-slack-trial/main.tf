# Standalone trial: retained evidence does not implicitly recreate a sender.
# Secret versions, object upload and Lambda invocation are outside this root.
terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
  backend "s3" {}
}

provider "aws" {
  region              = "ap-northeast-3"
  allowed_account_ids = [var.account_id]
  default_tags { tags = { Jira = "LBT-60", Purpose = "standalone-slack-trial" } }
}

variable "provision_trial" {
  type    = bool
  default = false
}
variable "provision_sender" {
  description = "Explicit, separately reviewed opt-in to the four sender resources. Keep false for retained Stage 2A evidence."
  type        = bool
  default     = false
  validation {
    condition     = !var.provision_sender || var.provision_trial
    error_message = "Sender provisioning requires explicit trial provisioning."
  }
}
variable "enable_delivery" {
  type    = bool
  default = false
  validation {
    condition     = !var.enable_delivery || (var.provision_trial && var.provision_sender)
    error_message = "Delivery requires explicit trial and sender provisioning first."
  }
}
variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "An explicit 12-digit account is required."
  }
}
variable "deployment_name" {
  type = string
  validation {
    condition     = can(regex("^labbit-dr-[a-z0-9-]{1,28}$", var.deployment_name))
    error_message = "Use a dedicated labbit-dr- deployment name."
  }
}
variable "evidence_bucket_name" {
  type = string
  validation {
    condition     = can(regex("^labbit-osaka-dr-slack-[0-9]{12}-[a-z0-9-]{1,15}$", var.evidence_bucket_name)) && startswith(var.evidence_bucket_name, "labbit-osaka-dr-slack-${var.account_id}-")
    error_message = "Use a new trial-only labbit-osaka-dr-slack-ACCOUNT-suffix bucket."
  }
}
variable "evidence_prefix" {
  type = string
  validation {
    condition     = can(regex("^slack-trial/[A-Za-z0-9_-]{1,40}$", var.evidence_prefix))
    error_message = "Use a dedicated slack-trial/ID prefix without wildcards."
  }
}
variable "secret_name" {
  type = string
  validation {
    condition     = can(regex("^labbit/osaka/dr-precheck/[a-z0-9_-]{1,40}$", var.secret_name))
    error_message = "Use a new Osaka DR Secret name compatible with the sender."
  }
}
variable "lambda_zip_path" {
  type    = string
  default = null
}
variable "log_retention_days" {
  type    = number
  default = 30
  validation {
    condition     = contains([1, 3, 5, 7, 14, 30], var.log_retention_days)
    error_message = "Explicit trial log retention of 1,3,5,7,14 or30 days is required."
  }
  validation {
    condition     = !var.provision_trial || var.provision_sender || var.log_retention_days == 30
    error_message = "Retained Stage 2A evidence must keep the current 30-day log retention."
  }
}

locals {
  sender_enabled = var.provision_trial && var.provision_sender
  package        = local.sender_enabled ? jsondecode(file("${var.lambda_zip_path}.manifest.json")) : null
  name           = "${var.deployment_name}-sender"
}

resource "aws_s3_bucket" "trial" {
  count         = var.provision_trial ? 1 : 0
  bucket        = var.evidence_bucket_name
  force_destroy = false
  lifecycle { prevent_destroy = true }
}
resource "aws_s3_bucket_public_access_block" "trial" {
  count                   = var.provision_trial ? 1 : 0
  bucket                  = aws_s3_bucket.trial[0].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_ownership_controls" "trial" {
  count  = var.provision_trial ? 1 : 0
  bucket = aws_s3_bucket.trial[0].id
  rule { object_ownership = "BucketOwnerEnforced" }
}
resource "aws_s3_bucket_versioning" "trial" {
  count  = var.provision_trial ? 1 : 0
  bucket = aws_s3_bucket.trial[0].id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "trial" {
  count  = var.provision_trial ? 1 : 0
  bucket = aws_s3_bucket.trial[0].id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_policy" "trial" {
  count  = var.provision_trial ? 1 : 0
  bucket = aws_s3_bucket.trial[0].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Sid       = "RequireTLS", Effect = "Deny", Principal = "*", Action = "s3:*",
    Resource  = [aws_s3_bucket.trial[0].arn, "${aws_s3_bucket.trial[0].arn}/*"],
    Condition = { Bool = { "aws:SecureTransport" = "false" } }
  }] })
}
resource "aws_secretsmanager_secret" "trial" {
  count                   = var.provision_trial ? 1 : 0
  name                    = var.secret_name
  description             = "Standalone DR Slack trial; webhook_url populated outside Terraform"
  recovery_window_in_days = 30
  lifecycle { prevent_destroy = true }
}
resource "aws_cloudwatch_log_group" "trial" {
  count             = var.provision_trial ? 1 : 0
  name              = "/aws/lambda/${local.name}"
  retention_in_days = var.log_retention_days
}
resource "aws_iam_role" "sender" {
  count = local.sender_enabled ? 1 : 0
  name  = local.name
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole"
  }] })
}
resource "aws_iam_role_policy" "sender" {
  count = local.sender_enabled ? 1 : 0
  role  = aws_iam_role.sender[0].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["s3:GetObject"], Resource = [
      "${aws_s3_bucket.trial[0].arn}/${var.evidence_prefix}/*/manifest.json",
      "${aws_s3_bucket.trial[0].arn}/${var.evidence_prefix}/*/notifications/*/notice.json",
      "${aws_s3_bucket.trial[0].arn}/${var.evidence_prefix}/*/notifications/*/claim.json",
      "${aws_s3_bucket.trial[0].arn}/${var.evidence_prefix}/*/notifications/*/result.json"
    ] },
    { Effect = "Allow", Action = ["s3:PutObject"], Resource = [
      "${aws_s3_bucket.trial[0].arn}/${var.evidence_prefix}/*/notifications/*/claim.json",
      "${aws_s3_bucket.trial[0].arn}/${var.evidence_prefix}/*/notifications/*/result.json"
    ] },
    { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = [aws_secretsmanager_secret.trial[0].arn],
    Condition = { StringEquals = { "aws:RequestedRegion" = "ap-northeast-3" } } },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.trial[0].arn}:*" }
  ] })
}
resource "aws_lambda_function" "sender" {
  count                          = local.sender_enabled ? 1 : 0
  function_name                  = local.name
  role                           = aws_iam_role.sender[0].arn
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
      DR_EVIDENCE_BUCKET        = var.evidence_bucket_name, DR_EVIDENCE_PREFIX = var.evidence_prefix,
      DR_SLACK_DELIVERY_ENABLED = tostring(var.enable_delivery), DR_NOTIFY_ACCOUNT_ID = var.account_id,
      DR_SLACK_SETTINGS_JSON = jsonencode({ schema_version = "labbit.dr.slack-delivery.v1-proposal", transport = "SLACK_WEBHOOK",
      routes = { for route in ["info", "warning", "critical"] : route => aws_secretsmanager_secret.trial[0].arn }, timeout_seconds = 5 })
    }
  }
  depends_on = [aws_iam_role_policy.sender, aws_s3_bucket_policy.trial, aws_s3_bucket_public_access_block.trial,
  aws_s3_bucket_ownership_controls.trial, aws_s3_bucket_versioning.trial, aws_s3_bucket_server_side_encryption_configuration.trial]
  lifecycle {
    precondition {
      condition     = local.package.sdk_vendored == true && local.package.sha256 == filesha256(var.lambda_zip_path) && contains(keys(local.package.source_sha256), "dr_precheck/slack_delivery.py")
      error_message = "Use the current verified SDK ZIP with Slack sender and its manifest."
    }
  }
}
resource "aws_lambda_function_event_invoke_config" "sender" {
  count                        = local.sender_enabled ? 1 : 0
  function_name                = aws_lambda_function.sender[0].function_name
  maximum_event_age_in_seconds = 60
  maximum_retry_attempts       = 0
}

output "trial_resources" {
  value = var.provision_trial ? {
    lambda_name        = local.sender_enabled ? aws_lambda_function.sender[0].function_name : null
    sender_provisioned = local.sender_enabled
    secret_arn         = aws_secretsmanager_secret.trial[0].arn
    evidence_bucket    = aws_s3_bucket.trial[0].id
    evidence_prefix    = var.evidence_prefix
    delivery_enabled   = var.enable_delivery
  } : null
}
