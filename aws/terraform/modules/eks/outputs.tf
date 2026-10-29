output "cluster_name" {
  description = "The name of the EKS cluster"
  value       = module.eks.cluster_name
}

output "cluster_endpoint" {
  description = "Endpoint for EKS control plane"
  value       = module.eks.cluster_endpoint
}

output "cluster_arn" {
  description = "The Amazon Resource Name (ARN) of the cluster"
  value       = module.eks.cluster_arn
}

output "cluster_certificate_authority_data" {
  description = "Base64 encoded certificate data required to communicate with the cluster"
  value       = module.eks.cluster_certificate_authority_data
}
output "node_security_group_id" {
  description = "Node SG for explicitly scoped database ingress."
  value       = module.eks.node_security_group_id
}
output "bootstrap_access" {
  description = "Reviewable access contract from actual module composition resources."
  value = {
    entries      = module.eks.access_entries
    associations = module.eks.access_policy_associations
    ebs_trust    = var.enable_ebs_csi ? jsondecode(aws_iam_role.ebs_csi_role[0].assume_role_policy) : null
  }
}
