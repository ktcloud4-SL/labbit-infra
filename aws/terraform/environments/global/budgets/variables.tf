variable "budget_amount" {
  type        = string
  description = "월간 총 예산 한도 (USD)"
  default     = "110"
}

variable "anomaly_threshold_amount" {
  type        = string
  description = "이상 비용 탐지 최소 영향 금액 ($)"
  default     = "10"
}

variable "alert_email" {
  type        = string
  description = "비용 알림을 수신할 이메일 주소"

  validation {
    condition     = can(regex("^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$", var.alert_email))
    error_message = "유효한 이메일 주소 형식이어야 합니다."
  }
}

variable "existing_anomaly_monitor_id" {
  type        = string
  description = "AWS 계정 내 이미 존재하는 Cost Anomaly Monitor UUID (계정당 1개 제한 재사용)"
  default     = "9137e638-cc05-421d-98bf-c3151aa25b6f"
}
