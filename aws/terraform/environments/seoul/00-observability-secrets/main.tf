# Persistent credentials have their own state, outside disposable EKS/RDS stacks.
terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
  backend "s3" {
    bucket       = "labbit-tfstate-ktcloud4-sl"
    key          = "seoul/00-observability-secrets/terraform.tfstate"
    region       = "ap-northeast-2"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region              = "ap-northeast-2"
  allowed_account_ids = ["299311846289"]
  default_tags {
    tags = {
      Project     = "labbit"
      Environment = "seoul"
      Lifecycle   = "persistent-observability-credentials"
    }
  }
}

# Intentionally no secret_version/password variable/random_password resource.
# Seed AWSCURRENT once using bootstrap_grafana_secret.py; Terraform never reads it.
resource "aws_secretsmanager_secret" "grafana_admin" {
  name                    = "labbit/seoul/grafana-admin"
  description             = "Persistent Grafana admin password; JSON key admin-password; populated outside Terraform"
  recovery_window_in_days = 30
  lifecycle {
    prevent_destroy = true
  }
}

output "grafana_admin_secret_arn" {
  description = "Metadata only; not a password or evidence of an initialized AWSCURRENT value"
  value       = aws_secretsmanager_secret.grafana_admin.arn
}

# Network configuration is persistent too; Terraform never overwrites an approved update.
resource "aws_ssm_parameter" "grafana_access_cidrs" {
  name        = "/labbit/seoul/grafana-access-cidrs"
  description = "Approved Grafana public IPv4 /32 allowlist as JSON; [] means disabled"
  type        = "String"
  value       = "[]"
  lifecycle {
    prevent_destroy = true
    ignore_changes  = [value]
  }
}

# LBT-200: Alertmanager Slack incoming webhook URLs (JSON keys critical-url, warning-url).
# Metadata only. The operator writes AWSCURRENT directly in Secrets Manager; URLs never enter Git/state.
resource "aws_secretsmanager_secret" "alertmanager_slack" {
  name                    = "labbit/seoul/alertmanager-slack"
  description             = "Alertmanager Slack webhook URLs; JSON keys critical-url, warning-url; populated outside Terraform"
  recovery_window_in_days = 30
  lifecycle {
    prevent_destroy = true
  }
}

output "alertmanager_slack_secret_arn" {
  description = "Metadata only; not a webhook URL or evidence of an initialized AWSCURRENT value"
  value       = aws_secretsmanager_secret.alertmanager_slack.arn
}
