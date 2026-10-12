data "terraform_remote_state" "network" {
  backend = "s3"
  config = {
    bucket = "labbit-tfstate-ktcloud4-sl"
    key    = "seoul/01-network/terraform.tfstate"
    region = "ap-northeast-2"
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
  override_special = "!-_=+"
}

resource "aws_secretsmanager_secret" "db_secret" {
  name        = "labbit/seoul/rds-password" 
  description = "PostgreSQL Admin Password"
}

resource "aws_secretsmanager_secret_version" "db_secret_val" {
  secret_id     = aws_secretsmanager_secret.db_secret.id
  secret_string = random_password.db_password.result
}

resource "aws_secretsmanager_secret" "db_dsn" {
  name        = "labbit/seoul/rds-dsn"
  description = "PostgreSQL Full DSN Connection String"
}
resource "aws_secretsmanager_secret_version" "db_dsn_val" {
  secret_id     = aws_secretsmanager_secret.db_dsn.id
  secret_string = "postgresql://labbit_user:${urlencode(random_password.db_password.result)}@${module.rds.db_instance_endpoint}/labbit_db"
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
       Resource = [
          aws_secretsmanager_secret.db_secret.arn,
          aws_secretsmanager_secret.db_dsn.arn
        ]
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
   multi_az               = false # G3/G4 고가용성 테스트 시 true로 변경
}


# 1. EKS Pod Identity 전용 신뢰 관계를 갖는 IAM Role 생성
resource "aws_iam_role" "secret_reader_role" {
  name = "labbit-secret-reader-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          # EKS Pod Identity 전용 주체 (IRSA보다 설정이 훨씬 단순하고 최신 방식입니다)
          Service = "pods.eks.amazonaws.com"
        }
        Action = [
          "sts:AssumeRole",
          "sts:TagSession"
        ]
      }
    ]
  })
}

# 2. 위에서 만든 IAM Policy(시크릿 읽기 권한)를 이 Role에 연결
resource "aws_iam_role_policy_attachment" "secret_reader_attach" {
  role       = aws_iam_role.secret_reader_role.name
  policy_arn = aws_iam_policy.secret_read_policy.arn
}

# 3. EKS 클러스터 - 네임스페이스 - ServiceAccount를 Role과 1:1 바인딩
resource "aws_eks_pod_identity_association" "secret_reader" {
  cluster_name    = "labbit-seoul-cluster"
  namespace       = "labbit"          # 추후 네임스페이스와 맞춤
  service_account = "labbit-app-sa"    # 추후 생성할 ServiceAccount 이름
  role_arn        = aws_iam_role.secret_reader_role.arn
}

# Loki 로그 장기 저장용 S3 버킷
module "loki_s3" {
  source = "../../../modules/s3"
  bucket_name       = "labbit-seoul-loki-ktcloud4-sl"
  enable_versioning = false # 로그 데이터 중복 과금 방지
  force_destroy     = true  # 테스트 종료 후 terraform destroy 시 내부 로그까지 한 번에 정리
}

# Tempo 트레이스 저장용 S3 버킷
module "tempo_s3" {
  source = "../../../modules/s3"
  bucket_name       = "labbit-seoul-tempo-ktcloud4-sl"
  enable_versioning = false
  force_destroy     = true
}