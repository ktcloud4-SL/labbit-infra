terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
  backend "s3" {}
  # Separate state/backend must be chosen at init; do not reuse EKS/RDS state.
}

provider "aws" {
  region              = "ap-northeast-3"
  allowed_account_ids = [var.account_id]
  default_tags { tags = { Jira = "LBT-60", Purpose = "read-only-dr-preflight" } }
}

variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "An explicit target account is required."
  }
}
variable "deployment_name" {
  type = string
  validation {
    condition     = can(regex("^labbit-dr-[a-z0-9-]{1,28}$", var.deployment_name))
    error_message = "Use a dedicated labbit-dr- name, at most 38 characters."
  }
}
variable "evidence_bucket" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.evidence_bucket))
    error_message = "Supply an existing dedicated Evidence bucket."
  }
}
variable "evidence_prefix" {
  type = string
  validation {
    condition     = can(regex("^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*$", var.evidence_prefix))
    error_message = "Use a dedicated prefix with no leading/trailing slash or traversal."
  }
}
variable "evidence_kms_key_arn" {
  type     = string
  default  = null
  nullable = true
  validation {
    condition     = var.evidence_kms_key_arn == null ? true : can(regex("^arn:aws:kms:ap-northeast-3:[0-9]{12}:key/[a-zA-Z0-9-]+$", var.evidence_kms_key_arn))
    error_message = "Supply the Evidence key ARN, or null for bucket SSE-S3."
  }
}
variable "db_instance_id" {
  type = string
  validation {
    condition     = can(regex("^[A-Za-z][A-Za-z0-9-]{0,62}$", var.db_instance_id))
    error_message = "Supply the exact Osaka DB identifier."
  }
}
variable "eks_cluster_name" {
  type = string
  validation {
    condition     = can(regex("^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$", var.eks_cluster_name))
    error_message = "Supply the exact Osaka EKS cluster."
  }
}
variable "lambda_zip_path" { type = string }
variable "log_retention_days" {
  type = number
  validation {
    condition     = contains([1, 3, 5, 7, 14, 30, 60, 90], var.log_retention_days)
    error_message = "Explicit CloudWatch log retention is required."
  }
}

locals {
  root        = abspath("${path.module}/../../../../..")
  package     = jsondecode(file("${var.lambda_zip_path}.manifest.json"))
  machine_arn = "arn:aws:states:ap-northeast-3:${var.account_id}:stateMachine:${var.deployment_name}"
  tasks = {
    begin    = { handler = "begin_handler", timeout = 45 }
    check    = { handler = "check_handler", timeout = 150 }
    finalize = { handler = "finalize_handler", timeout = 75 }
    hold     = { handler = "hold_handler", timeout = 45 }
  }
  s3_statement = {
    Effect   = "Allow", Action = ["s3:GetObject", "s3:PutObject"],
    Resource = "arn:aws:s3:::${var.evidence_bucket}/${var.evidence_prefix}/*"
  }
  s3_list_statement = {
    Effect    = "Allow", Action = ["s3:ListBucket"],
    Resource  = "arn:aws:s3:::${var.evidence_bucket}",
    Condition = { StringLike = { "s3:prefix" = ["${var.evidence_prefix}/*"] } }
  }
  s3_statements = [local.s3_statement, local.s3_list_statement]
  kms_statements = var.evidence_kms_key_arn == null ? [] : [{
    Effect    = "Allow", Action = ["kms:Decrypt", "kms:GenerateDataKey"], Resource = var.evidence_kms_key_arn,
    Condition = { StringEquals = { "kms:ViaService" = "s3.ap-northeast-3.amazonaws.com" } }
  }]
}

data "aws_s3_bucket" "evidence" { bucket = var.evidence_bucket }

resource "aws_cloudwatch_log_group" "task" {
  for_each          = local.tasks
  name              = "/aws/lambda/${var.deployment_name}-${each.key}"
  retention_in_days = var.log_retention_days
}

