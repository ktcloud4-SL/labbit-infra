output "delivery_handoff" {
  description = "Infrastructure references only. Not proof of writer/health/fencing or G5 approval."
  value = {
    region             = "ap-northeast-3"
    cluster_name       = module.cluster.cluster_name
    cluster_endpoint   = module.cluster.cluster_endpoint
    cluster_ca_data    = module.cluster.cluster_certificate_authority_data
    vpc_id             = module.network.vpc_id
    private_subnets    = module.network.private_subnets
    replica_arn        = aws_db_instance.replica.arn
    replica_endpoint   = aws_db_instance.replica.endpoint
    source_db_arn      = data.aws_db_instance.source.db_instance_arn
    backend_secret_arn = var.backend_secret_arn
    backend_role_arn   = aws_iam_role.backend.arn
    namespace          = var.backend_namespace
    service_account    = var.backend_service_account
    strategy           = "warm-standby"
    security_contract = {
      # References/configuration, never evidence of runtime enforcement.
      namespace_owner = "infra-bootstrap"
      psa_profile     = "restricted-v1.36"
      network_policy = {
        enabled                    = true
        enforcing_mode             = "standard"
        startup_default_allow      = true
        runtime_enforcement_proven = false
      }
      database_access = {
        destination_subnet_cidrs = var.network.database
        destination_sg_id        = aws_security_group.replica.id
        source_node_sg_id        = module.cluster.node_security_group_id
        protocol                 = "TCP"
        port                     = 5432
        gitops_egress_approved   = false
      }
    }
    capacity_contract = {
      node_max_pods   = 17
      compute_az      = var.network.azs[0]
      node_groups     = var.node_group_configs
      ebs_csi_enabled = false
      workloads       = jsondecode(file("${path.module}/../capacity/workloads.json"))
      # Reference only: does not activate Worker or change the standby payload.
      worker_active_overrides = jsondecode(file("${path.module}/../capacity/worker-active-overrides.json"))
      backend_update_notice   = "Recreate: planned Backend/API/WSS downtime; activate Worker only after fencing, writer and reconciliation approval."
    }
  }
}
