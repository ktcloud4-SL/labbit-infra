mock_provider "aws" {
  mock_resource "aws_subnet" {
    override_during = plan
    defaults        = { id = "subnet-11111111" }
  }
  mock_resource "aws_eks_cluster" {
    override_during = plan
    defaults = {
      arn                   = "arn:aws:eks:ap-northeast-3:111111111111:cluster/labbit-osaka-cluster"
      endpoint              = "https://fixture.ap-northeast-3.eks.amazonaws.com"
      identity              = [{ oidc = [{ issuer = "https://oidc.eks.ap-northeast-3.amazonaws.com/id/fixture" }] }]
      certificate_authority = [{ data = "LS0tLS1CRUdJTiBDRVJUSUZJQ0FURS0tLS0tCg==" }]
    }
  }
  mock_data "aws_partition" { defaults = { partition = "aws", dns_suffix = "amazonaws.com" } }
  mock_data "aws_region" { defaults = { name = "ap-northeast-3" } }
  mock_data "aws_caller_identity" { defaults = { account_id = "111111111111", arn = "arn:aws:iam::111111111111:role/fixture" } }
  mock_data "aws_iam_session_context" { defaults = { issuer_arn = "arn:aws:iam::111111111111:role/fixture" } }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
}
mock_provider "aws" {
  alias = "seoul"
  mock_data "aws_db_instance" {
    defaults = { db_instance_arn = "arn:aws:rds:ap-northeast-2:111111111111:db:fixture-seoul", engine = "postgres", backup_retention_period = 7, storage_encrypted = true }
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
run "full_module_composition" {
  command = plan
  assert {
    condition     = output.delivery_handoff.security_contract.network_policy.enabled && output.delivery_handoff.security_contract.network_policy.enforcing_mode == "standard" && !output.delivery_handoff.security_contract.network_policy.runtime_enforcement_proven
    error_message = "Actual CNI configuration and security handoff must agree on standard mode without claiming runtime proof."
  }
  assert {
    condition     = output.delivery_handoff.security_contract.database_access.destination_subnet_cidrs == var.network.database && output.delivery_handoff.security_contract.database_access.port == 5432 && !output.delivery_handoff.security_contract.database_access.gitops_egress_approved
    error_message = "Expose only declared DB subnet/port references, not unapproved GitOps egress readiness."
  }
  assert {
    condition     = output.delivery_handoff.capacity_contract.workloads.backend.resources.requests.cpu == "1000m" && output.delivery_handoff.capacity_contract.workloads.backend.resources.requests.memory == "384Mi" && output.delivery_handoff.capacity_contract.workloads.backend.resources.limits.memory == "512Mi" && output.delivery_handoff.capacity_contract.workloads.backend.deploymentStrategy.type == "Recreate" && output.delivery_handoff.capacity_contract.workloads.backend.env[0].value == "api,realtime" && output.delivery_handoff.capacity_contract.worker_active_overrides.backend.env[0].value == "api,realtime,worker"
    error_message = "Handoff must carry measured Backend resources/Recreate, keep Worker off by default and provide a separate active override."
  }
  assert {
    condition     = module.cluster.bootstrap_access.entries["arn:aws:iam::111111111111:role/fixture-admin"].principal_arn == "arn:aws:iam::111111111111:role/fixture-admin" && module.cluster.bootstrap_access.associations["arn:aws:iam::111111111111:role/fixture-admin_bootstrap"].policy_arn == "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy" && module.cluster.bootstrap_access.associations["arn:aws:iam::111111111111:role/fixture-admin_bootstrap"].access_scope[0].type == "cluster"
    error_message = "Actual EKS admin access entry and cluster policy association must exist in the graph."
  }
  assert {
    condition     = module.cluster.bootstrap_access.ebs_trust == null
    error_message = "Minimal Osaka must not provision EBS CSI roles."
  }
  assert {
    condition     = aws_db_instance.replica.replicate_source_db == "arn:aws:rds:ap-northeast-2:111111111111:db:fixture-seoul"
    error_message = "Full module graph must preserve cross-region source."
  }
}
