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
    namespace_security = {
      owner                  = "infra-bootstrap"
      release                = helm_release.app_namespace.name
      release_namespace      = helm_release.app_namespace.namespace
      psa_profile            = "restricted-v1.36"
      admission_proven       = false
      gitops_namespace_apply = false
    }
    secret_version_contract = {
      stage              = "AWSCURRENT"
      format             = "raw-postgresql-dsn"
      value_managed_here = false
      mount_proven       = false
    }
  }
}
