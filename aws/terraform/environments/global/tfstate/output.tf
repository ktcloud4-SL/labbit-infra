output "tfstate_bucket_id" {
  description = "테라폼 상태 파일 저장용 S3 버킷 이름"
  value       = module.tfstate_bucket.bucket_id
}

output "tfstate_bucket_arn" {
  description = "테라폼 상태 파일 저장용 S3 버킷 ARN"
  value       = module.tfstate_bucket.bucket_arn
}