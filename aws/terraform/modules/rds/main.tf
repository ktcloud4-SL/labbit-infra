module "db" {
  source  = "terraform-aws-modules/rds/aws"
  version = "~> 6.0"

  identifier     = var.identifier
  engine         = "postgres"
  engine_version = var.engine_version # 기본값 16.9 (로컬과 메이저 16 맞춤)
  family         = "postgres16"       # DB 파라미터 그룹 패밀리 (필수)
  major_engine_version = "16"         # 옵션 그룹 메이저 버전
  instance_class = "db.t3.micro"      # 예산 보호를 위한 최소 사양
  
  allocated_storage = 20
  
  db_name  = "labbit_db"
  username = "labbit_user"
  port     = 5432

  # 01-network에서 생성한 DB 전용 서브넷 사용
  db_subnet_group_name   = var.db_subnet_group_name
  vpc_security_group_ids = var.vpc_security_group_ids

  # 환경별 Multi-AZ 선택은 호출자가 명시한다.
  multi_az = var.multi_az

  manage_master_user_password = false
  password = var.password

  # 삭제 보호 (운영에서는 필수지만, 지금은 런북 테스트(destroy)를 위해 꺼둡니다)
  deletion_protection = false
  skip_final_snapshot = true
}
