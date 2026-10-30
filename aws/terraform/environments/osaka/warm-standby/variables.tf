variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "An explicit approved AWS account ID is required."
  }
}
variable "name" {
  type    = string
  default = "labbit-osaka"
  validation {
    condition     = can(regex("^labbit-osaka(-[a-z0-9]+)*$", var.name)) && length(var.name) <= 43
    error_message = "Names must be scoped to labbit-osaka."
  }
}
variable "cluster_admin_role_arns" {
  type = set(string)
  validation {
    condition     = length(var.cluster_admin_role_arns) > 0 && alltrue([for a in var.cluster_admin_role_arns : can(regex("^arn:aws:iam::${var.account_id}:role/[A-Za-z0-9+=,.@_/-]+$", a))])
    error_message = "Supply stable same-account IAM role ARNs for Kubernetes bootstrap access; never STS sessions."
  }
}
variable "network" {
  description = "Approved non-overlapping Osaka CIDRs and AZs; no operational defaults."
  type = object({
    cidr     = string
    azs      = list(string)
    public   = list(string)
    private  = list(string)
    database = list(string)
  })
  validation {
    condition     = length(var.network.azs) >= 2 && length(distinct(var.network.azs)) == length(var.network.azs) && alltrue([for az in var.network.azs : can(regex("^ap-northeast-3[a-z]$", az))]) && alltrue([for xs in [var.network.public, var.network.private, var.network.database] : length(xs) == length(var.network.azs)])
    error_message = "At least two distinct Osaka AZs with matching subnet lists are required."
  }
  validation {
    condition     = alltrue([for c in concat([var.network.cidr], var.network.public, var.network.private, var.network.database) : can(cidrnetmask(c))])
    error_message = "All network values must be valid IPv4 CIDRs."
  }

}
variable "single_nat_gateway" {
  description = "Explicit approved cost/availability choice."
  type        = bool
}
variable "cluster_version" { type = string }
variable "whitelist_ips" {
  type = list(string)
  validation {
    condition     = length(var.whitelist_ips) > 0 && alltrue([for c in var.whitelist_ips : can(cidrnetmask(c)) && !endswith(c, "/0")])
    error_message = "EKS API requires explicit IPv4 allowlists, never /0."
  }
  validation {
    # Upper bound also fails closed for overlapping oversized CIDR collections.
    condition     = try(sum([for c in var.whitelist_ips : pow(2, 32 - tonumber(split("/", c)[1]))]) < pow(2, 32), false)
    error_message = "Combined EKS API IPv4 ranges must not cover a whole Internet-sized address budget."
  }
}
variable "kms_key_administrators" {
  type = list(string)
  validation {
    condition     = length(var.kms_key_administrators) > 0 && alltrue([for a in var.kms_key_administrators : can(regex("^arn:aws:iam::[0-9]{12}:role/", a))])
    error_message = "Explicit stable KMS administrator role ARNs are required."
  }
}
variable "node_group_configs" {
  description = "Explicit reviewed sizes for existing EKS module groups. No Seoul defaults."
  type        = map(object({ min_size = number, max_size = number, desired_size = number }))
  validation {
    condition     = toset(keys(var.node_group_configs)) == toset(["platform", "service", "observability", "gitops"]) && alltrue([for g in values(var.node_group_configs) : g.min_size >= 0 && g.min_size <= g.desired_size && g.desired_size <= g.max_size && floor(g.min_size) == g.min_size && floor(g.max_size) == g.max_size && floor(g.desired_size) == g.desired_size])
    error_message = "Provide all four known groups with integer min <= desired <= max."
  }
  validation {
    condition     = try(var.node_group_configs["platform"].desired_size >= 1 && var.node_group_configs["service"].desired_size >= 1 && var.node_group_configs["gitops"].desired_size >= 1, false)
    error_message = "Warm Standby needs nonzero platform, gitops and service capacity."
  }
}
variable "source_db_identifier" { type = string }
variable "replica_instance_class" { type = string }
variable "replica_multi_az" { type = bool }
variable "replica_kms_key_arn" {
  type = string
  validation {
    condition     = can(regex("^arn:aws:kms:ap-northeast-3:[0-9]{12}:key/", var.replica_kms_key_arn))
    error_message = "Replica encryption requires an Osaka KMS key ARN."
  }
}
variable "backup_retention_days" {
  type = number
  validation {
    condition     = var.backup_retention_days >= 1 && var.backup_retention_days <= 35 && floor(var.backup_retention_days) == var.backup_retention_days
    error_message = "Backup retention must be 1..35 whole days."
  }
}
variable "final_snapshot_identifier" {
  description = "Unique approved snapshot identifier for the eventual explicit decommission."
  type        = string
  validation {
    condition     = can(regex("^labbit-osaka-[a-z0-9]+(-[a-z0-9]+)*$", var.final_snapshot_identifier))
    error_message = "Use a unique Osaka-scoped final snapshot identifier."
  }
}
variable "backend_secret_arn" {
  description = "Existing Osaka DSN Secret ARN; never pass/read the value through Terraform."
  type        = string
  validation {
    condition     = can(regex("^arn:aws:secretsmanager:ap-northeast-3:[0-9]{12}:secret:", var.backend_secret_arn))
    error_message = "Backend Secret must be an Osaka ARN."
  }
}
variable "backend_secret_kms_key_arn" {
  type = string
  validation {
    condition     = can(regex("^arn:aws:kms:ap-northeast-3:[0-9]{12}:key/", var.backend_secret_kms_key_arn))
    error_message = "Secret decryption requires the approved Osaka KMS key ARN."
  }
  validation {
    condition     = var.backend_secret_kms_key_arn != var.replica_kms_key_arn
    error_message = "Use distinct Osaka keys for the Backend Secret and RDS replica."
  }
}
variable "backend_namespace" {
  type = string
  validation {
    condition     = length(var.backend_namespace) <= 63 && can(regex("^[a-z0-9]([-a-z0-9]*[a-z0-9])?$", var.backend_namespace)) && !contains(["default", "kube-system", "kube-public", "kube-node-lease", "argocd", "istio-system"], var.backend_namespace)
    error_message = "Use a dedicated application namespace, never a system/admin namespace."
  }
}
variable "backend_service_account" {
  type    = string
  default = "osaka-backend"
  validation {
    condition     = length(var.backend_service_account) <= 63 && can(regex("^[a-z0-9]([-a-z0-9]*[a-z0-9])?$", var.backend_service_account))
    error_message = "Use a valid scoped Kubernetes ServiceAccount name."
  }
}
