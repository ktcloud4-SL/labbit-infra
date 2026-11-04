mock_provider "aws" {
  mock_data "aws_partition" { defaults = { partition = "aws", dns_suffix = "amazonaws.com" } }
  mock_data "aws_region" { defaults = { name = "ap-northeast-2" } }
  mock_data "aws_caller_identity" { defaults = { account_id = "299311846289" } }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
}
mock_provider "random" {}

override_data {
  target = data.terraform_remote_state.network
  values = { outputs = { vpc_id = "vpc-11111111", database_subnet_group_name = "fixture-database" } }
}
override_data {
  target = data.terraform_remote_state.cluster
  values = { outputs = { node_security_group_id = "sg-44444444" } }
}
override_data {
  target = data.aws_security_group.source_nodes
  values = { id = "sg-44444444", vpc_id = "vpc-11111111" }
}
override_resource {
  target          = aws_security_group.rds_management
  override_during = plan
  values          = { id = "sg-22222222" }
}

run "existing_defaults_preserved" {
  command = plan
  assert {
    condition     = output.source_handoff == null
    error_message = "Default non-DR execution must not label existing data as synthetic."
  }
}

run "reviewed_synthetic_candidate" {
  command = plan
  override_resource {
    target          = module.rds.module.db.module.db_instance.random_id.snapshot_identifier[0]
    override_during = plan
    values          = { hex = "aabbccdd" }
  }
  variables {
    source_dr_enabled            = true
    source_engine_version        = "16.15"
    source_storage_type          = "gp3"
    source_backup_retention_days = 7
    source_final_snapshot_prefix = "labbit-seoul-rds-synthetic-20261104-final"
  }
  assert {
    condition = (
      length(aws_security_group.rds_sg.ingress) == 1 &&
      try(length(one(aws_security_group.rds_sg.ingress).cidr_blocks), 0) == 0 &&
      try(length(one(aws_security_group.rds_sg.ingress).ipv6_cidr_blocks), 0) == 0 &&
      toset(one(aws_security_group.rds_sg.ingress).security_groups) == toset(["sg-44444444", "sg-22222222"]) &&
      one(aws_security_group.rds_sg.ingress).from_port == 5432 &&
      one(aws_security_group.rds_sg.ingress).to_port == 5432 &&
      length(aws_security_group.rds_management.ingress) == 0 &&
      aws_eks_pod_identity_association.secret_reader.service_account == "backend" &&
      output.source_handoff.original_data_rpo == "NOT_MEASURED"
    )
    error_message = "Only approved node/management SGs get5432. Management must not claim connected or synthetic measurements imply original RPO."
  }
}

run "dr_rejects_disabled_backups" {
  command = plan
  variables {
    source_dr_enabled            = true
    source_backup_retention_days = 0
    source_final_snapshot_prefix = "labbit-seoul-rds-fixture-final"
  }
  expect_failures = [terraform_data.source_dr_guard]
}
run "dr_rejects_missing_final_snapshot" {
  command = plan
  variables {
    source_dr_enabled            = true
    source_backup_retention_days = 7
  }
  expect_failures = [terraform_data.source_dr_guard]
}

run "cleanup_keeps_backups_and_final_snapshot" {
  command = plan
  variables {
    source_dr_enabled            = true
    source_deletion_protection   = false
    source_engine_version        = "16.15"
    source_storage_type          = "gp3"
    source_backup_retention_days = 7
    source_final_snapshot_prefix = "labbit-seoul-rds-synthetic-20261104-final"
  }
}
run "rejects_foreign_node_vpc" {
  command = plan
  override_data {
    target = data.aws_security_group.source_nodes
    values = { id = "sg-44444444", vpc_id = "vpc-99999999" }
  }
  expect_failures = [data.aws_security_group.source_nodes]
}
run "rejects_invalid_engine" {
  command = plan
  variables { source_engine_version = "17.9" }
  expect_failures = [var.source_engine_version]
}
run "rejects_negative_backup" {
  command = plan
  variables { source_backup_retention_days = -1 }
  expect_failures = [var.source_backup_retention_days]
}
run "rejects_fractional_backup" {
  command = plan
  variables { source_backup_retention_days = 1.5 }
  expect_failures = [var.source_backup_retention_days]
}
run "rejects_excess_backup" {
  command = plan
  variables { source_backup_retention_days = 36 }
  expect_failures = [var.source_backup_retention_days]
}
run "rejects_invalid_snapshot" {
  command = plan
  variables { source_final_snapshot_prefix = "invalid--snapshot-" }
  expect_failures = [var.source_final_snapshot_prefix]
}
