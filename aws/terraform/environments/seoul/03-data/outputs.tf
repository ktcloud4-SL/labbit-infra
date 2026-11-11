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

output "source_handoff" {
  description = "Metadata after apply only. Verify actual RDS status/backup/encryption and TLS/ACK before Osaka replication. Not a G5/G6 verdict."
  value = var.source_dr_enabled ? {
    identifier                      = "labbit-seoul-rds"
    arn                             = module.rds.db_instance_arn
    resource_id                     = module.rds.db_instance_resource_id
    endpoint                        = module.rds.db_instance_endpoint
    engine_version_requested        = var.source_engine_version
    backup_retention_days_requested = var.source_backup_retention_days
    synthetic_only                  = true
    original_data_rpo               = "NOT_MEASURED"
    vpc_id                          = data.terraform_remote_state.network.outputs.vpc_id
    workload_security_group_id      = data.aws_security_group.source_nodes.id
    management_security_group_id    = aws_security_group.rds_management.id
    db_security_group_ids           = module.db_network_fence.security_group_ids
    management_connectivity         = var.db_management_enabled ? "NOT_VERIFIED_DEDICATED_SSM_ONLINE_TLS_AND_FENCING_REQUIRED" : "DEDICATED_MANAGEMENT_DISABLED"
    credential_secret_name          = aws_secretsmanager_secret.db_secret.name
    dsn_secret_name                 = aws_secretsmanager_secret.db_dsn.name
  } : null
}

output "valkey_endpoint" {
  description = "Seoul ElastiCache Valkey Serverless primary endpoint address"
  value       = try(aws_elasticache_serverless_cache.valkey.endpoint[0].address, null)
}

output "valkey_port" {
  description = "Seoul ElastiCache Valkey Serverless primary endpoint port"
  value       = try(aws_elasticache_serverless_cache.valkey.endpoint[0].port, 6379)
}

output "valkey_user_group_id" {
  description = "Seoul ElastiCache Valkey User Group ID"
  value       = aws_elasticache_user_group.valkey.user_group_id
}

output "valkey_password_secret_name" {
  description = "AWS Secrets Manager secret name for Valkey auth password"
  value       = aws_secretsmanager_secret.valkey_password.name
}

output "valkey_peer_secret_name" {
  description = "AWS Secrets Manager secret name for Backend peer-to-peer shared secret"
  value       = aws_secretsmanager_secret.valkey_peer_secret.name
}

