# Archive roles never reuse the Slack sender or the synthetic storage test roles.
# No log-group/retention resources, data sources, provisioners, credentials or uploads.
locals {
  archive_source     = var.archive_id != null ? var.archive_id : "UNCONFIGURED"
  archive_collection = var.archive_collection_id != null ? var.archive_collection_id : "UNCONFIGURED"
  archive_prefix     = "cloudwatch-archive/${local.archive_source}/${local.archive_collection}"
  archive_objects    = "${local.bucket_arn}/${local.archive_prefix}/*"
  archive_log_group  = "arn:aws:logs:ap-northeast-3:${var.account_id}:log-group:/aws/lambda/labbit-dr-slack-trial-sender"
  archive_log_stream = "${local.archive_log_group}:log-stream:*"
  archive_trust = var.archive_principals != null ? var.archive_principals : {
    collector = toset([]), writer = toset([]), qa_reader = toset([])
  }
  archive_actions = {
    collector = ["logs:DescribeLogStreams", "logs:GetLogEvents"]
    writer    = ["s3:PutObject", "s3:GetObject", "s3:GetObjectVersion"]
    qa_reader = concat(["s3:GetObjectVersion"], var.enable_archive_qa_inventory ? ["s3:ListBucketVersions"] : [])
  }
  archive_scope = {
    collector = [local.archive_log_group, local.archive_log_stream]
    writer    = [local.archive_objects]
    qa_reader = concat([local.archive_objects], var.enable_archive_qa_inventory ? [local.bucket_arn] : [])
  }
  archive_allows = {
    collector = [
      { Sid = "ListExactGroupStreams", Effect = "Allow", Action = ["logs:DescribeLogStreams"], Resource = local.archive_log_group },
      { Sid = "ReadExactGroupEvents", Effect = "Allow", Action = ["logs:GetLogEvents"], Resource = local.archive_log_stream }
    ]
    writer = [
      {
        Sid       = "CreateArchiveOnly", Effect = "Allow", Action = ["s3:PutObject"], Resource = local.archive_objects,
        Condition = { StringEquals = { "s3:if-none-match" = "*" }, Bool = { "s3:ObjectCreationOperation" = "true" } }
      },
      { Sid = "ReadArchiveBack", Effect = "Allow", Action = ["s3:GetObject", "s3:GetObjectVersion"], Resource = local.archive_objects }
    ]
    qa_reader = concat([
      { Sid = "ReadPinnedArchiveVersion", Effect = "Allow", Action = ["s3:GetObjectVersion"], Resource = local.archive_objects }
      ], var.enable_archive_qa_inventory ? [
      {
        Sid       = "InventoryExactArchive", Effect = "Allow", Action = ["s3:ListBucketVersions"], Resource = local.bucket_arn,
        Condition = { StringEquals = { "s3:prefix" = "${local.archive_prefix}/" } }
      }
    ] : [])
  }
  archive_bucket_denies = var.enable_archive ? [
    {
      Sid       = "DenyArchiveMissingCreateCondition", Effect = "Deny", Principal = "*", Action = "s3:PutObject", Resource = local.archive_objects,
      Condition = { Null = { "s3:if-none-match" = "true" }, Bool = { "s3:ObjectCreationOperation" = "true" } }
    },
    {
      Sid       = "DenyArchiveWrongCreateCondition", Effect = "Deny", Principal = "*", Action = "s3:PutObject", Resource = local.archive_objects,
      Condition = { Null = { "s3:if-none-match" = "false" }, StringNotEquals = { "s3:if-none-match" = "*" }, Bool = { "s3:ObjectCreationOperation" = "true" } }
    }
  ] : []
}

resource "aws_iam_role" "archive" {
  for_each             = var.enable_archive ? toset(["collector", "writer", "qa_reader"]) : toset([])
  name                 = "labbit-dr-archive-${local.archive_collection}-${each.key}"
  max_session_duration = 3600
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Action = "sts:AssumeRole", Principal = { AWS = sort(tolist(local.archive_trust[each.key])) }
  }] })
}

resource "aws_iam_role_policy" "archive" {
  for_each = aws_iam_role.archive
  name     = "archive-${each.key}-scope"
  role     = each.value.id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(local.archive_allows[each.key], [
    # Explicit Denies still apply if an extra Allow is accidentally attached later.
    # Administrators able to change/remove these policies remain outside this guard.
    {
      Sid       = "DenyUnexpectedActions", Effect = "Deny", Resource = "*",
      NotAction = concat(local.archive_actions[each.key], ["sts:GetCallerIdentity"])
    },
    {
      Sid         = "DenyOutsideArchiveScope", Effect = "Deny", Action = each.key == "collector" ? "logs:*" : "s3:*",
      NotResource = local.archive_scope[each.key]
    }
    ], each.key == "qa_reader" && var.enable_archive_qa_inventory ? [{
      Sid       = "DenyOtherInventoryPrefix", Effect = "Deny", Action = ["s3:ListBucketVersions"], Resource = local.bucket_arn,
      Condition = { StringNotEqualsIfExists = { "s3:prefix" = "${local.archive_prefix}/" } }
  }] : []) })
  depends_on = [aws_s3_bucket_policy.evidence]
}

output "archive" {
  value = var.enable_archive ? {
    bucket              = aws_s3_bucket.evidence[0].bucket
    region              = "ap-northeast-3"
    source_id           = var.archive_id
    collection_id       = var.archive_collection_id
    prefix              = local.archive_prefix
    roles               = { for key, role in aws_iam_role.archive : key => role.arn }
    log_group_arn       = local.archive_log_group
    execution_gate      = "HOLD"
    collection_executed = false
    upload_executed     = false
    recovery_authorized = false
  } : null
}
