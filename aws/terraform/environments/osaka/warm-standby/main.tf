module "network" {
  depends_on         = [terraform_data.network_guard]
  source             = "../../../modules/vpc"
  vpc_name           = "${var.name}-vpc"
  cidr_block         = var.network.cidr
  azs                = var.network.azs
  public_subnets     = var.network.public
  private_subnets    = var.network.private
  database_subnets   = var.network.database
  single_nat_gateway = var.single_nat_gateway
}
module "cluster" {
  source                  = "../../../modules/eks"
  cluster_name            = "${var.name}-cluster"
  cluster_version         = var.cluster_version
  environment             = "osaka"
  vpc_id                  = module.network.vpc_id
  subnet_ids              = module.network.private_subnets
  whitelist_ips           = var.whitelist_ips
  kms_key_administrators  = var.kms_key_administrators
  cluster_admin_role_arns = var.cluster_admin_role_arns
  node_group_configs      = var.node_group_configs
  node_instance_types     = { platform = ["t3.medium"], service = ["t3.medium"], observability = ["t3.medium"], gitops = ["t3.medium"] }
  service_capacity_type   = "SPOT"
  enable_ebs_csi          = false
  node_max_pods           = 17
  compute_subnet_ids      = [module.network.private_subnets[0]]
  system_addon_overrides = {
    for name, addon in jsondecode(file("${path.module}/../capacity/addons.json")) : name => {
      addon_version        = addon.version
      configuration_values = jsonencode(addon.configuration)
    }
  }
}
data "aws_db_instance" "source" {
  provider               = aws.seoul
  db_instance_identifier = var.source_db_identifier
}
resource "aws_security_group" "replica" {
  name        = "${var.name}-replica"
  description = "PostgreSQL from Osaka EKS nodes only"
  vpc_id      = module.network.vpc_id
}
resource "aws_vpc_security_group_ingress_rule" "replica" {
  security_group_id            = aws_security_group.replica.id
  referenced_security_group_id = module.cluster.node_security_group_id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}
resource "aws_db_instance" "replica" {
  identifier                 = "${var.name}-replica"
  replicate_source_db        = data.aws_db_instance.source.db_instance_arn
  instance_class             = var.replica_instance_class
  db_subnet_group_name       = module.network.database_subnet_group_name
  vpc_security_group_ids     = [aws_security_group.replica.id]
  storage_encrypted          = true
  kms_key_id                 = var.replica_kms_key_arn
  publicly_accessible        = false
  multi_az                   = var.replica_multi_az
  backup_retention_period    = var.backup_retention_days
  deletion_protection        = true
  skip_final_snapshot        = false
  final_snapshot_identifier  = var.final_snapshot_identifier
  copy_tags_to_snapshot      = true
  auto_minor_version_upgrade = false
  apply_immediately          = false
  lifecycle {
    prevent_destroy = true
    precondition {
      condition     = data.aws_db_instance.source.engine == "postgres" && data.aws_db_instance.source.backup_retention_period > 0
      error_message = "Source must be PostgreSQL with automated backups enabled."
    }
    precondition {
      condition     = data.aws_db_instance.source.storage_encrypted
      error_message = "Confirm encrypted source DB and cross-region KMS permissions before replication."
    }
    precondition {
      condition     = alltrue([for a in concat([var.replica_kms_key_arn, var.backend_secret_arn, var.backend_secret_kms_key_arn], var.kms_key_administrators) : split(":", a)[4] == var.account_id])
      error_message = "All supplied identity/key/Secret references must belong to the approved account."
    }
  }
}
resource "aws_iam_role" "backend" {
  name = "${var.name}-backend-secret"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "pods.eks.amazonaws.com" }
      Action    = ["sts:AssumeRole", "sts:TagSession"]
      Condition = { StringEquals = {
        "aws:RequestTag/eks-cluster-arn"            = "arn:aws:eks:ap-northeast-3:${var.account_id}:cluster/${var.name}-cluster"
        "aws:RequestTag/kubernetes-namespace"       = var.backend_namespace
        "aws:RequestTag/kubernetes-service-account" = var.backend_service_account
      } }
    }]
  })
}
resource "aws_iam_role_policy" "backend" {
  role = aws_iam_role.backend.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"], Resource = var.backend_secret_arn },
      { Effect = "Allow", Action = ["kms:Decrypt"], Resource = var.backend_secret_kms_key_arn,
      Condition = { StringEquals = { "kms:ViaService" = "secretsmanager.ap-northeast-3.amazonaws.com", "kms:EncryptionContext:SecretARN" = var.backend_secret_arn } } }
    ]
  })
}
resource "aws_eks_pod_identity_association" "backend" {
  cluster_name    = module.cluster.cluster_name
  namespace       = var.backend_namespace
  service_account = var.backend_service_account
  role_arn        = aws_iam_role.backend.arn
  depends_on      = [aws_iam_role_policy.backend]
}
