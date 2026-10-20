output "route53_name_servers" {
  description = "도메인 구매 사이트에 등록할 AWS 네임서버 4개"
  value       = data.aws_route53_zone.main.name_servers # data. 제거
}

output "route53_zone_id" {
  description = "Route53 Hosted Zone ID"
  value       = data.aws_route53_zone.main.zone_id
}
output "acm_certificate_arn" {
  description = "Ingress ALB HTTPS 리스너에 등록할 ACM 인증서 ARN"
  value       = aws_acm_certificate_validation.cert.certificate_arn
}
output "waf_web_acl_arn" {
  description = "AWS WAF Web ACL ARN for Ingress / ALB Association"
  value       = aws_wafv2_web_acl.alb_waf.arn
}