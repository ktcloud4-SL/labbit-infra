output "bucket_id" {
  description = "생성된 S3 버킷의 이름(ID)"
  value       = aws_s3_bucket.this.id
}

output "bucket_arn" {
  description = "생성된 S3 버킷의 ARN (IAM 정책 연결 시 사용)"
  value       = aws_s3_bucket.this.arn
}