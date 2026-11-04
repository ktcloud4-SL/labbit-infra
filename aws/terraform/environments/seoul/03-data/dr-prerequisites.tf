variable "source_backup_retention_days" {
  description = "DR source backup activation requires approved source change window; 0 preserves current state."
  type        = number
  default     = 0
  validation {
    condition     = var.source_backup_retention_days >= 0 && var.source_backup_retention_days <= 35 && floor(var.source_backup_retention_days) == var.source_backup_retention_days
    error_message = "Use 0..35 whole days; approve a positive value before creating a replica."
  }
}

variable "source_dr_enabled" {
  description = "Opt-in synthetic DR source settings. Candidate settings are not execution approval."
  type        = bool
  default     = false
}

variable "source_storage_type" {
  description = "Null preserves existing provider default; the DR candidate explicitly chooses gp3."
  type        = string
  default     = null
  validation {
    condition     = var.source_storage_type == null ? true : contains(["gp2", "gp3"], var.source_storage_type)
    error_message = "Use reviewed gp2/gp3 storage."
  }
}

variable "source_engine_version" {
  description = "Existing default16.9 preserved; the new source review candidate explicitly selects16.15."
  type        = string
  default     = "16.9"
  validation {
    condition     = can(regex("^16\\.[0-9]+$", var.source_engine_version))
    error_message = "Use an explicitly reviewed PostgreSQL16 minor version."
  }
}

variable "source_deletion_protection" {
  description = "Keep true for the DR run. Approved cleanup may set false while preserving DR backup/version/final snapshot settings."
  type        = bool
  default     = true
}

variable "source_final_snapshot_prefix" {
  description = "Stable unique final snapshot prefix for this synthetic run, required when DR protection is enabled."
  type        = string
  default     = null
  validation {
    condition = var.source_final_snapshot_prefix == null ? true : (
      can(regex("^[a-z][a-z0-9-]{0,98}[a-z0-9]$", var.source_final_snapshot_prefix)) &&
      !strcontains(var.source_final_snapshot_prefix, "--")
    )
    error_message = "Use a valid lowercase RDS snapshot identifier, no double/trailing hyphens."
  }
}

resource "terraform_data" "source_dr_guard" {
  input = var.source_dr_enabled
  lifecycle {
    precondition {
      condition     = !var.source_dr_enabled || var.source_backup_retention_days > 0
      error_message = "A DR source requires automated backups >0; the reviewed deployment candidate uses7 days."
    }
    precondition {
      condition     = !var.source_dr_enabled || var.source_final_snapshot_prefix != null
      error_message = "A protected DR source requires an explicit final snapshot identifier."
    }
  }
}
