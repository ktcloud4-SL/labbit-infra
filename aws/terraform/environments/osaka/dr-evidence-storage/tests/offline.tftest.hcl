# All runs are mock-provider plans. No AWS credentials, backend or account APIs.
mock_provider "aws" {
  override_during = plan
  mock_resource "aws_s3_bucket" {
    defaults = { id = "labbit-osaka-dr-evidence-299311846289-offline" }
  }
}

# Synthetic trust targets/reference strings are not existing identities or approvals.
variables {
  evidence_bucket_name     = "labbit-osaka-dr-evidence-299311846289-offline"
  trial_id                 = "offline01"
  writer_principal_arns    = ["arn:aws:iam::299311846289:role/OFFLINE_FIXTURE_WRITER"]
  qa_reader_principal_arns = ["arn:aws:iam::299311846289:user/OFFLINE_FIXTURE_QA"]
  approval_references = {
    creation         = "OFFLINE_FIXTURE_NOT_APPROVAL"
    owner_acceptance = "OFFLINE_FIXTURE_NOT_TEAM_ACCEPTANCE"
    budget_retention = "OFFLINE_FIXTURE_NOT_PM_APPROVAL"
  }
}

run "default_creates_nothing_without_identity_or_approvals" {
  command = plan
  variables {
    evidence_bucket_name     = null
    trial_id                 = null
    writer_principal_arns    = []
    qa_reader_principal_arns = []
    approval_references      = null
  }
  assert {
    condition = alltrue([
      length(aws_s3_bucket.evidence) == 0,
      length(aws_s3_bucket_public_access_block.evidence) == 0,
      length(aws_s3_bucket_ownership_controls.evidence) == 0,
      length(aws_s3_bucket_versioning.evidence) == 0,
      length(aws_s3_bucket_server_side_encryption_configuration.evidence) == 0,
      length(aws_s3_bucket_policy.evidence) == 0,
      length(aws_iam_role.writer) == 0, length(aws_iam_role_policy.writer) == 0,
      length(aws_iam_role.qa_reader) == 0, length(aws_iam_role_policy.qa_reader) == 0,
      output.storage == null
    ])
    error_message = "Empty default inputs must create none of the ten proposed resources."
  }
}

run "explicit_opt_in_has_exact_ten_resources_and_protected_storage" {
  command = plan
  variables { provision_storage = true }
  assert {
    condition = alltrue([
      length(aws_s3_bucket.evidence) == 1,
      length(aws_s3_bucket_public_access_block.evidence) == 1,
      length(aws_s3_bucket_ownership_controls.evidence) == 1,
      length(aws_s3_bucket_versioning.evidence) == 1,
      length(aws_s3_bucket_server_side_encryption_configuration.evidence) == 1,
      length(aws_s3_bucket_policy.evidence) == 1,
      length(aws_iam_role.writer) == 1, length(aws_iam_role_policy.writer) == 1,
      length(aws_iam_role.qa_reader) == 1, length(aws_iam_role_policy.qa_reader) == 1
    ])
    error_message = "Explicit opt-in must plan the isolated six S3 plus four IAM resources only."
  }
  assert {
    condition = (
      !aws_s3_bucket.evidence[0].force_destroy &&
      aws_s3_bucket_versioning.evidence[0].versioning_configuration[0].status == "Enabled" &&
      one(aws_s3_bucket_server_side_encryption_configuration.evidence[0].rule).apply_server_side_encryption_by_default[0].sse_algorithm == "AES256" &&
      aws_s3_bucket_ownership_controls.evidence[0].rule[0].object_ownership == "BucketOwnerEnforced" &&
      aws_s3_bucket_public_access_block.evidence[0].block_public_acls &&
      aws_s3_bucket_public_access_block.evidence[0].block_public_policy &&
      aws_s3_bucket_public_access_block.evidence[0].ignore_public_acls &&
      aws_s3_bucket_public_access_block.evidence[0].restrict_public_buckets
    )
    error_message = "Evidence needs recoverable versions, AES256, owner enforcement and every public block."
  }
  assert {
    condition     = output.storage.prefix == "dr-precheck/storage-trial/offline01" && output.storage.region == "ap-northeast-3" && output.safety.execution_gate == "HOLD" && !output.safety.recovery_authorized && length(output.safety.remaining_not_verified) == 4 && !output.safety.automatic_expiration && !output.safety.hard_billing_cap
    error_message = "Storage provisioning cannot authorize DR, introduce automatic expiry or claim a hard budget cap."
  }
}

