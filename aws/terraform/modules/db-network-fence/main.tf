terraform {
  required_version = ">= 1.15.0, < 2.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

variable "vpc_id" { type = string }
variable "normal_security_group_ids" {
  type = list(string)
  validation {
    condition     = length(var.normal_security_group_ids) > 0 && alltrue([for id in var.normal_security_group_ids : can(regex("^sg-[0-9a-f]{8}([0-9a-f]{9})?$", id))])
    error_message = "Provide the current normal RDS SG list."
  }
}
variable "quarantine" {
  description = "Null preserves normal access. Explicit non-null input is a proposed network fence, not proof of Single Writer."
  type = object({
    run_id                      = string
    approval_reference          = string
    admin_security_group_ids    = set(string)
    workload_security_group_ids = set(string)
  })
  default = null
  validation {
    condition = var.quarantine == null ? true : (
      can(regex("^[a-z0-9][a-z0-9-]{2,39}$", var.quarantine.run_id)) &&
      length(trimspace(var.quarantine.approval_reference)) > 0 &&
      length(var.quarantine.admin_security_group_ids) > 0 &&
      length(var.quarantine.workload_security_group_ids) > 0 &&
      alltrue([for id in setunion(var.quarantine.admin_security_group_ids, var.quarantine.workload_security_group_ids) : can(regex("^sg-[0-9a-f]{8}([0-9a-f]{9})?$", id))]) &&
      length(setintersection(var.quarantine.admin_security_group_ids, var.quarantine.workload_security_group_ids)) == 0 &&
      length(setintersection(var.quarantine.admin_security_group_ids, toset(var.normal_security_group_ids))) == 0
    )
    error_message = "Quarantine requires a run ID, approval reference, valid nonempty dedicated admin/workload SG lists with no overlap or normal SG reuse."
  }
}

data "aws_security_group" "admin" {
  for_each = var.quarantine == null ? toset([]) : var.quarantine.admin_security_group_ids
  id       = each.value
}

resource "aws_security_group" "quarantine" {
  count       = var.quarantine == null ? 0 : 1
  name_prefix = "labbit-db-quarantine-"
  description = "DR temporary DB admin access only; existing sessions require separate fencing"
  vpc_id      = var.vpc_id
  dynamic "ingress" {
    for_each = var.quarantine == null ? toset([]) : var.quarantine.admin_security_group_ids
    content {
      description     = "Dedicated approved DR administration"
      from_port       = 5432
      to_port         = 5432
      protocol        = "tcp"
      security_groups = [ingress.value]
    }
  }
  # Preserve outbound behavior while the managed replication path is verified.
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = { Purpose = "dr-db-quarantine", RunID = var.quarantine.run_id }
  lifecycle {
    create_before_destroy = true
    precondition {
      condition     = alltrue([for sg in data.aws_security_group.admin : sg.vpc_id == var.vpc_id])
      error_message = "Dedicated administration SGs must belong to the source DB VPC."
    }
  }
}

output "security_group_ids" {
  value = var.quarantine == null ? var.normal_security_group_ids : [aws_security_group.quarantine[0].id]
}
output "network_mode" {
  value = var.quarantine == null ? "normal" : "quarantined"
}
