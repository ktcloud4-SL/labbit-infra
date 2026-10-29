variable "source_backup_retention_days" {
  description = "DR source backup activation requires approved source change window; 0 preserves current state."
  type        = number
  default     = 0
  validation {
    condition     = var.source_backup_retention_days >= 0 && var.source_backup_retention_days <= 35 && floor(var.source_backup_retention_days) == var.source_backup_retention_days
    error_message = "Use 0..35 whole days; approve a positive value before creating a replica."
  }
}
