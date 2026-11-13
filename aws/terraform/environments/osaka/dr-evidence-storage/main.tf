# Standalone 2B storage. No data sources, uploads, invocations or cleanup jobs.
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
  default_tags { tags = { Jira = "LBT-60", Purpose = "dr-evidence-storage" } }
}

locals {
  # Valid placeholders keep validation diagnostics useful; never authorize creation.
  bucket_name = var.evidence_bucket_name != null ? var.evidence_bucket_name : "labbit-osaka-dr-evidence-${var.account_id}-unconfigured"
  trial_id    = var.trial_id != null ? var.trial_id : "UNCONFIGURED"
  prefix      = "dr-precheck/storage-trial/${local.trial_id}"
  bucket_arn  = "arn:aws:s3:::${local.bucket_name}"
  objects_arn = "${local.bucket_arn}/${local.prefix}/*"
}

resource "aws_s3_bucket" "evidence" {
  count         = var.provision_storage ? 1 : 0
  bucket        = local.bucket_name
  force_destroy = false
  tags          = { RetentionPolicy = "manual-30d-qa-hold" }
  lifecycle { prevent_destroy = true }
}

resource "aws_s3_bucket_public_access_block" "evidence" {
  count                   = var.provision_storage ? 1 : 0
  bucket                  = aws_s3_bucket.evidence[0].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
  lifecycle { prevent_destroy = true }
}

resource "aws_s3_bucket_ownership_controls" "evidence" {
  count  = var.provision_storage ? 1 : 0
  bucket = aws_s3_bucket.evidence[0].id
  rule { object_ownership = "BucketOwnerEnforced" }
  lifecycle { prevent_destroy = true }
}

resource "aws_s3_bucket_versioning" "evidence" {
  count  = var.provision_storage ? 1 : 0
  bucket = aws_s3_bucket.evidence[0].id
  versioning_configuration { status = "Enabled" }
  lifecycle { prevent_destroy = true }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "evidence" {
  count  = var.provision_storage ? 1 : 0
  bucket = aws_s3_bucket.evidence[0].id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
  lifecycle { prevent_destroy = true }
}

resource "aws_s3_bucket_policy" "evidence" {
  count  = var.provision_storage ? 1 : 0
  bucket = aws_s3_bucket.evidence[0].id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat([
    {
      Sid       = "DenyInsecureTransport", Effect = "Deny", Principal = "*", Action = "s3:*",
      Resource  = [local.bucket_arn, "${local.bucket_arn}/*"],
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    },
    {
      Sid      = "DenyMissingCreateCondition", Effect = "Deny", Principal = "*", Action = "s3:PutObject",
      Resource = local.objects_arn,
      Condition = {
        Null = { "s3:if-none-match" = "true" },
        Bool = { "s3:ObjectCreationOperation" = "true" }
      }
    },
    {
      Sid      = "DenyNonCreateOnlyCondition", Effect = "Deny", Principal = "*", Action = "s3:PutObject",
      Resource = local.objects_arn,
      Condition = {
        Null            = { "s3:if-none-match" = "false" },
        StringNotEquals = { "s3:if-none-match" = "*" },
        Bool            = { "s3:ObjectCreationOperation" = "true" }
      }
    }
  ], local.archive_bucket_denies) })
  depends_on = [aws_s3_bucket_public_access_block.evidence, aws_s3_bucket_ownership_controls.evidence, aws_s3_bucket_versioning.evidence, aws_s3_bucket_server_side_encryption_configuration.evidence]
  lifecycle { prevent_destroy = true }
}

resource "aws_iam_role" "writer" {
  count                = var.provision_storage ? 1 : 0
  name                 = "labbit-dr-evidence-${local.trial_id}-writer"
  max_session_duration = 3600
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Action = "sts:AssumeRole", Principal = { AWS = sort(tolist(var.writer_principal_arns)) }
  }] })
}

resource "aws_iam_role_policy" "writer" {
  count = var.provision_storage ? 1 : 0
  name  = "trial-create-and-readback"
  role  = aws_iam_role.writer[0].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    {
      Sid = "CreateOnly", Effect = "Allow", Action = ["s3:PutObject"], Resource = local.objects_arn,
      Condition = {
        StringEquals = { "s3:if-none-match" = "*" },
        Bool         = { "s3:ObjectCreationOperation" = "true" }
      }
    },
    { Sid = "Readback", Effect = "Allow", Action = ["s3:GetObject"], Resource = local.objects_arn }
  ] })
  # Do not expose the writer before all bucket protection resources are ready.
  depends_on = [aws_s3_bucket_policy.evidence]
}

resource "aws_iam_role" "qa_reader" {
  count                = var.provision_storage ? 1 : 0
  name                 = "labbit-dr-evidence-${local.trial_id}-qa-reader"
  max_session_duration = 3600
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Action = "sts:AssumeRole", Principal = { AWS = sort(tolist(var.qa_reader_principal_arns)) }
  }] })
}

resource "aws_iam_role_policy" "qa_reader" {
  count = var.provision_storage ? 1 : 0
  name  = "trial-read-and-verify"
  role  = aws_iam_role.qa_reader[0].id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat([
    { Sid = "ReadEvidenceVersions", Effect = "Allow", Action = ["s3:GetObject", "s3:GetObjectVersion"], Resource = local.objects_arn }
    ], var.enable_qa_inventory ? [{
      Sid       = "ListExactTrialVersions", Effect = "Allow", Action = ["s3:ListBucketVersions"], Resource = local.bucket_arn,
      Condition = { StringEquals = { "s3:prefix" = "${local.prefix}/" } }
  }] : []) })
  depends_on = [aws_s3_bucket_policy.evidence]
}