run "storage_denies_plain_http_and_both_unconditional_or_wrong_condition" {
  command = plan
  variables { provision_storage = true }
  assert {
    condition = (
      length(jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement) == 3 &&
      alltrue([for s in jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement : s.Effect == "Deny" && s.Principal == "*"]) &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[0].Action == "s3:*" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[0].Condition.Bool["aws:SecureTransport"] == "false" &&
      toset(jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[0].Resource) == toset(["arn:aws:s3:::labbit-osaka-dr-evidence-299311846289-offline", "arn:aws:s3:::labbit-osaka-dr-evidence-299311846289-offline/*"])
    )
    error_message = "Explicit bucket denies must cover every principal and non-TLS bucket/object access."
  }
  assert {
    condition = alltrue([for i in [1, 2] :
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[i].Action == "s3:PutObject" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[i].Resource == "arn:aws:s3:::labbit-osaka-dr-evidence-299311846289-offline/dr-precheck/storage-trial/offline01/*" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[i].Condition.Bool["s3:ObjectCreationOperation"] == "true"
      ]) && (
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[1].Condition.Null["s3:if-none-match"] == "true" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[2].Condition.Null["s3:if-none-match"] == "false" &&
      jsondecode(aws_s3_bucket_policy.evidence[0].policy).Statement[2].Condition.StringNotEquals["s3:if-none-match"] == "*" &&
      !strcontains(aws_s3_bucket_policy.evidence[0].policy, "s3:x-amz-server-side-encryption")
    )
    error_message = "Missing/wrong create-only conditions must be denied without requiring the producer's absent AES256 header."
  }
}

run "roles_separate_exact_trust_and_have_only_required_trial_actions" {
  command = plan
  variables { provision_storage = true }
  assert {
    condition = (
      jsondecode(aws_iam_role.writer[0].assume_role_policy).Statement[0].Principal.AWS == ["arn:aws:iam::299311846289:role/OFFLINE_FIXTURE_WRITER"] &&
      jsondecode(aws_iam_role.qa_reader[0].assume_role_policy).Statement[0].Principal.AWS == ["arn:aws:iam::299311846289:user/OFFLINE_FIXTURE_QA"] &&
      aws_iam_role.writer[0].name != aws_iam_role.qa_reader[0].name &&
      aws_iam_role.writer[0].max_session_duration == 3600 && aws_iam_role.qa_reader[0].max_session_duration == 3600
    )
    error_message = "Roles must have separate exact trust sets and bounded sessions."
  }
  assert {
    condition = (
      length(jsondecode(aws_iam_role_policy.writer[0].policy).Statement) == 2 &&
      toset(flatten([for s in jsondecode(aws_iam_role_policy.writer[0].policy).Statement : s.Action])) == toset(["s3:PutObject", "s3:GetObject"]) &&
      jsondecode(aws_iam_role_policy.writer[0].policy).Statement[0].Condition.StringEquals["s3:if-none-match"] == "*" &&
      jsondecode(aws_iam_role_policy.writer[0].policy).Statement[0].Condition.Bool["s3:ObjectCreationOperation"] == "true" &&
      alltrue([for s in jsondecode(aws_iam_role_policy.writer[0].policy).Statement : s.Effect == "Allow" && s.Resource == "arn:aws:s3:::labbit-osaka-dr-evidence-299311846289-offline/dr-precheck/storage-trial/offline01/*"]) &&
      length(jsondecode(aws_iam_role_policy.qa_reader[0].policy).Statement) == 1 &&
      toset(jsondecode(aws_iam_role_policy.qa_reader[0].policy).Statement[0].Action) == toset(["s3:GetObject", "s3:GetObjectVersion"]) &&
      jsondecode(aws_iam_role_policy.qa_reader[0].policy).Statement[0].Resource == "arn:aws:s3:::labbit-osaka-dr-evidence-299311846289-offline/dr-precheck/storage-trial/offline01/*"
    )
    error_message = "No delete, Secret/KMS, broad prefix, administrative or QA write actions may enter the roles."
  }
}

