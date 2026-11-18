# CloudWatch Alarm -> SNS -> Lambda -> Slack (shares labbit/seoul/alertmanager-slack)
# WAF alarms route to warning; ALB alarms route to critical.

variable "enable_alb_alarms" {
  type        = bool
  default     = true
  description = "labbit-seoul-alb CloudWatch Critical 알람 생성 여부 (ALB 미생성 초기 부트스트랩 시 false)"
}

data "aws_secretsmanager_secret" "alertmanager_slack" {
  name = "labbit/seoul/alertmanager-slack"
}

resource "aws_sns_topic" "alerts" {
  for_each = toset(["warning", "critical"])
  name     = "labbit-seoul-alerts-${each.key}"
}

data "aws_iam_policy_document" "alerts_sns_policy" {
  for_each = aws_sns_topic.alerts

  statement {
    sid     = "AllowCloudWatchAlarmsPublish"
    effect  = "Allow"
    actions = ["sns:Publish"]
    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }
    resources = [each.value.arn]
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_sns_topic_policy" "alerts" {
  for_each = aws_sns_topic.alerts
  arn      = each.value.arn
  policy   = data.aws_iam_policy_document.alerts_sns_policy[each.key].json
}

resource "aws_cloudwatch_log_group" "slack_notifier" {
  name              = "/aws/lambda/labbit-seoul-cloudwatch-slack-notifier"
  retention_in_days = 14
}

data "aws_iam_policy_document" "slack_notifier_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "slack_notifier" {
  name               = "labbit-seoul-cloudwatch-slack-notifier"
  description        = "Forward CloudWatch Alarm SNS events to Seoul Slack webhooks"
  assume_role_policy = data.aws_iam_policy_document.slack_notifier_assume.json
}

data "aws_iam_policy_document" "slack_notifier_policy" {
  statement {
    sid       = "ReadSeoulAlertmanagerSlackSecret"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [data.aws_secretsmanager_secret.alertmanager_slack.arn]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = ["ap-northeast-2"]
    }
  }

  statement {
    sid       = "WriteOwnCloudWatchLogs"
    effect    = "Allow"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.slack_notifier.arn}:*"]
  }
}

resource "aws_iam_role_policy" "slack_notifier" {
  name   = "labbit-seoul-cloudwatch-slack-notifier"
  role   = aws_iam_role.slack_notifier.id
  policy = data.aws_iam_policy_document.slack_notifier_policy.json
}

data "archive_file" "slack_notifier" {
  type        = "zip"
  source_file = "${path.module}/../../../../lambda/cloudwatch_slack_notifier/handler.py"
  output_path = "${path.module}/.terraform/cloudwatch_slack_notifier.zip"
}

resource "aws_lambda_function" "slack_notifier" {
  function_name    = "labbit-seoul-cloudwatch-slack-notifier"
  role             = aws_iam_role.slack_notifier.arn
  runtime          = "python3.12"
  architectures    = ["x86_64"]
  handler          = "handler.lambda_handler"
  filename         = data.archive_file.slack_notifier.output_path
  source_code_hash = data.archive_file.slack_notifier.output_base64sha256
  timeout          = 10
  memory_size      = 128

  environment {
    variables = {
      SLACK_SECRET_ID    = data.aws_secretsmanager_secret.alertmanager_slack.name
      CRITICAL_TOPIC_ARN = aws_sns_topic.alerts["critical"].arn
      WARNING_TOPIC_ARN  = aws_sns_topic.alerts["warning"].arn
    }
  }

  depends_on = [
    aws_iam_role_policy.slack_notifier,
    aws_cloudwatch_log_group.slack_notifier,
  ]
}

resource "aws_lambda_permission" "alerts_sns" {
  for_each      = aws_sns_topic.alerts
  statement_id  = "AllowExecutionFromSNS-${each.key}"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.slack_notifier.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = each.value.arn
}

resource "aws_sns_topic_subscription" "alerts_lambda" {
  for_each  = aws_sns_topic.alerts
  topic_arn = each.value.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.slack_notifier.arn

  depends_on = [aws_lambda_permission.alerts_sns]
}

# Seoul ALB Critical Alarms
data "aws_lb" "seoul_alb" {
  count = var.enable_alb_alarms ? 1 : 0
  name  = "labbit-seoul-alb"
}

locals {
  alb_critical_alarms = {
    elb_5xx = {
      alarm_name          = "labbit-seoul-alb-elb-5xx"
      metric_name         = "HTTPCode_ELB_5XX_Count"
      statistic           = "Sum"
      period              = 60
      evaluation_periods  = 2
      threshold           = 5
      comparison_operator = "GreaterThanOrEqualToThreshold"
      alarm_description   = "Seoul ALB 자체 5xx(502/503/504) 2분 연속 임계치 초과"
    }
    target_5xx = {
      alarm_name          = "labbit-seoul-alb-target-5xx"
      metric_name         = "HTTPCode_Target_5XX_Count"
      statistic           = "Sum"
      period              = 60
      evaluation_periods  = 2
      threshold           = 10
      comparison_operator = "GreaterThanOrEqualToThreshold"
      alarm_description   = "Seoul ALB 백엔드 타겟 5xx 2분 연속 임계치 초과"
    }
    high_latency = {
      alarm_name          = "labbit-seoul-alb-high-latency"
      metric_name         = "TargetResponseTime"
      statistic           = "Average"
      period              = 60
      evaluation_periods  = 3
      threshold           = 5
      comparison_operator = "GreaterThanOrEqualToThreshold"
      alarm_description   = "Seoul ALB 평균 응답 지연 5초 이상 3분 연속 지속"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "alb_critical" {
  for_each = var.enable_alb_alarms ? local.alb_critical_alarms : {}

  alarm_name          = each.value.alarm_name
  comparison_operator = each.value.comparison_operator
  evaluation_periods  = each.value.evaluation_periods
  metric_name         = each.value.metric_name
  namespace           = "AWS/ApplicationELB"
  period              = each.value.period
  statistic           = each.value.statistic
  threshold           = each.value.threshold
  treat_missing_data  = "notBreaching"
  alarm_description   = each.value.alarm_description
  alarm_actions       = [aws_sns_topic.alerts["critical"].arn]
  ok_actions          = [aws_sns_topic.alerts["critical"].arn]

  dimensions = {
    LoadBalancer = data.aws_lb.seoul_alb[0].arn_suffix
  }
}
