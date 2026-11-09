# The list is environment input kept outside Git, separate from EKS API access.
data "aws_ssm_parameter" "grafana_access_cidrs" {
  name            = "/labbit/seoul/grafana-access-cidrs"
  with_decryption = false
}

module "grafana_alb_access" {
  source = "../../../modules/grafana-alb-access"
  # This String parameter contains only approved IP CIDRs, not credentials.
  allowed_cidrs = jsondecode(nonsensitive(data.aws_ssm_parameter.grafana_access_cidrs.value))
}
