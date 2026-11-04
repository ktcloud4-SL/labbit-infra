mock_provider "aws" {
  mock_data "aws_partition" { defaults = { partition = "aws", dns_suffix = "amazonaws.com" } }
  mock_data "aws_region" { defaults = { name = "ap-northeast-2" } }
  mock_data "aws_caller_identity" { defaults = { account_id = "299311846289" } }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
  mock_data "aws_ami" {
    defaults = {
      id                    = "ami-11111111111111111"
      root_device_name      = "/dev/xvda"
      block_device_mappings = [{ device_name = "/dev/xvda", ebs = { volume_size = "8" } }]
    }
  }
  mock_data "aws_subnet" {
    defaults = { id = "subnet-11111111", vpc_id = "vpc-11111111", map_public_ip_on_launch = false }
  }
  mock_data "aws_route_table" {
    defaults = { routes = [{ cidr_block = "0.0.0.0/0", nat_gateway_id = "nat-11111111" }] }
  }
}
mock_provider "random" {}
override_data {
  target = data.terraform_remote_state.network
  values = { outputs = { vpc_id = "vpc-11111111", database_subnet_group_name = "fixture-database", private_subnets = ["subnet-11111111", "subnet-22222222"] } }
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
override_resource {
  target          = aws_security_group.rds_sg
  override_during = plan
  values          = { id = "sg-11111111" }
}
override_resource {
  target          = aws_security_group.db_management_ssm[0]
  override_during = plan
  values          = { id = "sg-55555555" }
}
override_resource {
  target          = aws_instance.db_management[0]
  override_during = plan
  # key_name is Optional+Computed: prevent Mock from inventing a random SSH key.
  values = { id = "i-11111111111111111", arn = "arn:aws:ec2:ap-northeast-2:299311846289:instance/i-11111111111111111", key_name = "" }
}
override_resource {
  target          = aws_ssm_document.db_management_forward[0]
  override_during = plan
  values          = { arn = "arn:aws:ssm:ap-northeast-2:299311846289:document/Labbit-Seoul-RDS-Forward", document_version = "1" }
}
override_resource {
  target          = module.db_network_fence.aws_security_group.quarantine[0]
  override_during = plan
  values          = { id = "sg-33333333" }
}
override_data {
  target = module.db_network_fence.data.aws_security_group.admin["sg-22222222"]
  values = { id = "sg-22222222", vpc_id = "vpc-11111111" }
}
override_resource {
  target          = module.rds.module.db.module.db_instance.aws_db_instance.this[0]
  override_during = plan
  values = {
    address     = "labbit-seoul-rds.fixture.ap-northeast-2.rds.amazonaws.com"
    endpoint    = "labbit-seoul-rds.fixture.ap-northeast-2.rds.amazonaws.com:5432"
    arn         = "arn:aws:rds:ap-northeast-2:299311846289:db:labbit-seoul-rds"
    resource_id = "db-FIXTURE"
  }
}

run "disabled_creates_no_management_compute_or_iam" {
  command = plan
  assert {
    condition     = output.db_management == null && length(aws_instance.db_management) == 0 && length(aws_iam_role.db_management) == 0 && length(aws_security_group.db_management_ssm) == 0 && length(aws_ssm_document.db_management_forward) == 0
    error_message = "Default execution must not add management compute/IAM/SSM costs."
  }
}

run "reviewed_management_source_candidate" {
  command = plan
  variables {
    source_dr_enabled                    = true
    source_deletion_protection           = true
    source_engine_version                = "16.15"
    source_storage_type                  = "gp3"
    source_backup_retention_days         = 7
    source_final_snapshot_prefix         = "labbit-seoul-rds-synthetic-20261104-final"
    db_management_enabled                = true
    db_management_termination_protection = true
  }
  assert {
    condition     = output.source_handoff.management_connectivity == "NOT_VERIFIED_DEDICATED_SSM_ONLINE_TLS_AND_FENCING_REQUIRED" && output.db_management.management_sg_id == output.source_handoff.management_security_group_id
    error_message = "Source and dedicated management handoff must name the same management SG without claiming live connectivity."
  }
}

run "private_ssm_host_without_public_or_ssh_access" {
  command = plan
  variables { db_management_enabled = true }
  assert {
    condition = (
      aws_instance.db_management[0].subnet_id == "subnet-11111111" &&
      !aws_instance.db_management[0].associate_public_ip_address &&
      aws_instance.db_management[0].instance_type == "t3.micro" &&
      aws_instance.db_management[0].ami == "ami-11111111111111111" &&
      aws_instance.db_management[0].disable_api_termination &&
      aws_instance.db_management[0].key_name == "" &&
      toset(aws_instance.db_management[0].vpc_security_group_ids) == toset(["sg-22222222", "sg-55555555"]) &&
      length(aws_security_group.rds_management.ingress) == 0 &&
      length(aws_security_group.db_management_ssm[0].ingress) == 0 &&
      aws_vpc_security_group_egress_rule.db_management_https[0].from_port == 443 &&
      aws_vpc_security_group_egress_rule.db_management_https[0].to_port == 443 &&
      aws_vpc_security_group_egress_rule.management_db.referenced_security_group_id == "sg-11111111"
    )
    error_message = "Dedicated host must have only management SGs/no public IP/no SSH; DB egress follows the current fence."
  }
  assert {
    condition = (
      one(aws_instance.db_management[0].metadata_options).http_tokens == "required" &&
      one(aws_instance.db_management[0].metadata_options).http_put_response_hop_limit == 1 &&
      one(aws_instance.db_management[0].root_block_device).encrypted &&
      one(aws_instance.db_management[0].root_block_device).volume_size == 8 &&
      one(aws_instance.db_management[0].root_block_device).delete_on_termination &&
      one(aws_instance.db_management[0].credit_specification).cpu_credits == "standard" &&
      aws_iam_role_policy_attachment.db_management_ssm[0].policy_arn == "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
    )
    error_message = "Protect credentials/disk/metadata and avoid unlimited CPU credit charges."
  }
}

run "forwarding_is_fixed_to_source_rds_with_no_shell_or_host_parameter" {
  command = plan
  variables { db_management_enabled = true }
  assert {
    condition = (
      jsondecode(aws_ssm_document.db_management_forward[0].content).sessionType == "Port" &&
      jsondecode(aws_ssm_document.db_management_forward[0].content).properties.type == "LocalPortForwarding" &&
      jsondecode(aws_ssm_document.db_management_forward[0].content).properties.host == module.rds.db_instance_address &&
      jsondecode(aws_ssm_document.db_management_forward[0].content).properties.portNumber == "5432" &&
      jsondecode(aws_ssm_document.db_management_forward[0].content).properties.localPortNumber == "15432" &&
      !can(jsondecode(aws_ssm_document.db_management_forward[0].content).parameters) &&
      toset(jsondecode(aws_iam_policy.db_management_operator[0].policy).Statement[0].Resource) == toset([
        aws_instance.db_management[0].arn, aws_ssm_document.db_management_forward[0].arn
      ]) &&
      jsondecode(aws_iam_policy.db_management_operator[0].policy).Statement[0].Condition.BoolIfExists["ssm:SessionDocumentAccessCheck"] == "true" &&
      jsondecode(aws_iam_policy.db_management_operator[0].policy).Statement[2].Resource == "arn:aws:ssm:ap-northeast-2:299311846289:session/$${aws:username}-*" &&
      output.db_management.connectivity == "NOT_VERIFIED_SSM_ONLINE_TLS_AND_FENCING_REQUIRED"
    )
    error_message = "Operator scope must not allow arbitrary host/port/shell or other users' sessions; declared resources are not connectivity proof."
  }
}

run "quarantine_keeps_only_management_access_and_tracks_db_egress" {
  command = plan
  variables {
    db_management_enabled = true
    db_quarantine = {
      run_id                   = "dr-fixture-001", approval_reference = "fixture-only",
      admin_security_group_ids = ["sg-22222222"], workload_security_group_ids = ["sg-44444444"]
    }
  }
  assert {
    condition = (
      output.db_network_fence.security_group_ids == tolist(["sg-33333333"]) &&
      aws_vpc_security_group_egress_rule.management_db.referenced_security_group_id == "sg-33333333"
    )
    error_message = "Quarantine replaces normal SG and retains dedicated management5432 without allowing EKS nodes."
  }
}

run "rejects_public_subnet" {
  command = plan
  variables { db_management_enabled = true }
  override_data {
    target = data.aws_subnet.db_management[0]
    values = { id = "subnet-11111111", vpc_id = "vpc-11111111", map_public_ip_on_launch = true }
  }
  expect_failures = [terraform_data.db_management_guard]
}
run "rejects_foreign_subnet_vpc" {
  command = plan
  variables { db_management_enabled = true }
  override_data {
    target = data.aws_subnet.db_management[0]
    values = { id = "subnet-11111111", vpc_id = "vpc-99999999", map_public_ip_on_launch = false }
  }
  expect_failures = [terraform_data.db_management_guard]
}
run "rejects_missing_nat_or_public_igw_route" {
  command = plan
  variables { db_management_enabled = true }
  override_data {
    target = data.aws_route_table.db_management[0]
    values = { routes = [{ cidr_block = "0.0.0.0/0", gateway_id = "igw-11111111" }] }
  }
  expect_failures = [terraform_data.db_management_guard]
}
run "rejects_ami_larger_than_reviewed_root_volume" {
  command = plan
  variables { db_management_enabled = true }
  override_data {
    target = data.aws_ami.db_management[0]
    values = { id = "ami-11111111111111111", root_device_name = "/dev/xvda", block_device_mappings = [{ device_name = "/dev/xvda", ebs = { volume_size = "16" } }] }
  }
  expect_failures = [terraform_data.db_management_guard]
}
run "rejects_different_admin_sg" {
  command = plan
  variables {
    db_management_enabled = true
    db_quarantine         = { run_id = "dr-fixture-001", approval_reference = "fixture", admin_security_group_ids = ["sg-66666666"], workload_security_group_ids = ["sg-44444444"] }
  }
  override_data {
    target = module.db_network_fence.data.aws_security_group.admin["sg-66666666"]
    values = { id = "sg-66666666", vpc_id = "vpc-11111111" }
  }
  expect_failures = [terraform_data.db_management_guard]
}
run "rejects_missing_actual_workload_sg" {
  command = plan
  variables {
    db_management_enabled = true
    db_quarantine         = { run_id = "dr-fixture-001", approval_reference = "fixture", admin_security_group_ids = ["sg-22222222"], workload_security_group_ids = ["sg-77777777"] }
  }
  expect_failures = [terraform_data.db_management_guard]
}
run "rejects_malformed_pinned_ami" {
  command = plan
  variables { db_management_ami_id = "ami-invalid" }
  expect_failures = [var.db_management_ami_id]
}
run "approved_cleanup_only_disables_instance_termination_protection" {
  command = plan
  variables {
    db_management_enabled                = true
    db_management_termination_protection = false
  }
  assert {
    condition     = !aws_instance.db_management[0].disable_api_termination && !aws_instance.db_management[0].associate_public_ip_address
    error_message = "Cleanup control must not widen connectivity or remove independent RDS protection inputs."
  }
}
