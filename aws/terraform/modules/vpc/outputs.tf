output "vpc_id" {
  description = "생성된 VPC의 ID"
  value       = module.vpc.vpc_id
}

output "public_subnets" {
  description = "EKS가 배치될 Public 서브넷 ID 목록"
  value       = module.vpc.public_subnets
}

output "private_subnets" {
  description = "EKS가 배치될 Private 서브넷 ID 목록"
  value       = module.vpc.private_subnets
}

output "database_subnets" {
  description = "RDS가 배치될 Database 서브넷 ID 목록"
  value       = module.vpc.database_subnets
}

output "database_subnet_group_name" {
  description = "RDS 생성 시 필요한 DB 서브넷 그룹 이름"
  value       = module.vpc.database_subnet_group_name
}

output "private_route_table_ids" {
  description = "EKS Private 서브넷 라우팅 테이블 ID 목록"
  value       = module.vpc.private_route_table_ids
}
