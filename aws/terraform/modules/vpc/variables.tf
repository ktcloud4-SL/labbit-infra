variable "vpc_name" {
  description = "VPC의 이름"
  type        = string
}

variable "cidr_block" {
  description = "VPC 전체 CIDR 대역"
  type        = string
}

variable "azs" {
  description = "사용할 가용 영역(AZ) 목록"
  type        = list(string)
}

variable "public_subnets" {
  description = "Public Subnet CIDR 목록"
  type        = list(string)
}

variable "private_subnets" {
  description = "EKS용 Private Subnet CIDR 목록"
  type        = list(string)
}

variable "database_subnets" {
  description = "RDS용 Database Subnet CIDR 목록"
  type        = list(string)
}
variable "single_nat_gateway" {
  description = "Single NAT cost/availability choice; existing callers preserve their behavior."
  type        = bool
  default     = true
}
