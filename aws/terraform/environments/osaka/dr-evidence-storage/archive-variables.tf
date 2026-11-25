variable "enable_archive" {
  description = "Separate opt-in: three Archive-only roles and policy extension. Never executes collection or uploads."
  type        = bool
  default     = false
  nullable    = false
  validation {
    condition     = !var.enable_archive || var.provision_storage
    error_message = "Archive opt-in requires the separately reviewed storage creation plan."
  }
}

variable "archive_id" {
  description = "Source trial identity, e.g. slack-2a-20261112-f37f853a; not the synthetic storage trial_id."
  type        = string
  default     = null
  validation {
    condition     = var.archive_id == null ? !var.enable_archive : can(regex("^[a-z0-9][a-z0-9_-]{0,47}$", var.archive_id))
    error_message = "Archive requires an explicit 1-48 character source identity without paths or wildcards."
  }
}

variable "archive_collection_id" {
  description = "New immutable collection identity, also scopes role names. Do not reuse for a changed collection."
  type        = string
  default     = null
  validation {
    condition     = var.archive_collection_id == null ? !var.enable_archive : can(regex("^[a-z0-9][a-z0-9_-]{0,31}$", var.archive_collection_id))
    error_message = "Archive requires an explicit 1-32 character collection identity without paths or wildcards."
  }
}

variable "archive_principals" {
  description = "Exact same-account trust targets; QA distinct from collector/writer. Collector and writer may be the same human via separate roles."
  type = object({
    collector = set(string)
    writer    = set(string)
    qa_reader = set(string)
  })
  default = null
  validation {
    condition = var.archive_principals == null ? !var.enable_archive : (
      alltrue([for principals in values(var.archive_principals) : length(principals) > 0 && alltrue([
        for arn in principals : can(regex("^arn:aws:iam::${var.account_id}:(role|user)/[A-Za-z0-9_+=,.@-]+(/[A-Za-z0-9_+=,.@-]+)*$", arn)) && arn != "arn:aws:iam::${var.account_id}:role/labbit-dr-slack-trial-sender"
      ])]) && length(setintersection(var.archive_principals.qa_reader, setunion(var.archive_principals.collector, var.archive_principals.writer))) == 0
    )
    error_message = "Exact nonempty IAM principals required; no root/session/wildcards/foreign account/Slack sender, and no QA/executor overlap."
  }
}

variable "archive_approval_references" {
  description = "Non-secret review references only; not authenticated approvals or execution switches."
  type = object({
    infrastructure   = string
    read_collection  = string
    upload           = string
    qa_owner         = string
    budget_retention = string
  })
  default = null
  validation {
    condition = var.archive_approval_references == null ? !var.enable_archive : alltrue([
      for ref in values(var.archive_approval_references) : try(length(trimspace(ref)) > 0 && length(ref) <= 256, false)
    ])
    error_message = "Archive needs nonempty infrastructure/read/upload/QA-owner/budget-retention review references."
  }
}

variable "enable_archive_qa_inventory" {
  description = "Optional exact-prefix ListBucketVersions for Archive QA; no whole-bucket listing."
  type        = bool
  default     = false
  nullable    = false
}
