output "delivery_handoff" {
  value = {
    cluster_name          = var.cluster_name
    namespace             = var.backend_namespace
    service_account       = var.backend_service_account
    secret_provider_class = "labbit-db-secret-provider"
    secret_file           = "/var/secrets/labbit/db-dsn"
    backend_env           = "LABBIT_DATABASE_DSN_FILE"
    argocd_namespace      = "argocd"
    gateway_service       = "istio-ingressgateway.istio-system.svc.cluster.local"
    ingress_enabled       = var.alb_entry != null
    dns_managed           = false
    app_sync_configured   = false
  }
}
