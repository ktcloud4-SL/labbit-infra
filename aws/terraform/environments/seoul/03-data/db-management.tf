# Private, dedicated DB administration host. It is not an EKS node or a DB writer.
# Existing private-subnet NAT carries only SSM HTTPS; RDS uses local VPC routing.
variable "db_management_enabled" {
  type        = bool
  default     = false
  description = "Opt-in dedicated SSM DB administration path; not deployment/G5 authorization."
}

variable "db_management_ami_id" {
  type        = string
  default     = null
  description = "Optional reviewed AL2023 AMI ID. Null resolves the latest standard Amazon x86_64 AL2023 at plan time; freeze the resulting ID before subsequent plans."
  validation {
    condition     = var.db_management_ami_id == null ? true : can(regex("^ami-[0-9a-f]{17}$", var.db_management_ami_id))
    error_message = "Use a reviewed full AMI ID or null for plan-time discovery."
  }
}

variable "db_management_termination_protection" {
  type        = bool
  default     = true
  description = "Keep true throughout fencing/Failback. Approved cleanup changes this alone before destroy."
}

data "aws_ami" "db_management" {
  count       = var.db_management_enabled ? 1 : 0
  most_recent = true
  owners      = ["amazon"]
  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-x86_64"]
  }
  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
  filter {
    name   = "state"
    values = ["available"]
  }
  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
  filter {
    name   = "root-device-type"
    values = ["ebs"]
  }
  dynamic "filter" {
    for_each = var.db_management_ami_id == null ? [] : [var.db_management_ami_id]
    content {
      name   = "image-id"
      values = [filter.value]
    }
  }
}

data "aws_subnet" "db_management" {
  count = var.db_management_enabled ? 1 : 0
  # These are the existing NAT-backed private subnets, never the isolated DB subnets.
  id = data.terraform_remote_state.network.outputs.private_subnets[0]
}

data "aws_route_table" "db_management" {
  count     = var.db_management_enabled ? 1 : 0
  subnet_id = data.aws_subnet.db_management[0].id
}

resource "terraform_data" "db_management_guard" {
  count = var.db_management_enabled ? 1 : 0
  input = "DEDICATED_SSM_DB_ADMINISTRATION"
  lifecycle {
    precondition {
      condition     = data.aws_subnet.db_management[0].vpc_id == data.terraform_remote_state.network.outputs.vpc_id && !data.aws_subnet.db_management[0].map_public_ip_on_launch
      error_message = "Management host must use this source VPC's private subnet, with public IP auto-assignment disabled."
    }
    precondition {
      condition = anytrue([for route in data.aws_route_table.db_management[0].routes :
        route.cidr_block == "0.0.0.0/0" && can(regex("^nat-", route.nat_gateway_id))
      ])
      error_message = "SSM requires the existing private-subnet NAT default route; do not put this host in isolated DB/public subnets."
    }
    precondition {
      condition = alltrue([for mapping in data.aws_ami.db_management[0].block_device_mappings :
        mapping.device_name != data.aws_ami.db_management[0].root_device_name ? true : try(tonumber(mapping.ebs.volume_size) <= 8, false)
      ])
      error_message = "The reviewed 8GiB root must satisfy the selected AMI minimum volume size."
    }
    precondition {
      condition = var.db_quarantine == null ? true : (
        var.db_quarantine.admin_security_group_ids == toset([aws_security_group.rds_management.id]) &&
        contains(var.db_quarantine.workload_security_group_ids, data.aws_security_group.source_nodes.id)
      )
      error_message = "Dedicated SSM quarantine must allow exactly its management SG and classify the actual EKS node SG as workload."
    }
  }
}

resource "aws_security_group" "db_management_ssm" {
  count       = var.db_management_enabled ? 1 : 0
  name        = "labbit-seoul-db-management-ssm"
  description = "No inbound; HTTPS through the existing NAT for SSM"
  vpc_id      = data.terraform_remote_state.network.outputs.vpc_id
  tags        = { Purpose = "dr-db-management" }
}

resource "aws_vpc_security_group_egress_rule" "db_management_https" {
  count             = var.db_management_enabled ? 1 : 0
  security_group_id = aws_security_group.db_management_ssm[0].id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
  description       = "SSM HTTPS via existing NAT; SG cannot restrict AWS service DNS names"
}

