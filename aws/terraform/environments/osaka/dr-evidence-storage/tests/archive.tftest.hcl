# Mock plans only. These fixtures are not real principals or approval records.
mock_provider "aws" {
  override_during = plan
}

variables {
  evidence_bucket_name     = "labbit-osaka-dr-evidence-299311846289-offline"
  trial_id                 = "synthetic01"
  writer_principal_arns    = ["arn:aws:iam::299311846289:role/OFFLINE_SYNTHETIC_WRITER"]
  qa_reader_principal_arns = ["arn:aws:iam::299311846289:user/OFFLINE_SYNTHETIC_QA"]
  approval_references = {
    creation = "OFFLINE_NOT_APPROVAL", owner_acceptance = "OFFLINE_NOT_APPROVAL", budget_retention = "OFFLINE_NOT_APPROVAL"
  }
  archive_id            = "slack-2a-offline"
  archive_collection_id = "collection01"
  archive_principals = {
    collector = ["arn:aws:iam::299311846289:user/OFFLINE_COLLECTOR"]
    writer    = ["arn:aws:iam::299311846289:user/OFFLINE_COLLECTOR"]
    qa_reader = ["arn:aws:iam::299311846289:user/OFFLINE_ARCHIVE_QA"]
  }
  archive_approval_references = {
    infrastructure = "OFFLINE_NOT_APPROVAL", read_collection = "OFFLINE_NOT_APPROVAL", upload = "OFFLINE_NOT_APPROVAL",
    qa_owner       = "OFFLINE_NOT_APPROVAL", budget_retention = "OFFLINE_NOT_APPROVAL"
  }
}

run "default_has_no_archive_roles_or_output" {
  command = plan
  variables {
    archive_id                  = null
    archive_collection_id       = null
    archive_principals          = null
    archive_approval_references = null
  }
  assert {
    condition     = length(aws_iam_role.archive) == 0 && length(aws_iam_role_policy.archive) == 0 && output.archive == null && output.storage == null
    error_message = "No opt-in must create no archive resources, even with default empty inputs."
  }
}

run "storage_only_keeps_previous_ten_and_three_bucket_statements" {
  command = plan
  variables {
    provision_storage = true
  }
  assert {
    condition = length(aws_iam_role.archive) == 0 && length(aws_iam_role_policy.archive) == 0 && output.archive == null && (
      length(jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement) == 3 && output.storage.prefix == "dr-precheck/storage-trial/synthetic01"
    )
    error_message = "Archive false must preserve the synthetic policy and existing resource behavior."
  }
}

run "archive_opt_in_adds_six_iam_objects_only" {
  command = plan
  variables {
    provision_storage = true
    enable_archive    = true
  }
  assert {
    condition = length(aws_iam_role.archive) == 3 && length(aws_iam_role_policy.archive) == 3 && (
      toset(keys(aws_iam_role.archive)) == toset(["collector", "writer", "qa_reader"]) &&
      output.archive.prefix == "cloudwatch-archive/slack-2a-offline/collection01" && output.archive.region == "ap-northeast-3" &&
      output.archive.execution_gate == "HOLD" && !output.archive.recovery_authorized && !output.archive.collection_executed && !output.archive.upload_executed &&
      length(output.safety.remaining_not_verified) == 4 && output.storage.prefix == "dr-precheck/storage-trial/synthetic01"
    )
    error_message = "Archive only adds three separate role/policy pairs; storage creation cannot imply execution."
  }
}

run "archive_bucket_requires_create_condition_on_exact_separate_prefix" {
  command = plan
  variables {
    provision_storage = true
    enable_archive    = true
  }
  assert {
    condition = length(jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement) == 5 && alltrue([
      for i in [3, 4] : jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[i].Effect == "Deny" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[i].Principal == "*" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[i].Action == "s3:PutObject" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[i].Resource == "arn:aws:s3:::labbit-osaka-dr-evidence-299311846289-offline/cloudwatch-archive/slack-2a-offline/collection01/*" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[i].Condition.Bool["s3:ObjectCreationOperation"] == "true"
      ]) && (
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[3].Condition.Null["s3:if-none-match"] == "true" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[4].Condition.StringNotEquals["s3:if-none-match"] == "*"
    )
    error_message = "Missing and wrong create conditions must be denied for the exact Archive path, separately from synthetic writes."
  }
}

