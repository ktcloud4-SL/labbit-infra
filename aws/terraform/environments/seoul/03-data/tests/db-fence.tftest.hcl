mock_provider "aws" {
  mock_data "aws_partition" { defaults = { partition = "aws", dns_suffix = "amazonaws.com" } }
  mock_data "aws_region" { defaults = { name = "ap-northeast-2" } }
  mock_data "aws_caller_identity" { defaults = { account_id = "111111111111" } }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
  mock_data "aws_security_group" { defaults = { vpc_id = "vpc-11111111" } }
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
  target          = aws_security_group.rds_sg
  override_during = plan
  values          = { id = "sg-11111111" }
}
override_resource {
  target          = module.db_network_fence.aws_security_group.quarantine[0]
  override_during = plan
  values          = { id = "sg-33333333" }
}
run "normal_root_attachment" {
  command = plan
  assert {
    condition     = output.db_network_fence.security_group_ids == tolist(["sg-11111111"])
    error_message = "Real Seoul RDS consumer must retain normal SG by default."
  }
}
run "quarantine_root_attachment" {
  command = plan
  variables {
    db_quarantine = { run_id = "dr-fixture-001", approval_reference = "fixture", admin_security_group_ids = ["sg-22222222"], workload_security_group_ids = ["sg-44444444"] }
  }
  assert {
    condition     = output.db_network_fence.security_group_ids == tolist(["sg-33333333"]) && output.db_network_fence.mode == "quarantined" && aws_vpc_security_group_egress_rule.management_db.referenced_security_group_id == "sg-33333333"
    error_message = "Real RDS consumer must attach only quarantine SG, not union with normal SG."
  }
}
