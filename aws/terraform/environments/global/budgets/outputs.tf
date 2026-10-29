output "sns_topic_arn" {
  description = "비용 알림 SNS 토픽 ARN"
  value       = aws_sns_topic.cost_alerts.arn
}

output "budget_name" {
  description = "생성된 AWS Budget 이름"
  value       = aws_budgets_budget.monthly_budget.name
}

output "anomaly_monitor_arn" {
  description = "Cost Anomaly Monitor ARN (Existing Reused)"
  value       = local.existing_anomaly_monitor_arn
}