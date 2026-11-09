run "empty_means_no_public_rule" {
  command = plan
  assert {
    condition     = !output.enabled && length(output.annotations) == 0
    error_message = "Missing allowlist must not create a public forwarding action."
  }
}
run "approved_single_address_is_source_ip_condition" {
  command = plan
  variables { allowed_cidrs = ["203.0.113.7/32"] }
  assert {
    condition     = output.enabled && output.host == "grafana.jinnythecloud.cloud" && jsondecode(output.annotations["alb.ingress.kubernetes.io/conditions.grafana-allowlisted"])[0].field == "source-ip" && jsondecode(output.annotations["alb.ingress.kubernetes.io/conditions.grafana-allowlisted"])[0].sourceIpConfig.values[0] == "203.0.113.7/32"
    error_message = "Restrict only the Grafana action using the ALB source IP, not client-supplied headers or all ingress traffic."
  }
  assert {
    condition     = jsondecode(output.annotations["alb.ingress.kubernetes.io/actions.grafana-allowlisted"]).forwardConfig.targetGroups[0].serviceName == "istio-ingressgateway" && jsondecode(output.annotations["alb.ingress.kubernetes.io/actions.grafana-allowlisted"]).forwardConfig.targetGroups[0].servicePort == 80
    error_message = "Reuse the existing Istio gateway; never create another public target."
  }
}
run "reject_wide_cidr" {
  command = plan
  variables { allowed_cidrs = ["0.0.0.0/0"] }
  expect_failures = [var.allowed_cidrs]
}
run "reject_ipv6" {
  command = plan
  variables { allowed_cidrs = ["2001:db8::1/128"] }
  expect_failures = [var.allowed_cidrs]
}
run "reject_invalid" {
  command = plan
  variables { allowed_cidrs = ["not-a-cidr"] }
  expect_failures = [var.allowed_cidrs]
}
run "reject_duplicate" {
  command = plan
  variables { allowed_cidrs = ["203.0.113.7/32", "203.0.113.7/32"] }
  expect_failures = [var.allowed_cidrs]
}
run "reject_too_many_conditions" {
  command = plan
  variables { allowed_cidrs = ["203.0.113.1/32", "203.0.113.2/32", "203.0.113.3/32", "203.0.113.4/32"] }
  expect_failures = [var.allowed_cidrs]
}
