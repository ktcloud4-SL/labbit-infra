mock_provider "aws" {}
variables {
  account_id                   = "111111111111"
  bootstrap_trusted_principals = ["arn:aws:iam::111111111111:user/fixture"]
  hostname                     = "dr.fixture.example.com"
}
run "metadata_only" {
  command = plan
  assert {
    condition     = jsondecode(aws_iam_role.bootstrap.assume_role_policy).Statement[0].Principal.AWS == ["arn:aws:iam::111111111111:user/fixture"] && aws_secretsmanager_secret.backend.recovery_window_in_days == 30 && aws_kms_key.regional["replica"].enable_key_rotation
    error_message = "Explicit trust, recoverable secret metadata and KMS rotation required."
  }
  assert {
    condition     = length(one(aws_wafv2_web_acl.entry.rule).override_action[0].count) == 1 && aws_acm_certificate.entry.validation_method == "DNS"
    error_message = "Preserve explicit count baseline and expose DNS validation without owning records."
  }
}
run "reject_foreign_trust" {
  command = plan
  variables { bootstrap_trusted_principals = ["arn:aws:iam::222222222222:user/fixture"] }
  expect_failures = [var.bootstrap_trusted_principals]
}
run "reject_sts_trust" {
  command = plan
  variables { bootstrap_trusted_principals = ["arn:aws:sts::111111111111:assumed-role/fixture/session"] }
  expect_failures = [var.bootstrap_trusted_principals]
}
run "explicit_block" {
  command = plan
  variables {
    waf_mode                           = "block"
    waf_enforcement_approval_reference = "fixture-security-review-not-real-approval"
  }
  assert {
    condition     = length(one(aws_wafv2_web_acl.entry.rule).override_action[0].none) == 1
    error_message = "Block must use managed rule actions, not count override."
  }
}
run "reject_unapproved_block" {
  command = plan
  variables { waf_mode = "block" }
  expect_failures = [var.waf_enforcement_approval_reference]
}
run "count_without_enforcement_approval" {
  command = plan
  assert {
    condition     = length(one(aws_wafv2_web_acl.entry.rule).override_action[0].count) == 1 && length(one(aws_wafv2_web_acl.entry.rule).override_action[0].none) == 0
    error_message = "Initial WAF baseline must remain nonblocking Count."
  }
}
