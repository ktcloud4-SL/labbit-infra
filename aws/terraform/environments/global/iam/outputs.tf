output "admin_user_passwords" {
  description = "초기 생성된 관리자 계정들의 임시 비밀번호 (팀원들에게 1회성으로 전달 후 변경 권장)"
  value = {
    for k, v in module.iam_user : k => v.iam_user_login_profile_password
  }
  sensitive = true
}
