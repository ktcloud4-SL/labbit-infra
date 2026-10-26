# The existing global/iam root owns the team group and its membership.
# Read it here; do not create users or change the group's policies in this state.
data "aws_iam_group" "kms_admin_team" {
  group_name = "infra-admin-group"
}

data "aws_partition" "current" {}

data "aws_iam_policy_document" "kms_admin_assume" {
  statement {
    sid     = "TeamMembersWithMFA"
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = ["arn:${data.aws_partition.current.partition}:iam::${data.aws_caller_identity.current.account_id}:root"]
    }

    # Account delegation alone is not sufficient: restrict to current team ARNs.
    condition {
      test     = "ArnEquals"
      variable = "aws:PrincipalArn"
      values   = sort(data.aws_iam_group.kms_admin_team.users[*].arn)
    }

    # Missing MFA context must not pass (do not replace with BoolIfExists).
    condition {
      test     = "Bool"
      variable = "aws:MultiFactorAuthPresent"
      values   = ["true"]
    }
  }
}

resource "aws_iam_role" "eks_kms_admin" {
  name                 = "labbit-seoul-kms-admin"
  description          = "MFA team administration of the Seoul EKS KMS key"
  assume_role_policy   = data.aws_iam_policy_document.kms_admin_assume.json
  max_session_duration = 3600

  tags = {
    ManagedBy = "Terraform"
    Scope     = "seoul-eks-kms"
  }

  lifecycle {
    precondition {
      condition     = length(data.aws_iam_group.kms_admin_team.users) > 0
      error_message = "infra-admin-group must have approved team members before creating the KMS administrator role."
    }
  }
}

# Same-account access is granted by this key's KeyAdministration statement.
# Do not attach AdministratorAccess or an account-wide kms:* identity policy.