resource "aws_iam_role" "db_management" {
  count = var.db_management_enabled ? 1 : 0
  name  = "labbit-seoul-db-management"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "db_management_ssm" {
  count      = var.db_management_enabled ? 1 : 0
  role       = aws_iam_role.db_management[0].name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "db_management" {
  count = var.db_management_enabled ? 1 : 0
  name  = "labbit-seoul-db-management"
  role  = aws_iam_role.db_management[0].name
}

resource "aws_instance" "db_management" {
  count                       = var.db_management_enabled ? 1 : 0
  ami                         = data.aws_ami.db_management[0].id
  instance_type               = "t3.micro"
  subnet_id                   = data.aws_subnet.db_management[0].id
  associate_public_ip_address = false
  vpc_security_group_ids      = [aws_security_group.rds_management.id, aws_security_group.db_management_ssm[0].id]
  iam_instance_profile        = aws_iam_instance_profile.db_management[0].name
  disable_api_termination     = var.db_management_termination_protection
  monitoring                  = false
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    instance_metadata_tags      = "disabled"
  }
  root_block_device {
    volume_size           = 8
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }
  credit_specification { cpu_credits = "standard" }
  tags       = { Name = "labbit-seoul-db-management", Purpose = "dr-db-management", ManagedBy = "Terraform" }
  depends_on = [terraform_data.db_management_guard, aws_iam_role_policy_attachment.db_management_ssm]
}

# Fixed destination: the operator cannot supply a different host/remote port or a shell command.
resource "aws_ssm_document" "db_management_forward" {
  count           = var.db_management_enabled ? 1 : 0
  name            = "Labbit-Seoul-RDS-Forward"
  document_type   = "Session"
  document_format = "JSON"
  content = jsonencode({
    schemaVersion = "1.0"
    description   = "Forward local15432 to the current Seoul Source RDS only"
    sessionType   = "Port"
    properties = {
      type            = "LocalPortForwarding"
      host            = module.rds.db_instance_address
      portNumber      = "5432"
      localPortNumber = "15432"
    }
  })
}

# An attachable policy is prepared; no existing user/role membership is changed here.
# This own-session ARN form is for IAM users (current admin3), not generic SSO/assumed-role access.
resource "aws_iam_policy" "db_management_operator" {
  count       = var.db_management_enabled ? 1 : 0
  name        = "labbit-seoul-db-management-operator"
  description = "IAM-user DB forwarding only; review effective permissions before attachment"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid      = "StartOnlyDedicatedForward", Effect = "Allow", Action = ["ssm:StartSession"],
        Resource = [aws_instance.db_management[0].arn, aws_ssm_document.db_management_forward[0].arn],
      Condition = { BoolIfExists = { "ssm:SessionDocumentAccessCheck" = "true" } } },
      { Sid = "ReadDedicatedConnection", Effect = "Allow", Action = ["ssm:GetConnectionStatus"], Resource = aws_instance.db_management[0].arn },
      { Sid = "OwnSessionsOnly", Effect = "Allow", Action = ["ssmmessages:OpenDataChannel", "ssm:ResumeSession", "ssm:TerminateSession"],
      Resource = "arn:aws:ssm:ap-northeast-2:299311846289:session/$${aws:username}-*" }
    ]
  })
}

output "db_management" {
  description = "Declared private administration resources, not proof of SSM/TLS/fencing. Operator policy is not automatically attached."
  value = var.db_management_enabled ? {
    instance_id          = aws_instance.db_management[0].id
    instance_type        = aws_instance.db_management[0].instance_type
    ami_id               = aws_instance.db_management[0].ami
    subnet_id            = aws_instance.db_management[0].subnet_id
    management_sg_id     = aws_security_group.rds_management.id
    ssm_https_sg_id      = aws_security_group.db_management_ssm[0].id
    document_name        = aws_ssm_document.db_management_forward[0].name
    document_version     = aws_ssm_document.db_management_forward[0].document_version
    operator_policy_arn  = aws_iam_policy.db_management_operator[0].arn
    operator_policy_type = "IAM_USER_ONLY_NOT_ATTACHED"
    local_port           = 15432
    connectivity         = "NOT_VERIFIED_SSM_ONLINE_TLS_AND_FENCING_REQUIRED"
    network              = "EXISTING_PRIVATE_SUBNET_NAT_NO_NEW_ENDPOINT"
  } : null
}
