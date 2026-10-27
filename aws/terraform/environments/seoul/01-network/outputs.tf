output "vpc_id" {
  value = module.seoul_vpc.vpc_id
}

output "public_subnets" {
  value = module.seoul_vpc.public_subnets
}

output "private_subnets" {
  value = module.seoul_vpc.private_subnets
}

output "database_subnets" {
  value = module.seoul_vpc.database_subnets
}

output "database_subnet_group_name" {
  value = module.seoul_vpc.database_subnet_group_name
}

output "private_route_table_ids" {
  description = "EKS Private 서브넷 라우팅 테이블 ID 목록"
  value       = module.seoul_vpc.private_route_table_ids
}

output "s3_vpc_endpoint_id" {
  description = "생성된 S3 VPC Gateway Endpoint ID"
  value       = aws_vpc_endpoint.s3.id
}
