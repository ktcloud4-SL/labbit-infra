output "client_id" {
  description = "EKS용 OIDC 클라이언트 식별자. 장기 비밀값이 아니다."
  value       = tailscale_federated_identity.operator.id
}

output "audience" {
  description = "Tailscale이 생성한 audience. Operator가 단기 서비스 계정 토큰을 요청할 때 사용한다."
  value       = tailscale_federated_identity.operator.audience
}
