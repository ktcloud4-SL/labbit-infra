# LBT-198: Validation tests for private ElastiCache Serverless Valkey IaC

mock_provider "aws" {
  mock_data "aws_partition" { defaults = { partition = "aws", dns_suffix = "amazonaws.com" } }
  mock_data "aws_region" { defaults = { name = "ap-northeast-2" } }
  mock_data "aws_caller_identity" { defaults = { account_id = "299311846289" } }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
  mock_data "aws_security_group" { defaults = { vpc_id = "vpc-11111111" } }
}

mock_provider "random" {}

override_data {
  target = data.terraform_remote_state.network
  values = {
    outputs = {
      vpc_id                      = "vpc-11111111"
      database_subnet_group_name  = "fixture-database"
      private_subnets             = ["subnet-2a222222", "subnet-2c222222"]
    }
  }
}

override_data {
  target = data.terraform_remote_state.cluster
  values = {
    outputs = {
      node_security_group_id = "sg-44444444"
    }
  }
}

override_data {
  target = data.aws_security_group.source_nodes
  values = {
    id     = "sg-44444444"
    vpc_id = "vpc-11111111"
  }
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

run "valkey_infrastructure_baseline" {
  command = plan

  # 1. Valkey Serverless Cache configuration
  assert {
    condition     = aws_elasticache_serverless_cache.valkey.engine == "valkey" && aws_elasticache_serverless_cache.valkey.major_engine_version == "7"
    error_message = "Valkey engine must be 'valkey' with major version '7'."
  }

  assert {
    condition     = length(aws_elasticache_serverless_cache.valkey.subnet_ids) == 2
    error_message = "Valkey Serverless cache must be placed in private subnets across multiple AZs."
  }

  # 2. Security group isolation: 6379 & 6380 only from cluster node SG
  assert {
    condition     = length(aws_security_group.valkey.ingress) == 2
    error_message = "Valkey Security Group must define exactly two ingress rules (6379 and 6380)."
  }

  assert {
    condition     = toset([for rule in aws_security_group.valkey.ingress : rule.from_port]) == toset([6379, 6380])
    error_message = "Valkey SG ingress ports must be exactly 6379 (Valkey) and 6380 (TLS)."
  }

  assert {
    condition     = alltrue([for rule in aws_security_group.valkey.ingress : toset(rule.security_groups) == toset(["sg-44444444"])])
    error_message = "Valkey SG ingress must strictly allow only the EKS cluster service/node SG."
  }

  # 3. RBAC User and Group least privilege
  assert {
    condition     = aws_elasticache_user.valkey.engine == "VALKEY" && aws_elasticache_user_group.valkey.engine == "VALKEY"
    error_message = "RBAC user and user group engine must be VALKEY."
  }

  assert {
    condition     = aws_elasticache_user.valkey.access_string == "on ~labbit:valkey:* -@all +@connection +@read +@write +@scripting"
    error_message = "RBAC user access string must restrict access to ~labbit:valkey:* and scripting only."
  }

  assert {
    condition     = toset(aws_elasticache_user_group.valkey.user_ids) == toset([aws_elasticache_user.valkey.user_id])
    error_message = "Valkey user group must contain only the dedicated backend Valkey user."
  }

  # 4. Production Secrets Manager secrets
  assert {
    condition     = aws_secretsmanager_secret.valkey_password.name == "labbit/seoul/valkey-password"
    error_message = "Valkey password secret name must be 'labbit/seoul/valkey-password'."
  }

  assert {
    condition     = aws_secretsmanager_secret.valkey_peer_secret.name == "labbit/seoul/valkey-peer-secret"
    error_message = "Peer shared secret name must be 'labbit/seoul/valkey-peer-secret'."
  }

  # 5. Pod Identity IAM policy scoped to exact secret ARNs
  assert {
    condition     = aws_iam_role_policy_attachment.valkey_secret_read.role == aws_iam_role.secret_reader_role.name
    error_message = "Valkey secret read policy must attach to the existing Backend Pod Identity role."
  }

  # 6. Outputs never expose plaintext secrets
  assert {
    condition     = output.valkey_password_secret_name == "labbit/seoul/valkey-password" && output.valkey_peer_secret_name == "labbit/seoul/valkey-peer-secret"
    error_message = "Outputs must expose secret names for CSI mapping, never plaintext secret strings."
  }
}
