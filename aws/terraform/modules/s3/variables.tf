variable "bucket_name" {
  type        = string
  description = "생성할 S3 버킷의 고유 이름"
}

variable "enable_versioning" {
  type        = bool
  description = "버전 관리 활성화 여부 (tfstate 버킷은 true, 일반 로그 버킷은 비용 절감을 위해 false 권장)"
  default     = false
}

variable "force_destroy" {
  type        = bool
  description = "버킷 안에 파일이 있어도 terraform destroy 시 강제로 함께 삭제할지 여부 (테스트/정리용)"
  default     = false
}