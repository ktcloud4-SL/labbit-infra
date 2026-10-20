# AWS WAFv2 Web ACL (Seoul ALB 연동용 - Count 모드)
resource "aws_wafv2_web_acl" "alb_waf" {
  name        = "labbit-seoul-alb-waf"
  description = "WAF for Seoul ALB (Count Mode for G4 Baseline)"
  scope       = "REGIONAL" # 서울 ALB 대상이므로 REGIONAL 지정

  # 기본 동작: 정상 트래픽 통과 (Allow)
  default_action {
    allow {}
  }

  # AWS Managed Rule Set 적용 (Core Common Rule Set)
  rule {
    name     = "AWSManagedRulesCommonRuleSet"
    priority = 1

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