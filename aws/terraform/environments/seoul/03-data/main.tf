data "terraform_remote_state" "network" {
  backend = "local"
  config = {
    path = "../01-network/terraform.tfstate"
  }
}

resource "aws_security_group" "rds_sg" {
  name        = "labbit-rds-sg"
  description = "Security group for PostgreSQL RDS"
  vpc_id      = data.terraform_remote_state.network.outputs.vpc_id

  ingress {
    description = "PostgreSQL from internal VPC"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/16"] # VPC 전체 대역
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}



resource "aws_ecr_repository" "app_repo" {
  name                 = "labbit-app"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}


resource "random_password" "db_password" {
  length           = 16
  special          = true
  override_special = "!#$%&*()-_=+[]{}<>:?"
}

resource "aws_secretsmanager_secret" "db_secret" {
  name        = "labbit/seoul/rds-password" 
  description = "PostgreSQL Admin Password"
}

resource "aws_secretsmanager_secret_version" "db_secret_val" {
  secret_id     = aws_secretsmanager_secret.db_secret.id
  secret_string = random_password.db_password.result
}

resource "aws_iam_policy" "secret_read_policy" {
  name        = "labbit-secret-reader-policy"
  description = "Allows EKS pods to read RDS secret"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = [
          "secretsmanager:GetSecretValue",
          "secretsmanager:DescribeSecret"
        ]
        # 최소 권한 원칙
        Resource = aws_secretsmanager_secret.db_secret.arn 
      }
    ]
  })
}

module "rds" {
  source = "../../../modules/rds"

  identifier             = "labbit-seoul-rds"
  db_subnet_group_name   = data.terraform_remote_state.network.outputs.database_subnet_group_name
  vpc_security_group_ids = [aws_security_group.rds_sg.id]
  password               = random_password.db_password.result
}