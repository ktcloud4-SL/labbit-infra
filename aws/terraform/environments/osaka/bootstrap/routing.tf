variable "alb_entry" {
  description = "Optional Osaka entry only. No DNS record is created. null keeps Ingress absent."
  type = object({
    hostname        = string
    certificate_arn = string
    waf_arn         = string
    subnet_ids      = list(string)
    scheme          = string
  })
  default = null
  validation {
    condition = var.alb_entry == null ? true : (
      can(regex("^[a-z0-9]([a-z0-9.-]*[a-z0-9])?\\.[a-z]{2,}$", var.alb_entry.hostname)) &&
      can(regex("^arn:aws:acm:ap-northeast-3:${var.account_id}:certificate/[a-f0-9-]+$", var.alb_entry.certificate_arn)) &&
      can(regex("^arn:aws:wafv2:ap-northeast-3:${var.account_id}:regional/webacl/.+/.+$", var.alb_entry.waf_arn)) &&
      length(distinct(var.alb_entry.subnet_ids)) >= 2 && alltrue([for s in var.alb_entry.subnet_ids : can(regex("^subnet-[a-f0-9]+$", s))]) &&
      contains(["internal", "internet-facing"], var.alb_entry.scheme)
    )
    error_message = "ALB entry requires an exact hostname, same-account Osaka ACM/WAF, distinct subnets in >=2 AZs (AZ ownership checked operationally), and an explicit scheme."
  }
}
resource "helm_release" "alb_entry" {
  count      = var.alb_entry == null ? 0 : 1
  name       = "osaka-alb-entry"
  chart      = "${path.module}/charts/alb-entry"
  namespace  = "istio-system"
  atomic     = true
  timeout    = 600
  values     = [yamlencode(var.alb_entry)]
  depends_on = [helm_release.gateway]
}
