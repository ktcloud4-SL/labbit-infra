output "dns_name" {
  description = "ALB의 퍼블릭 DNS 주소"
  value       = module.alb.dns_name
}

output "zone_id" {
  description = "ALB의 Route53 Zone ID"
  value       = module.alb.zone_id
}
