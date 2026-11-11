# LBT-198: Persistent private ElastiCache Serverless Valkey for Seoul Backend N=2.
# Managed in 03-data state alongside persistent databases and storage.

# 1. Random passwords for Valkey authentication and Backend peer-to-peer secret
resource "random_password" "valkey_password" {
  length  = 32
  special = false
}

resource "random_password" "valkey_peer_secret" {
  length  = 32
  special = false
}

# 2. Production AWS Secrets Manager secrets
resource "aws_secretsmanager_secret" "valkey_password" {
  name                    = "labbit/seoul/valkey-password"
  description             = "Production ElastiCache Valkey auth password"
  recovery_window_in_days = 0

  tags = {
    Name        = "labbit/seoul/valkey-password"
    Service     = "backend"
    ManagedBy   = "terraform"
    Environment = "seoul"
  }
}

resource "aws_secretsmanager_secret_version" "valkey_password" {
  secret_id     = aws_secretsmanager_secret.valkey_password.id
  secret_string = random_password.valkey_password.result
}

resource "aws_secretsmanager_secret" "valkey_peer_secret" {
  name                    = "labbit/seoul/valkey-peer-secret"
  description             = "Production Backend peer-to-peer shared secret"
  recovery_window_in_days = 0

  tags = {
    Name        = "labbit/seoul/valkey-peer-secret"
    Service     = "backend"
    ManagedBy   = "terraform"
    Environment = "seoul"
  }
}

resource "aws_secretsmanager_secret_version" "valkey_peer_secret" {
  secret_id     = aws_secretsmanager_secret.valkey_peer_secret.id
  secret_string = random_password.valkey_peer_secret.result
}

# 3. Dedicated IAM Policy attached to the existing Backend Pod Identity role
# Scoped strictly to GetSecretValue and DescribeSecret on EXACTLY the two Valkey secrets.
resource "aws_iam_policy" "valkey_secret_read" {
  name        = "labbit-seoul-valkey-secret-read"
  description = "Scoped read-only access for Seoul Backend pods to Valkey password and peer secret"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "ReadOnlyValkeySecrets"
        Effect = "Allow"
        Action = [
          "secretsmanager:GetSecretValue",
          "secretsmanager:DescribeSecret"
        ]
        Resource = [
          aws_secretsmanager_secret.valkey_password.arn,
          aws_secretsmanager_secret.valkey_peer_secret.arn
        ]
      }
    ]
  })

  tags = {
    Service     = "backend"
    ManagedBy   = "terraform"
    Environment = "seoul"
  }
}

resource "aws_iam_role_policy_attachment" "valkey_secret_read" {
  role       = aws_iam_role.secret_reader_role.name
  policy_arn = aws_iam_policy.valkey_secret_read.arn
}

# 4. Security Group for private Valkey Serverless cache
# Ingress permitted on 6379 (Valkey) and 6380 (TLS) ONLY from the EKS service/node SG.
resource "aws_security_group" "valkey" {
  name        = "labbit-seoul-valkey-sg"
  description = "Security group for Seoul Backend private Valkey Serverless cache"
  vpc_id      = data.terraform_remote_state.network.outputs.vpc_id

  ingress {
    description     = "Valkey standard port from EKS nodes"
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [data.aws_security_group.source_nodes.id]
  }

  ingress {
    description     = "Valkey TLS port from EKS nodes"
    from_port       = 6380
    to_port         = 6380
    protocol        = "tcp"
    security_groups = [data.aws_security_group.source_nodes.id]
  }

  tags = {
    Name        = "labbit-seoul-valkey-sg"
    Service     = "backend"
    ManagedBy   = "terraform"
    Environment = "seoul"
  }
}

# 5. Valkey RBAC User and User Group (least access to labbit:valkey:* and scripting)
# AWS ElastiCache Valkey engine has no separate default user requirement; default user is disabled by default.
resource "aws_elasticache_user" "valkey" {
  user_id       = "labbit-seoul-valkey-user"
  user_name     = "labbit-valkey-user"
  engine        = "VALKEY"
  access_string = "on ~labbit:valkey:* -@all +@connection +@read +@write +@scripting"

  authentication_mode {
    type      = "password"
    passwords = [random_password.valkey_password.result]
  }

  tags = {
    Name        = "labbit-seoul-valkey-user"
    Service     = "backend"
    ManagedBy   = "terraform"
    Environment = "seoul"
  }
}

resource "aws_elasticache_user_group" "valkey" {
  engine        = "VALKEY"
  user_group_id = "labbit-seoul-valkey-group"
  user_ids      = [aws_elasticache_user.valkey.user_id]

  tags = {
    Name      = "labbit-seoul-valkey-group"
    Service   = "backend"
    ManagedBy = "terraform"
  }
}

# 6. Persistent private ElastiCache Serverless Valkey
resource "aws_elasticache_serverless_cache" "valkey" {
  name                 = "labbit-seoul-valkey"
  engine               = "valkey"
  major_engine_version = "7"
  description          = "Seoul Backend permanent private Valkey Serverless cache"

  subnet_ids         = try(data.terraform_remote_state.network.outputs.private_subnets, [])
  security_group_ids = [aws_security_group.valkey.id]
  user_group_id      = aws_elasticache_user_group.valkey.user_group_id

  cache_usage_limits {
    data_storage {
      maximum = 5
      unit    = "GB"
    }
    ecpu_per_second {
      maximum = 5000
    }
  }

  daily_snapshot_time      = "18:00"
  snapshot_retention_limit = 7

  tags = {
    Name        = "labbit-seoul-valkey"
    Service     = "backend"
    ManagedBy   = "terraform"
    Environment = "seoul"
  }
}
