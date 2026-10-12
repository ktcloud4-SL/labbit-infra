output "route53_name_servers" {
  description = "도메인 구매 사이트에 등록할 AWS 네임서버 4개"
  value       = data.aws_route53_zone.main.name_servers
}