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

