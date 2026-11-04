# aws/terraform/modules/rds/outputs.tf
output "db_instance_endpoint" {
  description = "RDS 연결 엔드포인트 (host:port)"
  value       = module.db.db_instance_endpoint
}

output "db_instance_address" {
  description = "RDS 호스트 주소"
  value       = module.db.db_instance_address
}

output "db_instance_arn" {
  value = module.db.db_instance_arn
}

output "db_instance_resource_id" {
  value = module.db.db_instance_resource_id
}
