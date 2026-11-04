module "db" {
  source  = "terraform-aws-modules/rds/aws"
  version = "~> 6.0"

  identifier           = var.identifier
  engine               = "postgres"
  engine_version       = var.engine_version # 기본값 16.9 (로컬과 메이저 16 맞춤)
  family               = "postgres16"       # DB 파라미터 그룹 패밀리 (필수)
  major_engine_version = "16"               # 옵션 그룹 메이저 버전
  instance_class       = "db.t3.micro"      # 예산 보호를 위한 최소 사양

  allocated_storage          = 20
  storage_type               = var.storage_type
  storage_encrypted          = true
  publicly_accessible        = false
  auto_minor_version_upgrade = var.auto_minor_version_upgrade
  backup_retention_period    = var.backup_retention_days

  db_name  = "labbit_db"
  username = "labbit_user"
  port     = 5432

  # 01-network에서 생성한 DB 전용 서브넷 사용
  db_subnet_group_name   = var.db_subnet_group_name
  vpc_security_group_ids = var.vpc_security_group_ids

  # 비용 절감: 다중 AZ(이중화) 끄기
  multi_az = var.multi_az

  manage_master_user_password = false
  password                    = var.password

  # 삭제 보호 (운영에서는 필수지만, 지금은 런북 테스트(destroy)를 위해 꺼둡니다)
  deletion_protection              = var.deletion_protection
  skip_final_snapshot              = var.skip_final_snapshot
  final_snapshot_identifier_prefix = var.final_snapshot_identifier_prefix
}
