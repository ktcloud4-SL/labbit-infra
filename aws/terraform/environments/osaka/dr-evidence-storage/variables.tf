variable "provision_storage" {
  description = "Explicit creation opt-in after review. False is not a cleanup switch."
  type        = bool
  default     = false
  nullable    = false
}

variable "account_id" {
  type     = string
  default  = "299311846289"
  nullable = false
  validation {
    condition     = var.account_id == "299311846289"
    error_message = "This reviewed 2B root is restricted to the Labbit account 299311846289."
  }
}

variable "evidence_bucket_name" {
  type    = string
  default = null
  validation {
    condition = var.evidence_bucket_name == null ? !var.provision_storage : can(regex(
      "^labbit-osaka-dr-evidence-${var.account_id}(-[a-z0-9]+(-[a-z0-9]+)*)?$", var.evidence_bucket_name
    )) && length(var.evidence_bucket_name) <= 63
    error_message = "Creation needs an explicit new labbit-osaka-dr-evidence-ACCOUNT[-suffix] bucket, at most63 characters."
  }
}

variable "trial_id" {
  type    = string
  default = null
  validation {
    condition     = var.trial_id == null ? !var.provision_storage : can(regex("^[a-z0-9][a-z0-9_-]{0,31}$", var.trial_id))
    error_message = "Creation needs a new1-32 character lowercase Trial ID without paths, placeholders or wildcards."
  }
}

variable "writer_principal_arns" {
  type     = set(string)
  default  = []
  nullable = false
  validation {
    condition = (!var.provision_storage || length(var.writer_principal_arns) > 0) && alltrue([
      for arn in var.writer_principal_arns : can(regex("^arn:aws:iam::${var.account_id}:(role|user)/[A-Za-z0-9_+=,.@-]+(/[A-Za-z0-9_+=,.@-]+)*$", arn))
    ])
    error_message = "Creation needs exact same-account IAM user/role writer principals; no root, session, service or wildcard trust."
  }
}

variable "qa_reader_principal_arns" {
  type     = set(string)
  default  = []
  nullable = false
  validation {
    condition = (!var.provision_storage || length(var.qa_reader_principal_arns) > 0) && alltrue([
      for arn in var.qa_reader_principal_arns : can(regex("^arn:aws:iam::${var.account_id}:(role|user)/[A-Za-z0-9_+=,.@-]+(/[A-Za-z0-9_+=,.@-]+)*$", arn))
    ]) && length(setintersection(var.writer_principal_arns, var.qa_reader_principal_arns)) == 0
    error_message = "QA needs exact same-account IAM user/role principals distinct from every writer principal."
  }
}

variable "enable_qa_inventory" {
  description = "Optional ListObjectVersions access; caller must send the exact Trial prefix with trailing slash."
  type        = bool
  default     = false
  nullable    = false
}

variable "approval_references" {
  description = "Non-secret records of creation, role-owner acceptance and budget/retention approval. Strings are references, not proof or authorization."
  type = object({
    creation         = string
    owner_acceptance = string
    budget_retention = string
  })
  default = null
  validation {
    condition = var.approval_references == null ? !var.provision_storage : alltrue([
      for ref in values(var.approval_references) : try(length(trimspace(ref)) > 0 && length(ref) <= 256, false)
    ])
    error_message = "Creation needs nonempty, non-secret creation/owner-acceptance/budget-retention approval references."
  }
}
