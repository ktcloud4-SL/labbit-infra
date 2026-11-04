# One Infra owner. GitOps must not apply/prune its separate Namespace proposal.
# The release record is in kube-system so the target namespace need not exist.
resource "helm_release" "app_namespace" {
  name             = "osaka-app-namespace"
  chart            = "${path.module}/charts/app-namespace"
  namespace        = "kube-system"
  create_namespace = false
  atomic           = true
  wait             = true
  timeout          = 300
  values           = [yamlencode({ name = var.backend_namespace })]
  lifecycle {
    prevent_destroy = true
  }
}
