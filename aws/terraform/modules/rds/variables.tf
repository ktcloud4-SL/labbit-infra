variable "backup_retention_days" {
  description = "Explicit DR source prerequisite. Default 0 preserves existing callers until an approved change."
  type        = number
  default     = 0
  validation {
    condition     = var.backup_retention_days >= 0 && var.backup_retention_days <= 35 && floor(var.backup_retention_days) == var.backup_retention_days
    error_message = "Use 0..35 whole days; DR replica source requires >0."
  }
}
variable "identifier" {
  type        = string
  description = "RDS 인스턴스의 고유 이름"
}

variable "db_subnet_group_name" {
  type        = string
  description = "01-network에서 생성된 DB 서브넷 그룹 이름"
}

variable "vpc_security_group_ids" {
  type        = list(string)
  description = "RDS에 연결할 보안 그룹(SG) ID 목록"
}

variable "password" {
  type        = string
  description = "PostgreSQL 최고 관리자(labbitadmin) 비밀번호"
  sensitive   = true
}

variable "multi_az" {
  type        = bool
  description = "다중 AZ(고가용성) 활성화 여부 (평소 비용 절감을 위해 기본값 false, G3/G4 검증 시 true)"
  default     = false
}

variable "engine_version" {
  type        = string
  description = "PostgreSQL 엔진 버전 (기본값 16.9)"
  default     = "16.9"
}

variable "deletion_protection" {
  type    = bool
  default = false
}

variable "storage_type" {
  type    = string
  default = null
}

variable "skip_final_snapshot" {
  type    = bool
  default = true
}

variable "final_snapshot_identifier_prefix" {
  type    = string
  default = null
}

variable "auto_minor_version_upgrade" {
  type    = bool
  default = true
}
