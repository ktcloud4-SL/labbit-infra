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

variable "whitelist_ips" {                                                                                                                                                                              
    type        = list(string)                                                                                                                                                                            
    description = "EKS API 서버에 접근 가능한 IP 목록"                                                                                                                                                    
}       