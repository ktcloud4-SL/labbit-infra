variable "cluster_admin_role_arns" {
  description = "Explicit stable bootstrap/admin roles. Empty preserves existing callers."
  type        = set(string)
  default     = []
}
variable "enable_ebs_csi" {
  type    = bool
  default = true
}
variable "node_max_pods" {
  type    = number
  default = null
  validation {
    condition     = var.node_max_pods == null ? true : var.node_max_pods == 17
    error_message = "Only the reviewed t3.medium 17-Pod profile is supported."
  }
}
variable "system_addon_overrides" {
  description = "Optional Osaka pinned add-on configuration; empty preserves existing callers."
  type        = map(object({ addon_version = string, configuration_values = string }))
  default     = {}
}
variable "compute_subnet_ids" {
  description = "Optional single-AZ worker placement; cluster networking still spans two AZs."
  type        = list(string)
  default     = null
}
variable "node_instance_types" {
  # One type per group on purpose. A managed node group with several types gets the smallest type's
  # maxPods on every node: platform ran t3.medium with ["t3.medium", "t3.small"] and was capped at 11 Pods
  # instead of 17 (observed 2026-11-18, launch template user data maxPods: 11).
  type    = object({ platform = list(string), service = list(string), observability = list(string), gitops = list(string) })
  default = { platform = ["t3.medium"], service = ["t3.small"], observability = ["t3.medium"], gitops = ["t3.medium"] }
}
variable "service_capacity_type" {
  type    = string
  default = "SPOT"
  validation {
    condition     = contains(["SPOT", "ON_DEMAND"], var.service_capacity_type)
    error_message = "Use SPOT or ON_DEMAND."
  }
}
variable "cluster_name" {
  type        = string
  description = "EKS 클러스터의 이름"
}

variable "cluster_version" {
  type        = string
  description = "쿠버네티스 버전 (예: 1.30)"
  default     = "1.30"
}

variable "vpc_id" {
  type        = string
  description = "클러스터가 배포될 VPC ID"
}

variable "subnet_ids" {
  type        = list(string)
  description = "워커 노드가 배포될 프라이빗 서브넷 ID 목록"
}

variable "environment" {
  type        = string
  description = "배포 환경 이름 (예: seoul, osaka)"
}

variable "kms_key_administrators" {
  description = "Explicit stable KMS administrator ARNs. Empty preserves the upstream default for existing callers; Seoul sets its team role."
  type        = list(string)
  default     = []
  nullable    = false
}

variable "ebs_csi_controller_configuration_values" {
  description = "Optional EKS add-on JSON containing only controller settings. Null preserves existing callers and the per-node CSI configuration."
  type        = string
  default     = null

  validation {
    condition = var.ebs_csi_controller_configuration_values == null ? true : try(
      length(keys(jsondecode(var.ebs_csi_controller_configuration_values))) == 1 &&
      contains(keys(jsondecode(var.ebs_csi_controller_configuration_values)), "controller"),
      false
    )
    error_message = "EBS CSI configuration must be a JSON object with only the controller key; do not restrict the node DaemonSet here."
  }
}

variable "whitelist_ips" {
  type        = list(string)
  description = "EKS API 서버에 접근 가능한 IP 목록"
}

variable "node_group_configs" {
  description = "환경별 노드 그룹 크기 설정"
  type = map(object({
    min_size     = number
    max_size     = number
    desired_size = number
  }))
  default = {
    platform      = { min_size = 1, max_size = 3, desired_size = 1 }
    service       = { min_size = 1, max_size = 4, desired_size = 1 }
    observability = { min_size = 0, max_size = 2, desired_size = 0 }
    gitops        = { min_size = 1, max_size = 2, desired_size = 1 }
  }
}
