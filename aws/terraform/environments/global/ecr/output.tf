output "ecr_repository_urls" {
  description = "생성된 서울 ECR 저장소 주소 (backend, web)"
  value       = { for k, v in aws_ecr_repository.repos : k => v.repository_url }
}

output "github_actions_ecr_role_arn" {
  description = "GitHub Actions 워크플로우에 복사해서 넣을 IAM Role ARN"
  value       = aws_iam_role.github_actions_ecr.arn
}