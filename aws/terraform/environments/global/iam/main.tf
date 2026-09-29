provider "aws" {
  region = "ap-northeast-2" # IAM은 글로벌 서비스지만 프로바이더 설정 시 리전이 필요합니다.
}

locals {
  # 8명의 관리자 계정 이름입니다. (실제 팀원 이름 등으로 자유롭게 변경하세요)
  admin_users = [
    "admin1", "admin2", "admin3", "admin4",
    "admin5", "admin6", "admin7", "admin8"
  ]
}

# 1. 인프라 관리자(최고 권한) 그룹 생성
module "iam_group" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-group-with-policies"
  version = "~> 5.0"

  name = "infra-admin-group"

  # 사용자 스스로 비밀번호 변경 및 MFA 설정을 할 수 있도록 기본 권한 부여
  attach_iam_self_management_policy = true 

  # 최고 관리자 권한 연결
  custom_group_policy_arns = [
    "arn:aws:iam::aws:policy/AdministratorAccess",
  ]
}

# 2. 8명의 계정 일괄 생성
module "iam_user" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-user"
  version = "~> 5.0"

  for_each = toset(local.admin_users)

  name          = each.value
  force_destroy = true # 나중에 계정 삭제 시 충돌을 방지하기 위해 강제 삭제 옵션 켬

  # 콘솔(웹) 로그인을 위한 비밀번호 자동 생성
  create_iam_user_login_profile = true
  
  # 초기에는 프로그래매틱 액세스(CLI) 키를 발급하지 않음 (필요 시 개별 발급 권장)
  create_iam_access_key         = false
  
  # 첫 로그인 시 반드시 비밀번호를 변경하도록 강제
  password_reset_required       = true
}

# 3. 생성된 사용자들을 인프라 관리자 그룹에 추가
resource "aws_iam_user_group_membership" "admin_membership" {
  for_each = toset(local.admin_users)

  user = module.iam_user[each.key].iam_user_name
  
  groups = [
    module.iam_group.group_name
  ]
}
