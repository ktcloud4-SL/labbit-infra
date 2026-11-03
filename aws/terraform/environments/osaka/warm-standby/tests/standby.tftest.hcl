mock_provider "aws" {}
mock_provider "aws" {
  alias = "seoul"
  mock_data "aws_db_instance" {
    defaults = {
      db_instance_arn         = "arn:aws:rds:ap-northeast-2:111111111111:db:fixture-seoul"
      engine                  = "postgres"
      backup_retention_period = 7
      storage_encrypted       = true
    }
  }
}
override_module {
  target = module.network
  outputs = {
    vpc_id                     = "vpc-0123456789abcdef0"
    private_subnets            = ["subnet-0123456789abcdef0", "subnet-1123456789abcdef0"]
    database_subnet_group_name = "fixture-osaka-db"
  }
}
override_module {
  target = module.cluster
  outputs = {
    cluster_name           = "labbit-osaka-cluster"
    cluster_endpoint       = "https://fixture.invalid"
    node_security_group_id = "sg-0123456789abcdef0"
  }
}
variables {
  account_id              = "111111111111"
  cluster_admin_role_arns = ["arn:aws:iam::111111111111:role/fixture-admin"]
  network = {
    cidr     = "10.20.0.0/16"
    azs      = ["ap-northeast-3a", "ap-northeast-3c"]
    public   = ["10.20.0.0/24", "10.20.1.0/24"]
    private  = ["10.20.16.0/20", "10.20.32.0/20"]
    database = ["10.20.200.0/24", "10.20.201.0/24"]
  }
  single_nat_gateway     = true
  cluster_version        = "1.36"
  whitelist_ips          = ["192.0.2.10/32"]
  kms_key_administrators = ["arn:aws:iam::111111111111:role/fixture-admin"]
  node_group_configs = {
    platform      = { min_size = 1, desired_size = 1, max_size = 2 }
    service       = { min_size = 1, desired_size = 1, max_size = 2 }
    observability = { min_size = 0, desired_size = 0, max_size = 1 }
    gitops        = { min_size = 1, desired_size = 1, max_size = 2 }
  }
  source_db_identifier       = "fixture-seoul"
  replica_instance_class     = "db.t3.micro"
  replica_multi_az           = false
  replica_kms_key_arn        = "arn:aws:kms:ap-northeast-3:111111111111:key/11111111-1111-1111-1111-111111111111"
  backup_retention_days      = 7
  final_snapshot_identifier  = "labbit-osaka-fixture-final"
  backend_secret_arn         = "arn:aws:secretsmanager:ap-northeast-3:111111111111:secret:fixture-abcdef"
  backend_secret_kms_key_arn = "arn:aws:kms:ap-northeast-3:111111111111:key/22222222-2222-2222-2222-222222222222"
  backend_namespace          = "labbit"
}
run "replica_and_least_privilege" {
  command = plan
  assert {
    condition     = jsondecode(aws_iam_role.backend.assume_role_policy).Statement[0].Condition.StringEquals["aws:RequestTag/eks-cluster-arn"] == "arn:aws:eks:ap-northeast-3:111111111111:cluster/labbit-osaka-cluster"
    error_message = "Pod Identity trust must be scoped to the Osaka cluster."
  }
  assert {
    condition     = aws_db_instance.replica.replicate_source_db == "arn:aws:rds:ap-northeast-2:111111111111:db:fixture-seoul" && aws_db_instance.replica.publicly_accessible == false && aws_db_instance.replica.storage_encrypted
    error_message = "Must plan a private encrypted replica of the Seoul source."
  }
  assert {
    condition     = aws_db_instance.replica.deletion_protection && !aws_db_instance.replica.skip_final_snapshot && aws_db_instance.replica.backup_retention_period == 7
    error_message = "Preserve database recovery/deletion safeguards."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.replica.referenced_security_group_id == "sg-0123456789abcdef0" && aws_vpc_security_group_ingress_rule.replica.from_port == 5432 && aws_vpc_security_group_ingress_rule.replica.to_port == 5432
    error_message = "DB ingress must be scoped to Osaka nodes and PostgreSQL."
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.backend.policy).Statement[0].Resource == var.backend_secret_arn && jsondecode(aws_iam_role_policy.backend.policy).Statement[1].Resource == var.backend_secret_kms_key_arn
    error_message = "Secret/KMS permissions must be exact references."
  }
}
run "reject_foreign_admin" {
  command = plan
  variables { cluster_admin_role_arns = ["arn:aws:iam::222222222222:role/admin"] }
  expect_failures = [var.cluster_admin_role_arns]
}
run "reject_sts_admin" {
  command = plan
  variables { cluster_admin_role_arns = ["arn:aws:sts::111111111111:assumed-role/admin/session"] }
  expect_failures = [var.cluster_admin_role_arns]
}
run "reject_missing_admin" {
  command = plan
  variables { cluster_admin_role_arns = [] }
  expect_failures = [var.cluster_admin_role_arns]
}
run "accept_name_boundary" {
  command = plan
  variables { name = "labbit-osaka-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" }
}
run "reject_long_name" {
  command = plan
  variables { name = "labbit-osaka-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" }
  expect_failures = [var.name]
}
run "reject_overlapping_subnets" {
  command = plan
  variables {
    network = {
      cidr     = "10.20.0.0/16"
      azs      = ["ap-northeast-3a", "ap-northeast-3c"]
      public   = ["10.20.0.0/24", "10.20.1.0/24"]
      private  = ["10.20.0.0/20", "10.20.32.0/20"]
      database = ["10.20.200.0/24", "10.20.201.0/24"]
    }
  }
  expect_failures = [terraform_data.network_guard]
}
run "reject_outside_vpc" {
  command = plan
  variables {
    network = {
      cidr     = "10.20.0.0/16"
      azs      = ["ap-northeast-3a", "ap-northeast-3c"]
      public   = ["10.21.0.0/24", "10.20.1.0/24"]
      private  = ["10.20.16.0/20", "10.20.32.0/20"]
      database = ["10.20.200.0/24", "10.20.201.0/24"]
    }
  }
  expect_failures = [terraform_data.network_guard]
}
run "reject_open_eks_api" {
  command = plan
  variables { whitelist_ips = ["0.0.0.0/0"] }
  expect_failures = [var.whitelist_ips]
}
run "reject_split_global_eks_api" {
  command = plan
  variables { whitelist_ips = ["0.0.0.0/1", "128.0.0.0/1"] }
  expect_failures = [var.whitelist_ips]
}
run "reject_shared_rds_secret_key" {
  command = plan
  variables { backend_secret_kms_key_arn = "arn:aws:kms:ap-northeast-3:111111111111:key/11111111-1111-1111-1111-111111111111" }
  expect_failures = [var.backend_secret_kms_key_arn]
}
run "reject_system_backend_namespace" {
  command = plan
  variables { backend_namespace = "kube-public" }
  expect_failures = [var.backend_namespace]
}
run "backend_secret_permissions_do_not_include_rds" {
  command = plan
  assert {
    condition     = length(jsondecode(aws_iam_role_policy.backend.policy).Statement) == 2 && toset(jsondecode(aws_iam_role_policy.backend.policy).Statement[0].Action) == toset(["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]) && toset(jsondecode(aws_iam_role_policy.backend.policy).Statement[1].Action) == toset(["kms:Decrypt"])
    error_message = "Backend must not acquire RDS control-plane or grant-creation permissions."
  }
  assert {
    condition     = tomap(jsondecode(aws_iam_role_policy.backend.policy).Statement[1].Condition.StringEquals) == tomap({ "kms:ViaService" = "secretsmanager.ap-northeast-3.amazonaws.com", "kms:EncryptionContext:SecretARN" = var.backend_secret_arn })
    error_message = "Decrypt must require Secrets Manager and the exact Secret encryption context."
  }
  assert {
    condition     = jsondecode(aws_iam_role.backend.assume_role_policy).Statement[0].Condition.StringEquals["aws:RequestTag/kubernetes-namespace"] == var.backend_namespace && jsondecode(aws_iam_role.backend.assume_role_policy).Statement[0].Condition.StringEquals["aws:RequestTag/kubernetes-service-account"] == var.backend_service_account && aws_eks_pod_identity_association.backend.namespace == var.backend_namespace && aws_eks_pod_identity_association.backend.service_account == var.backend_service_account
    error_message = "Trust and association must share the approved Backend namespace/ServiceAccount."
  }
}
run "backend_identity_default" {
  command = plan
  assert {
    condition     = var.backend_service_account == "backend" && aws_eks_pod_identity_association.backend.service_account == "backend" && output.delivery_handoff.service_account == "backend" && output.delivery_handoff.namespace == aws_eks_pod_identity_association.backend.namespace
    error_message = "Infra Pod Identity and handoff must use the GitOps-created backend SA."
  }
}
run "backend_identity_explicit" {
  command = plan
  variables { backend_service_account = "fixture-backend" }
  assert {
    condition     = jsondecode(aws_iam_role.backend.assume_role_policy).Statement[0].Condition.StringEquals["aws:RequestTag/kubernetes-service-account"] == "fixture-backend" && aws_eks_pod_identity_association.backend.service_account == "fixture-backend" && output.delivery_handoff.service_account == "fixture-backend"
    error_message = "Trust, association and handoff must preserve the explicit approved SA."
  }
}
run "reject_wrong_region_key" {
  command = plan
  variables { replica_kms_key_arn = "arn:aws:kms:ap-northeast-2:111111111111:key/11111111-1111-1111-1111-111111111111" }
  expect_failures = [var.replica_kms_key_arn]
}
run "reject_foreign_secret" {
  command = plan
  variables { backend_secret_arn = "arn:aws:secretsmanager:ap-northeast-3:222222222222:secret:fixture-abcdef" }
  expect_failures = [aws_db_instance.replica]
}
run "reject_source_without_backups" {
  command = plan
  override_data {
    target = data.aws_db_instance.source
    values = {
      db_instance_arn         = "arn:aws:rds:ap-northeast-2:111111111111:db:fixture-seoul"
      engine                  = "postgres"
      backup_retention_period = 0
      storage_encrypted       = true
    }
  }
  expect_failures = [aws_db_instance.replica]
}
run "reject_unencrypted_source" {
  command = plan
  override_data {
    target = data.aws_db_instance.source
    values = {
      db_instance_arn         = "arn:aws:rds:ap-northeast-2:111111111111:db:fixture-seoul"
      engine                  = "postgres"
      backup_retention_period = 7
      storage_encrypted       = false
    }
  }
  expect_failures = [aws_db_instance.replica]
}
run "reject_cold_service_capacity" {
  command = plan
  variables {
    node_group_configs = {
      platform      = { min_size = 1, desired_size = 1, max_size = 2 }
      service       = { min_size = 0, desired_size = 0, max_size = 2 }
      observability = { min_size = 0, desired_size = 0, max_size = 1 }
      gitops        = { min_size = 1, desired_size = 1, max_size = 2 }
    }
  }
  expect_failures = [var.node_group_configs]
}

run "reject_cold_gitops" {
  command = plan
  variables {
    node_group_configs = {
      platform      = { min_size = 1, desired_size = 1, max_size = 2 }
      service       = { min_size = 1, desired_size = 1, max_size = 2 }
      gitops        = { min_size = 0, desired_size = 0, max_size = 1 }
      observability = { min_size = 0, desired_size = 0, max_size = 1 }
    }
  }
  expect_failures = [var.node_group_configs]
}