run "collector_reads_only_fixed_log_group_and_no_retention_or_s3" {
  command = plan
  variables {
    provision_storage = true
    enable_archive    = true
  }
  assert {
    condition = (
      jsondecode(aws_iam_role_policy.archive["collector"].policy).Statement[0].Action == ["logs:DescribeLogStreams"] &&
      jsondecode(aws_iam_role_policy.archive["collector"].policy).Statement[0].Resource == "arn:aws:logs:ap-northeast-3:299311846289:log-group:/aws/lambda/labbit-dr-slack-trial-sender" &&
      jsondecode(aws_iam_role_policy.archive["collector"].policy).Statement[1].Action == ["logs:GetLogEvents"] &&
      jsondecode(aws_iam_role_policy.archive["collector"].policy).Statement[1].Resource == "arn:aws:logs:ap-northeast-3:299311846289:log-group:/aws/lambda/labbit-dr-slack-trial-sender:log-stream:*" &&
      toset(jsondecode(aws_iam_role_policy.archive["collector"].policy).Statement[2].NotAction) == toset(["logs:DescribeLogStreams", "logs:GetLogEvents", "sts:GetCallerIdentity"]) &&
      jsondecode(aws_iam_role_policy.archive["collector"].policy).Statement[3].Action == "logs:*"
    )
    error_message = "Collector must exclude S3, Secret, Unmask, log writes and retention changes."
  }
}

run "writer_condition_readback_and_explicit_denies" {
  command = plan
  variables {
    provision_storage = true
    enable_archive    = true
  }
  assert {
    condition = (
      jsondecode(aws_iam_role_policy.archive["writer"].policy).Statement[0].Action == ["s3:PutObject"] &&
      jsondecode(aws_iam_role_policy.archive["writer"].policy).Statement[0].Condition.StringEquals["s3:if-none-match"] == "*" &&
      toset(jsondecode(aws_iam_role_policy.archive["writer"].policy).Statement[1].Action) == toset(["s3:GetObject", "s3:GetObjectVersion"]) &&
      jsondecode(aws_iam_role_policy.archive["writer"].policy).Statement[2].Effect == "Deny" &&
      jsondecode(aws_iam_role_policy.archive["writer"].policy).Statement[2].Resource == "*" &&
      toset(jsondecode(aws_iam_role_policy.archive["writer"].policy).Statement[2].NotAction) == toset(["s3:PutObject", "s3:GetObject", "s3:GetObjectVersion", "sts:GetCallerIdentity"]) &&
      jsondecode(aws_iam_role_policy.archive["writer"].policy).Statement[3].Effect == "Deny" &&
      jsondecode(aws_iam_role_policy.archive["writer"].policy).Statement[3].Action == "s3:*" &&
      jsondecode(aws_iam_role_policy.archive["writer"].policy).Statement[3].NotResource == ["arn:aws:s3:::labbit-osaka-dr-evidence-299311846289-offline/cloudwatch-archive/slack-2a-offline/collection01/*"]
    )
    error_message = "Writer needs create-only/readback plus explicit delete/admin and other-prefix denial, including synthetic prefixes."
  }
}

run "qa_reads_pinned_versions_only_and_cannot_write_or_read_current" {
  command = plan
  variables {
    provision_storage = true
    enable_archive    = true
  }
  assert {
    condition = (
      length(jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement) == 3 &&
      jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement[0].Action == ["s3:GetObjectVersion"] &&
      toset(jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement[1].NotAction) == toset(["s3:GetObjectVersion", "sts:GetCallerIdentity"]) &&
      jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement[1].Effect == "Deny" &&
      jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement[2].NotResource == ["arn:aws:s3:::labbit-osaka-dr-evidence-299311846289-offline/cloudwatch-archive/slack-2a-offline/collection01/*"]
    )
    error_message = "QA requires explicit VersionId; no current GetObject, writes, deletes, broad listing or synthetic access."
  }
}

