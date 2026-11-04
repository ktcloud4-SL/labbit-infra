terraform {
  required_version = "~> 1.15.0"
  required_providers { aws = { source = "hashicorp/aws", version = "~> 5.0" } }
  backend "s3" { key = "osaka/prerequisites/terraform.tfstate" }
}
provider "aws" {
  region              = "ap-northeast-3"
  allowed_account_ids = [var.account_id]
}
variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "Explicit approved account required."
  }
}
variable "bootstrap_trusted_principals" {
  type = set(string)
  validation {
    condition     = length(var.bootstrap_trusted_principals) > 0 && alltrue([for a in var.bootstrap_trusted_principals : can(regex("^arn:aws:iam::${var.account_id}:(user|role)/[A-Za-z0-9+=,.@_/-]+$", a))])
    error_message = "Trust explicit same-account stable IAM user/role principals only."
  }
}
variable "hostname" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9.-]*[a-z0-9])?\\.[a-z]{2,}$", var.hostname))
    error_message = "Supply the exact approved SaaS TLS hostname."
  }
}
variable "waf_mode" {
  description = "Seoul count baseline or explicitly approved enforcement. Neither implements Standby admission."
  type        = string
  default     = "count"
  validation {
    condition     = contains(["count", "block"], var.waf_mode)
    error_message = "Explicit WAF count/block decision required."
  }
}
variable "waf_enforcement_approval_reference" {
  description = "Review/approval reference required only when changing the initial Count baseline to managed-rule enforcement. Not an approval verifier."
  type        = string
  default     = ""
  validation {
    condition     = var.waf_mode != "block" || length(trimspace(var.waf_enforcement_approval_reference)) > 0
    error_message = "Keep initial Count mode; Block requires a separate approval reference."
  }
}
resource "aws_iam_role" "bootstrap" {
  name               = "labbit-osaka-bootstrap-admin"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { AWS = sort(tolist(var.bootstrap_trusted_principals)) }, Action = "sts:AssumeRole" }] })
}
resource "aws_iam_role_policy" "bootstrap" {
  role   = aws_iam_role.bootstrap.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = ["eks:DescribeCluster"], Resource = "arn:aws:eks:ap-northeast-3:${var.account_id}:cluster/labbit-osaka-cluster" }] })
}
resource "aws_kms_key" "regional" {
  for_each                = toset(["replica", "backend-secret"])
  description             = "Labbit Osaka ${each.key}; retain through DR/failback and explicit decommission"
  enable_key_rotation     = true
  deletion_window_in_days = 30
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Sid = "AccountDelegation", Effect = "Allow", Principal = { AWS = "arn:aws:iam::${var.account_id}:root" }, Action = "kms:*", Resource = "*" },
    { Sid = "StableAdministration", Effect = "Allow", Principal = { AWS = aws_iam_role.bootstrap.arn }, Action = "kms:*", Resource = "*" }
  ] })
  lifecycle { prevent_destroy = true }
}
resource "aws_kms_alias" "regional" {
  for_each      = aws_kms_key.regional
  name          = "alias/labbit-osaka-${each.key}"
  target_key_id = each.value.key_id
}
resource "aws_secretsmanager_secret" "backend" {
  name                    = "labbit/osaka/rds-dsn"
  description             = "Metadata only; DSN version securely supplied outside Terraform after replica endpoint is known"
  kms_key_id              = aws_kms_key.regional["backend-secret"].arn
  recovery_window_in_days = 30
  lifecycle { prevent_destroy = true }
}
resource "aws_acm_certificate" "entry" {
  domain_name       = var.hostname
  validation_method = "DNS"
  lifecycle { create_before_destroy = true }
}
resource "aws_wafv2_web_acl" "entry" {
  name  = "labbit-osaka-alb-waf"
  scope = "REGIONAL"
  default_action {
    allow {}
  }
  rule {
    name     = "AWSManagedRulesCommonRuleSet"
    priority = 1
    override_action {
      dynamic "count" {
        for_each = var.waf_mode == "count" ? [1] : []
        content {}
      }
      dynamic "none" {
        for_each = var.waf_mode == "block" ? [1] : []
        content {}
      }
    }
    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesCommonRuleSet"
        vendor_name = "AWS"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "labbit-osaka-common"
      sampled_requests_enabled   = false
    }
  }
  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "labbit-osaka-alb-waf"
    sampled_requests_enabled   = false
  }
}
output "delivery_handoff" {
  value = {
    account_id                     = var.account_id
    cluster_admin_role_arn         = aws_iam_role.bootstrap.arn
    replica_kms_key_arn            = aws_kms_key.regional["replica"].arn
    backend_secret_kms_key_arn     = aws_kms_key.regional["backend-secret"].arn
    backend_secret_arn             = aws_secretsmanager_secret.backend.arn
    certificate_arn                = aws_acm_certificate.entry.arn
    certificate_validation_records = aws_acm_certificate.entry.domain_validation_options
    waf_arn                        = aws_wafv2_web_acl.entry.arn
    secret_value_created           = false
    dns_managed                    = false
  }
}
