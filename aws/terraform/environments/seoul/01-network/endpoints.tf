# aws/terraform/environments/seoul/01-network/endpoints.tf

# ------------------------------------------------------------------
# AWS 내부 백본망으로 직결하여 NAT 데이터 전송 비용 절감 및 대역폭 향상
# ------------------------------------------------------------------
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = module.seoul_vpc.vpc_id
  service_name      = "com.amazonaws.ap-northeast-2.s3"
  vpc_endpoint_type = "Gateway"

  # Private Subnet 라우팅 테이블에 S3 엔드포인트 자동 연결
  route_table_ids = module.seoul_vpc.private_route_table_ids

  tags = {
    Name        = "labbit-seoul-s3-endpoint"
    Environment = "seoul"
    ManagedBy   = "Terraform"
  }
}