run "qa_inventory_opt_in_requires_exact_prefix_even_under_extra_allow" {
  command = plan
  variables {
    provision_storage           = true
    enable_archive              = true
    enable_archive_qa_inventory = true
  }
  assert {
    condition = (
      length(jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement) == 5 &&
      jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement[1].Action == ["s3:ListBucketVersions"] &&
      jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement[1].Condition.StringEquals["s3:prefix"] == "cloudwatch-archive/slack-2a-offline/collection01/" &&
      jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement[4].Effect == "Deny" &&
      jsondecode(aws_iam_role_policy.archive["qa_reader"].policy).Statement[4].Condition.StringNotEqualsIfExists["s3:prefix"] == "cloudwatch-archive/slack-2a-offline/collection01/"
    )
    error_message = "Optional inventory must explicitly deny a missing, other or broad prefix."
  }
}

run "trust_is_exact_and_qa_is_separate_but_executor_can_use_two_roles" {
  command = plan
  variables {
    provision_storage = true
    enable_archive    = true
  }
  assert {
    condition = alltrue([for key, role in aws_iam_role.archive :
      toset(jsondecode(role.assume_role_policy).Statement[0].Principal.AWS) == var.archive_principals[key] &&
      role.max_session_duration == 3600 && startswith(role.name, "labbit-dr-archive-collection01-")
    ]) && aws_iam_role.archive["writer"].name != aws_iam_role.writer[0].name
    error_message = "Exact trust and separate archive roles must not expand the Slack or synthetic role."
  }
}

run "archive_without_storage_is_rejected" {
  command = plan
  variables {
    enable_archive = true
  }
  expect_failures = [var.enable_archive]
}
run "missing_source_is_rejected" {
  command = plan
  variables {
    provision_storage = true
    enable_archive    = true
    archive_id        = null
  }
  expect_failures = [var.archive_id]
}
run "missing_collection_is_rejected" {
  command = plan
  variables {
    provision_storage     = true
    enable_archive        = true
    archive_collection_id = null
  }
  expect_failures = [var.archive_collection_id]
}
run "path_or_wildcard_source_is_rejected" {
  command = plan
  variables {
    archive_id = "../other/*"
  }
  expect_failures = [var.archive_id]
}
run "missing_principals_is_rejected" {
  command = plan
  variables {
    provision_storage  = true
    enable_archive     = true
    archive_principals = null
  }
  expect_failures = [var.archive_principals]
}
run "missing_archive_references_is_rejected" {
  command = plan
  variables {
    provision_storage           = true
    enable_archive              = true
    archive_approval_references = null
  }
  expect_failures = [var.archive_approval_references]
}
run "blank_archive_reference_is_rejected" {
  command = plan
  variables {
    archive_approval_references = {
      infrastructure = "fixture", read_collection = " ", upload = "fixture", qa_owner = "fixture", budget_retention = "fixture"
    }
  }
  expect_failures = [var.archive_approval_references]
}
run "overlapping_qa_executor_is_rejected" {
  command = plan
  variables {
    archive_principals = {
      collector = ["arn:aws:iam::299311846289:user/SAME"], writer = ["arn:aws:iam::299311846289:user/WRITER"], qa_reader = ["arn:aws:iam::299311846289:user/SAME"]
    }
  }
  expect_failures = [var.archive_principals]
}
run "wildcard_trust_is_rejected" {
  command = plan
  variables {
    archive_principals = {
      collector = ["arn:aws:iam::299311846289:role/*"], writer = ["arn:aws:iam::299311846289:user/WRITER"], qa_reader = ["arn:aws:iam::299311846289:user/QA"]
    }
  }
  expect_failures = [var.archive_principals]
}
run "foreign_trust_is_rejected" {
  command = plan
  variables {
    archive_principals = {
      collector = ["arn:aws:iam::111111111111:user/READER"], writer = ["arn:aws:iam::299311846289:user/WRITER"], qa_reader = ["arn:aws:iam::299311846289:user/QA"]
    }
  }
  expect_failures = [var.archive_principals]
}
run "slack_sender_trust_is_rejected" {
  command = plan
  variables {
    archive_principals = {
      collector = ["arn:aws:iam::299311846289:role/labbit-dr-slack-trial-sender"], writer = ["arn:aws:iam::299311846289:user/WRITER"], qa_reader = ["arn:aws:iam::299311846289:user/QA"]
    }
  }
  expect_failures = [var.archive_principals]
}
