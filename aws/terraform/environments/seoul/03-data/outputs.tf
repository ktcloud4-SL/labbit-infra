output "rds_endpoint" {
  description = "Seoul RDS PostgreSQL 엔드포인트"
  value       = module.rds.db_instance_endpoint
}

output "loki_s3_bucket_name" {
  description = "Loki 로그 저장용 S3 버킷 이름 (LBT-146 연동용)"
  value       = module.loki_s3.bucket_id
}

output "tempo_s3_bucket_name" {
  description = "Tempo 트레이스 저장용 S3 버킷 이름 (LBT-106 연동용)"
  value       = module.tempo_s3.bucket_id
}