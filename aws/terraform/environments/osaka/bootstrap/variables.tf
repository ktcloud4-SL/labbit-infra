variable "bootstrap_role_arn" {
  description = "Same stable role authorized by foundation EKS access entry. AWS exec must assume it explicitly."
  type        = string
  validation {
    condition     = can(regex("^arn:aws:iam::${var.account_id}:role/[A-Za-z0-9+=,.@_/-]+$", var.bootstrap_role_arn))
    error_message = "Use a same-account stable role authorized for this cluster."
  }
}
variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "Supply the approved AWS account ID."
  }
}
variable "cluster_name" {
  type = string
  validation {
    condition     = can(regex("^[a-zA-Z0-9][a-zA-Z0-9_-]{0,58}$", var.cluster_name)) && strcontains(var.cluster_name, "osaka")
    error_message = "Use an Osaka-specific EKS name (also fits the IAM role name)."
  }
}
variable "cluster_endpoint" {
  type = string
  validation {
    condition     = can(regex("^https://[A-Za-z0-9.-]+\\.ap-northeast-3\\.eks\\.amazonaws\\.com$", var.cluster_endpoint))
    error_message = "Supply the Osaka EKS endpoint from the foundation output."
  }
}
variable "cluster_ca_data" {
  type = string
  validation {
    condition     = can(regex("BEGIN CERTIFICATE", base64decode(var.cluster_ca_data)))
    error_message = "Supply the base64 PEM CA from the same cluster."
  }
}
variable "vpc_id" {
  type = string
  validation {
    condition     = can(regex("^vpc-[a-f0-9]+$", var.vpc_id))
    error_message = "Supply the Osaka VPC ID."
  }
}
variable "backend_namespace" {
  type    = string
  default = "labbit"
  validation {
    condition     = can(regex("^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$", var.backend_namespace)) && !contains(["kube-system", "kube-public", "kube-node-lease", "argocd", "istio-system", "default"], var.backend_namespace)
    error_message = "Use a dedicated backend namespace, matching foundation Pod Identity."
  }
}
variable "backend_service_account" {
  type    = string
  default = "osaka-backend"
  validation {
    condition     = can(regex("^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$", var.backend_service_account))
    error_message = "Use a valid service account matching foundation Pod Identity."
  }
}
variable "backend_secret_arn" {
  type = string
  validation {
    condition     = can(regex("^arn:aws:secretsmanager:ap-northeast-3:[0-9]{12}:secret:[A-Za-z0-9/_+=.@-]+$", var.backend_secret_arn)) && try(split(":", var.backend_secret_arn)[4] == var.account_id, false)
    error_message = "Use the exact foundation-authorized Osaka Secret ARN in this account."
  }
}
