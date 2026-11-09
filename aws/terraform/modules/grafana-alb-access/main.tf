variable "allowed_cidrs" {
  description = "Approved IPv4 /32 entries. Empty disables the public Grafana rule; values come from persistent SSM, never EKS API CIDRs."
  type        = list(string)
  default     = []
  validation {
    condition     = length(var.allowed_cidrs) <= 3 && length(distinct(var.allowed_cidrs)) == length(var.allowed_cidrs) && alltrue([for cidr in var.allowed_cidrs : can(cidrnetmask(cidr)) && endswith(cidr, "/32")])
    error_message = "Use at most three distinct approved IPv4 /32 addresses (host + path + source-IP <= 5 ALB evaluations); no wide or IPv6 CIDRs."
  }
}

locals {
  enabled = length(var.allowed_cidrs) > 0
  action  = "grafana-allowlisted"
  annotations = local.enabled ? {
    "alb.ingress.kubernetes.io/actions.${local.action}" = jsonencode({
      type          = "forward"
      forwardConfig = { targetGroups = [{ serviceName = "istio-ingressgateway", servicePort = 80, weight = 1 }] }
    })
    "alb.ingress.kubernetes.io/conditions.${local.action}" = jsonencode([
      { field = "source-ip", sourceIpConfig = { values = var.allowed_cidrs } }
    ])
  } : {}
}

output "enabled" { value = local.enabled }
output "annotations" { value = local.annotations }
output "host" { value = "grafana.jinnythecloud.cloud" }
output "action_service_name" { value = local.action }
