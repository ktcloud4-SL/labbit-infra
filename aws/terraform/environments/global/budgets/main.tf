data "aws_caller_identity" "current" {}

# 1. 비용 알림용 SNS 토픽 (저장 중 암호화 적용)
resource "aws_sns_topic" "cost_alerts" {
  name              = "labbit-cost-alerts-topic"
  # kms_master_key_id = "alias/aws/sns" # AWS 관리형 KMS 키를 통한 전송/저장 중 암호화
}

# 2. SNS 토픽 정책 (Confused Deputy 방지를 위한 aws:SourceAccount 조건 적용)
resource "aws_sns_topic_policy" "cost_alerts_policy" {
  arn = aws_sns_topic.cost_alerts.arn

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AWSBudgetsPublish"
        Effect    = "Allow"
        Principal = { Service = "budgets.amazonaws.com" }
        Action    = "SNS:Publish"
        Resource  = aws_sns_topic.cost_alerts.arn
        Condition = {
          StringEquals = {
            "aws:SourceAccount" = data.aws_caller_identity.current.account_id
          }
          ArnLike = {
            "aws:SourceArn" = "arn:aws:budgets::${data.aws_caller_identity.current.account_id}:*"
          }
        }
      },
      {
        Sid       = "CostAnomalyDetectionPublish"
        Effect    = "Allow"
        Principal = { Service = "costalerts.amazonaws.com" }
        Action    = "SNS:Publish"
        Resource  = aws_sns_topic.cost_alerts.arn
        Condition = {
          StringEquals = {
            "aws:SourceAccount" = data.aws_caller_identity.current.account_id
          }
        }
      }
    ]
  })
}

# 3. 이메일 구독 (SNS ➔ 이메일)
resource "aws_sns_topic_subscription" "email_sub" {
  topic_arn = aws_sns_topic.cost_alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# 4. AWS Budgets ($110 월 예산, 알림 3단계)
resource "aws_budgets_budget" "monthly_budget" {
  name              = "labbit-monthly-budget"
  budget_type       = "COST"
  limit_amount      = var.budget_amount
  limit_unit        = "USD"
  time_unit         = "MONTHLY"
  time_period_start = "2026-10-01_00:00"

  # 1) Actual 80% 조기 경보 ($88)
  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 80
    threshold_type            = "PERCENTAGE"
    notification_type         = "ACTUAL"
    subscriber_sns_topic_arns = [aws_sns_topic.cost_alerts.arn]
  }

  # 2) Actual 100% 위험 경보 ($110)
  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 100
    threshold_type            = "PERCENTAGE"
    notification_type         = "ACTUAL"
    subscriber_sns_topic_arns = [aws_sns_topic.cost_alerts.arn]
  }

  # 3) Forecasted 100% 월말 초과 예측 경보
  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 100
    threshold_type            = "PERCENTAGE"
    notification_type         = "FORECASTED"
    subscriber_sns_topic_arns = [aws_sns_topic.cost_alerts.arn]
  }

  depends_on = [aws_sns_topic_policy.cost_alerts_policy]
}

# 5. 기존에 이미 존재하는 기본 모니터 ARN 동적 생성 (AWS 계정당 1개 제한 준수)
locals {
  existing_anomaly_monitor_arn = "arn:aws:ce::${data.aws_caller_identity.current.account_id}:anomalymonitor/${var.existing_anomaly_monitor_id}"
}

# 6. Cost Anomaly Subscription ($10 초과 시 즉시 알림)
resource "aws_ce_anomaly_subscription" "cost_anomaly_sub" {
  name      = "labbit-cost-anomaly-subscription"
  frequency = "IMMEDIATE"

  monitor_arn_list = [
    local.existing_anomaly_monitor_arn
  ]

  subscriber {
    type    = "SNS"
    address = aws_sns_topic.cost_alerts.arn
  }

  threshold_expression {
    dimension {
      key           = "ANOMALY_TOTAL_IMPACT_ABSOLUTE"
      values        = [var.anomaly_threshold_amount]
      match_options = ["GREATER_THAN_OR_EQUAL"]
    }
  }

  depends_on = [aws_sns_topic_policy.cost_alerts_policy]
}
