mock_provider "aws" {
  mock_resource "aws_security_group" {
    override_during = plan
    defaults        = { id = "sg-33333333" }
  }
  mock_data "aws_security_group" {
    defaults = { vpc_id = "vpc-11111111" }
  }
}
variables {
  vpc_id                    = "vpc-11111111"
  normal_security_group_ids = ["sg-11111111"]
}
run "default_preserves_access" {
  command = plan
  assert {
    condition     = output.network_mode == "normal" && output.security_group_ids == tolist(["sg-11111111"]) && length(aws_security_group.quarantine) == 0 && length(data.aws_security_group.admin) == 0
    error_message = "Default must preserve existing access and perform no admin SG lookup."
  }
}
run "quarantine_replaces_not_appends" {
  command = plan
  variables {
    quarantine = {
      run_id                      = "dr-fixture-001"
      approval_reference          = "fixture-not-approved-for-execution"
      admin_security_group_ids    = ["sg-22222222"]
      workload_security_group_ids = ["sg-44444444"]
    }
  }
  assert {
    condition     = output.network_mode == "quarantined" && output.security_group_ids == tolist(["sg-33333333"]) && !contains(output.security_group_ids, "sg-11111111")
    error_message = "Quarantine must replace the entire normal attachment list."
  }
  assert {
    condition     = length(aws_security_group.quarantine[0].ingress) == 1 && alltrue([for r in aws_security_group.quarantine[0].ingress : r.from_port == 5432 && r.to_port == 5432 && r.protocol == "tcp" && r.security_groups == toset(["sg-22222222"]) && length(coalesce(r.cidr_blocks, [])) == 0 && length(coalesce(r.ipv6_cidr_blocks, [])) == 0 && !coalesce(r.self, false)])
    error_message = "Only dedicated admin SG may reach PostgreSQL; no CIDR/self access."
  }
}
run "reject_workload_admin_overlap" {
  command = plan
  variables {
    quarantine = { run_id = "dr-fixture-001", approval_reference = "fixture", admin_security_group_ids = ["sg-44444444"], workload_security_group_ids = ["sg-44444444"] }
  }
  expect_failures = [var.quarantine]
}
run "reject_normal_admin_reuse" {
  command = plan
  variables {
    quarantine = { run_id = "dr-fixture-001", approval_reference = "fixture", admin_security_group_ids = ["sg-11111111"], workload_security_group_ids = ["sg-44444444"] }
  }
  expect_failures = [var.quarantine]
}
run "reject_missing_approval" {
  command = plan
  variables {
    quarantine = { run_id = "dr-fixture-001", approval_reference = " ", admin_security_group_ids = ["sg-22222222"], workload_security_group_ids = ["sg-44444444"] }
  }
  expect_failures = [var.quarantine]
}
run "reject_empty_admin" {
  command = plan
  variables {
    quarantine = { run_id = "dr-fixture-001", approval_reference = "fixture", admin_security_group_ids = [], workload_security_group_ids = ["sg-44444444"] }
  }
  expect_failures = [var.quarantine]
}
run "reject_empty_workload_inventory" {
  command = plan
  variables {
    quarantine = { run_id = "dr-fixture-001", approval_reference = "fixture", admin_security_group_ids = ["sg-22222222"], workload_security_group_ids = [] }
  }
  expect_failures = [var.quarantine]
}
run "reject_bad_identifier" {
  command = plan
  variables {
    quarantine = { run_id = "dr-fixture-001", approval_reference = "fixture", admin_security_group_ids = ["sg-not-valid"], workload_security_group_ids = ["sg-44444444"] }
  }
  expect_failures = [var.quarantine]
}
run "reject_different_vpc" {
  command = plan
  variables {
    vpc_id     = "vpc-99999999"
    quarantine = { run_id = "dr-fixture-001", approval_reference = "fixture", admin_security_group_ids = ["sg-22222222"], workload_security_group_ids = ["sg-44444444"] }
  }
  expect_failures = [aws_security_group.quarantine]
}
