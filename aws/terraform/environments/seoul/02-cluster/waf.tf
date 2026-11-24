# AWS WAFv2 Web ACL (Seoul ALB 연동용 - Count 모드)
resource "aws_wafv2_web_acl" "alb_waf" {
  name        = "labbit-seoul-alb-waf"
  description = "WAF for Seoul ALB - Count Mode for G4 Baseline"
  scope       = "REGIONAL" # 서울 ALB 대상이므로 REGIONAL 지정

  # 기본 동작: 정상 트래픽 통과 (Allow)
  default_action {
    allow {}
  }

  # 우선순위 1: 로그인 엔드포인트(/api/v1/auth/login) 대상 Rate Limit 차단
  rule {
    name     = "LoginEndpointRateLimitRule"
    priority = 1 # 로그인 룰을 1번으로 지정

    action {
      block {} # 100회 초과 시 즉시 403 차단
    }

    statement {
      rate_based_statement {
        limit              = 100 # 5분간 100회 제한
        aggregate_key_type = "IP"

        scope_down_statement {
          byte_match_statement {
            field_to_match {
              uri_path {}
            }
            positional_constraint = "EXACTLY"
            search_string         = "/api/v1/auth/login"
            text_transformation {
              priority = 0
              type     = "NONE"
            }
          }
        }
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "LoginEndpointRateLimitMetric"
      sampled_requests_enabled   = true
    }
  }

  # 우선순위 2: AWS Managed Rule Set 적용 (Core Common Rule Set)
  rule {
    name     = "AWSManagedRulesCommonRuleSet"
    priority = 2

    # 핵심: Block이 아닌 Count로 전체 룰 오버라이드
    override_action {
      count {}
    }

    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesCommonRuleSet"
        vendor_name = "AWS"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "AWSManagedRulesCommonRuleSetMetric"
      sampled_requests_enabled   = true
    }
  }

  # 우선순위 3: 동일 IP 기준 5분(300초) 내 /api/ 경로 1,000회 초과 시 모니터링 (초기 Count 모드)
  rule {
    name     = "LabbitRateBasedRule"
    priority = 3

    action {
      block {}
    }

    statement {
      rate_based_statement {
        limit                 = 1000
        aggregate_key_type    = "IP"
        evaluation_window_sec = 300

        # 정적 파일(.js, .css) 및 WebSocket 제외, 백엔드 API(/api/*)만 한정 집계
        scope_down_statement {
          byte_match_statement {
            field_to_match {
              uri_path {}
            }
            positional_constraint = "STARTS_WITH"
            search_string         = "/api/"
            text_transformation {
              priority = 0
              type     = "NONE"
            }
          }
        }
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "LabbitRateBasedRuleMetric"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "labbit-seoul-alb-waf-metric"
    sampled_requests_enabled   = true
  }

  tags = {
    Environment = "seoul"
    ManagedBy   = "Terraform"
    Stage       = "G4"
  }
}


# WAF 이상 트래픽 감지 시 관리자 인지용 CloudWatch Alarm

resource "aws_cloudwatch_metric_alarm" "waf_rate_limit_alarm" {
  alarm_name          = "labbit-seoul-waf-rate-limit-detected"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "BlockedRequests"
  namespace           = "AWS/WAFV2"
  period              = 300
  statistic           = "Sum"
  threshold           = 1
  treat_missing_data  = "notBreaching"
  alarm_description   = "WAF Rate Limit 이상 감지: 5분 내 특정 IP에서 1000회 초과 차단 발생 시 경보"
  alarm_actions       = [aws_sns_topic.alerts["warning"].arn]
  ok_actions          = [aws_sns_topic.alerts["warning"].arn]

  dimensions = {
    Rule   = "LabbitRateBasedRuleMetric"
    WebACL = aws_wafv2_web_acl.alb_waf.name
    Region = "ap-northeast-2"
  }
}