run "inventory_opt_in_lists_only_exact_trial_prefix" {
  command = plan
  variables {
    provision_storage   = true
    enable_qa_inventory = true
  }
  assert {
    condition = (
      length(jsondecode(aws_iam_role_policy.qa_reader[0].policy).Statement) == 2 &&
      jsondecode(aws_iam_role_policy.qa_reader[0].policy).Statement[1].Action == ["s3:ListBucketVersions"] &&
      jsondecode(aws_iam_role_policy.qa_reader[0].policy).Statement[1].Resource == "arn:aws:s3:::labbit-osaka-dr-evidence-299311846289-offline" &&
      jsondecode(aws_iam_role_policy.qa_reader[0].policy).Statement[1].Condition.StringEquals["s3:prefix"] == "dr-precheck/storage-trial/offline01/"
    )
    error_message = "Opt-in inventory must not list unrelated Trials or the whole bucket."
  }
}

run "creation_without_bucket_is_rejected" {
  command = plan
  variables {
    provision_storage    = true
    evidence_bucket_name = null
  }
  expect_failures = [var.evidence_bucket_name]
}
run "creation_without_trial_is_rejected" {
  command = plan
  variables {
    provision_storage = true
    trial_id          = null
  }
  expect_failures = [var.trial_id]
}
run "creation_without_writer_is_rejected" {
  command = plan
  variables {
    provision_storage     = true
    writer_principal_arns = []
  }
  expect_failures = [var.writer_principal_arns]
}
run "creation_without_qa_reader_is_rejected" {
  command = plan
  variables {
    provision_storage        = true
    qa_reader_principal_arns = []
  }
  expect_failures = [var.qa_reader_principal_arns]
}
run "creation_without_approval_references_is_rejected" {
  command = plan
  variables {
    provision_storage   = true
    approval_references = null
  }
  expect_failures = [var.approval_references]
}
run "foreign_account_is_rejected" {
  command = plan
  variables {
    account_id               = "111111111111"
    evidence_bucket_name     = "labbit-osaka-dr-evidence-111111111111"
    writer_principal_arns    = ["arn:aws:iam::111111111111:user/OFFLINE_WRITER"]
    qa_reader_principal_arns = ["arn:aws:iam::111111111111:user/OFFLINE_QA"]
  }
  expect_failures = [var.account_id]
}
run "slack_bucket_reuse_is_rejected" {
  command = plan
  variables { evidence_bucket_name = "labbit-osaka-dr-slack-299311846289-offline" }
  expect_failures = [var.evidence_bucket_name]
}
run "foreign_bucket_is_rejected" {
  command = plan
  variables { evidence_bucket_name = "labbit-osaka-dr-evidence-111111111111" }
  expect_failures = [var.evidence_bucket_name]
}
run "wildcard_trial_is_rejected" {
  command = plan
  variables { trial_id = "trial*" }
  expect_failures = [var.trial_id]
}
run "path_trial_is_rejected" {
  command = plan
  variables { trial_id = "trial/../other" }
  expect_failures = [var.trial_id]
}
run "overlong_trial_is_rejected" {
  command = plan
  variables { trial_id = "123456789012345678901234567890123" }
  expect_failures = [var.trial_id]
}
run "wildcard_trust_is_rejected" {
  command = plan
  variables { writer_principal_arns = ["arn:aws:iam::299311846289:role/*"] }
  expect_failures = [var.writer_principal_arns]
}
run "account_root_trust_is_rejected" {
  command = plan
  variables { writer_principal_arns = ["arn:aws:iam::299311846289:root"] }
  expect_failures = [var.writer_principal_arns]
}
run "foreign_principal_is_rejected" {
  command = plan
  variables { qa_reader_principal_arns = ["arn:aws:iam::111111111111:role/OFFLINE_QA"] }
  expect_failures = [var.qa_reader_principal_arns]
}
run "session_principal_is_rejected" {
  command = plan
  variables { writer_principal_arns = ["arn:aws:sts::299311846289:assumed-role/OFFLINE_WRITER/session"] }
  expect_failures = [var.writer_principal_arns]
}
run "overlapping_trust_is_rejected" {
  command = plan
  variables { qa_reader_principal_arns = ["arn:aws:iam::299311846289:role/OFFLINE_FIXTURE_WRITER"] }
  expect_failures = [var.qa_reader_principal_arns]
}
run "blank_approval_is_rejected" {
  command = plan
  variables {
    provision_storage = true
    approval_references = {
      creation = "OFFLINE_FIXTURE", owner_acceptance = " ", budget_retention = "OFFLINE_FIXTURE"
    }
  }
  expect_failures = [var.approval_references]
}