resource "aws_iam_role" "task" {
  for_each = local.tasks
  name     = "${var.deployment_name}-${each.key}"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole"
  }] })
}
resource "aws_iam_role_policy" "task" {
  for_each = local.tasks
  role     = aws_iam_role.task[each.key].id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(
    local.s3_statements,
    [{ Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"],
    Resource = "${aws_cloudwatch_log_group.task[each.key].arn}:*" }],
    local.kms_statements
  ) })
}
resource "aws_iam_role_policy" "check_reads" {
  role = aws_iam_role.task["check"].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["rds:DescribeDBInstances"],
    Resource = "arn:aws:rds:ap-northeast-3:${var.account_id}:db:${var.db_instance_id}" },
    { Effect = "Allow", Action = ["eks:DescribeCluster"],
    Resource = "arn:aws:eks:ap-northeast-3:${var.account_id}:cluster/${var.eks_cluster_name}" },
    { Effect = "Allow", Action = ["cloudwatch:GetMetricStatistics"], Resource = "*",
    Condition = { StringEquals = { "aws:RequestedRegion" = "ap-northeast-3" } } }
  ] })
}

resource "aws_lambda_function" "task" {
  for_each                       = local.tasks
  function_name                  = "${var.deployment_name}-${each.key}"
  role                           = aws_iam_role.task[each.key].arn
  runtime                        = "python3.12"
  architectures                  = ["x86_64"]
  handler                        = "dr_precheck.handlers.${each.value.handler}"
  filename                       = var.lambda_zip_path
  source_code_hash               = filebase64sha256(var.lambda_zip_path)
  memory_size                    = 256
  timeout                        = each.value.timeout
  reserved_concurrent_executions = 1
  environment {
    variables = { DR_EVIDENCE_BUCKET = var.evidence_bucket, DR_EVIDENCE_PREFIX = var.evidence_prefix }
  }
  depends_on = [aws_iam_role_policy.task, aws_iam_role_policy.check_reads]
  lifecycle {
    precondition {
      condition     = local.package.sdk_vendored == true && local.package.sha256 == filesha256(var.lambda_zip_path) && local.package.sdk_versions.boto3 == "1.43.127" && local.package.sdk_versions.botocore == "1.43.127"
      error_message = "Use a verified SDK-vendored ZIP and its builder manifest."
    }
    precondition {
      condition     = data.aws_s3_bucket.evidence.region == "ap-northeast-3"
      error_message = "Evidence bucket must be in Osaka, independently accessible from Seoul."
    }
  }
}

resource "aws_iam_role" "machine" {
  name = "${var.deployment_name}-machine"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect    = "Allow", Principal = { Service = "states.amazonaws.com" }, Action = "sts:AssumeRole",
    Condition = { StringEquals = { "aws:SourceAccount" = var.account_id }, ArnEquals = { "aws:SourceArn" = local.machine_arn } }
  }] })
}
resource "aws_iam_role_policy" "machine" {
  role = aws_iam_role.machine.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Action = ["lambda:InvokeFunction"], Resource = [for task in aws_lambda_function.task : task.arn]
  }] })
}
resource "aws_sfn_state_machine" "precheck" {
  name     = var.deployment_name
  role_arn = aws_iam_role.machine.arn
  type     = "STANDARD"
  definition = templatefile("${local.root}/runbooks/automation/dr-precheck.asl.json", {
    BeginRunArn    = aws_lambda_function.task["begin"].arn, CheckAndRecordArn = aws_lambda_function.task["check"].arn,
    FinalizeRunArn = aws_lambda_function.task["finalize"].arn, RecordHoldArn = aws_lambda_function.task["hold"].arn
  })
  depends_on = [aws_iam_role_policy.machine]
}

output "state_machine_arn" { value = aws_sfn_state_machine.precheck.arn }
output "lambda_arns" { value = { for key, value in aws_lambda_function.task : key => value.arn } }
