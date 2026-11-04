variable "db_quarantine" {
  description = "Opt-in reviewed DR network fence. Null preserves current SGs. Keep active after promotion until an independently approved re-protection plan."
  type = object({
    run_id                      = string
    approval_reference          = string
    admin_security_group_ids    = set(string)
    workload_security_group_ids = set(string)
  })
  default = null
}

module "db_network_fence" {
  source                    = "../../../modules/db-network-fence"
  vpc_id                    = data.terraform_remote_state.network.outputs.vpc_id
  normal_security_group_ids = [aws_security_group.rds_sg.id]
  quarantine                = var.db_quarantine
}

output "db_network_fence" {
  description = "Declared network mode only; not evidence of session termination, replication health or Single Writer."
  value = {
    mode               = module.db_network_fence.network_mode
    security_group_ids = module.db_network_fence.security_group_ids
  }
}
