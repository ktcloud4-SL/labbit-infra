mock_provider "aws" {}
mock_provider "helm" {}
variables {
  bootstrap_role_arn = "arn:aws:iam::111111111111:role/fixture-admin"
  account_id         = "111111111111"
  cluster_name       = "labbit-osaka-cluster"
  cluster_endpoint   = "https://fixture.ap-northeast-3.eks.amazonaws.com"
  cluster_ca_data    = "LS0tLS1CRUdJTiBDRVJUSUZJQ0FURS0tLS0tCg=="
  vpc_id             = "vpc-0123456789abcdef0"
  backend_secret_arn = "arn:aws:secretsmanager:ap-northeast-3:111111111111:secret:fixture-abcdef"
}
run "bootstrap_contract" {
  command = plan
  assert {
    condition     = length(helm_release.alb_entry) == 0
    error_message = "Default bootstrap must not instantiate a billable ALB Ingress."
  }
  assert {
    condition     = length(helm_release.controllers) == 4 && helm_release.controllers["alb"].version == "1.8.1" && helm_release.controllers["argocd"].version == "10.11.6"
    error_message = "Preserve Jinhee's pinned controller and Argo baseline."
  }
  assert {
    condition     = yamldecode(helm_release.controllers["ascp"].values[0])["secrets-store-csi-driver"].install == false && contains([for t in yamldecode(helm_release.controllers["csi"].values[0]).tokenRequests : t.audience], "pods.eks.amazonaws.com")
    error_message = "Pod Identity CSI audience is required; ASCP must not install a duplicate driver."
  }
  assert {
    condition     = yamldecode(helm_release.controllers["argocd"].values[0]).server.service.type == "ClusterIP" && yamldecode(helm_release.controllers["argocd"].values[0]).global.nodeSelector["labbit.io/node-role"] == "gitops" && yamldecode(helm_release.gateway.values[0]).service.type == "ClusterIP"
    error_message = "Do not create unmanaged public load balancers or mix Argo with the single platform node."
  }
  assert {
    condition     = jsondecode(aws_iam_role.alb.assume_role_policy).Statement[0].Condition.StringEquals["aws:RequestTag/eks-cluster-arn"] == "arn:aws:eks:ap-northeast-3:111111111111:cluster/labbit-osaka-cluster" && aws_eks_pod_identity_association.alb.service_account == "aws-load-balancer-controller"
    error_message = "ALB Pod Identity trust must be cluster/namespace/SA scoped."
  }
  assert {
    condition     = alltrue([for s in jsondecode(aws_iam_role_policy.alb.policy).Statement : try(s.Condition.StringEquals["aws:ResourceTag/elbv2.k8s.aws/cluster"] == "labbit-osaka-cluster", false) if try(s.Condition.Null["aws:ResourceTag/elbv2.k8s.aws/cluster"], "true") == "false"])
    error_message = "Tag-gated mutation must not accept another cluster's tag."
  }
  assert {
    condition     = yamldecode(helm_release.backend_contract.values[0]).secretArn == var.backend_secret_arn && helm_release.backend_contract.namespace == "labbit"
    error_message = "The CSI contract must refer to the foundation-authorized Secret."
  }
}
run "backend_handoff_default" {
  command = plan
  assert {
    condition     = var.backend_service_account == "backend" && output.delivery_handoff.service_account == "backend" && output.delivery_handoff.namespace == helm_release.backend_contract.namespace && yamldecode(helm_release.backend_contract.values[0]).serviceAccount == output.delivery_handoff.service_account
    error_message = "Backend handoff and render inputs must retain the backend SA name; GitOps creates the SA."
  }
}
run "backend_handoff_explicit" {
  command = plan
  variables { backend_service_account = "fixture-backend" }
  assert {
    condition     = output.delivery_handoff.service_account == "fixture-backend" && yamldecode(helm_release.backend_contract.values[0]).serviceAccount == "fixture-backend"
    error_message = "Explicit approved SA identity must be preserved without changing ownership."
  }
}
run "reject_seoul_endpoint" {
  command = plan
  variables { cluster_endpoint = "https://fixture.ap-northeast-2.eks.amazonaws.com" }
  expect_failures = [var.cluster_endpoint]
}
run "namespace_security_and_secret_version_contract" {
  command = plan
  assert {
    condition     = helm_release.app_namespace.namespace == "kube-system" && !helm_release.app_namespace.create_namespace && !helm_release.backend_contract.create_namespace && yamldecode(helm_release.app_namespace.values[0]).name == helm_release.backend_contract.namespace
    error_message = "Infra owns a separate precreated app Namespace; backend chart must not create an unlabeled namespace."
  }
  assert {
    condition     = output.delivery_handoff.namespace_security.owner == "infra-bootstrap" && !output.delivery_handoff.namespace_security.gitops_namespace_apply && !output.delivery_handoff.namespace_security.admission_proven && output.delivery_handoff.secret_version_contract.stage == "AWSCURRENT" && !output.delivery_handoff.secret_version_contract.value_managed_here && !output.delivery_handoff.secret_version_contract.mount_proven
    error_message = "Do not conflate the namespace/Secret version handoff with actual admission or a mounted Secret."
  }
}
run "namespace_precedes_backend_contract" {
  command = plan
  plan_options {
    target = [helm_release.backend_contract]
  }
}
run "file_only_secret_permissions" {
  command = plan
  assert {
    condition     = !yamldecode(helm_release.controllers["csi"].values[0]).syncSecret.enabled && yamldecode(helm_release.controllers["csi"].values[0]).enableSecretRotation
    error_message = "File-only DSN must not enable Secret sync RBAC; keep file rotation enabled."
  }
}
run "reject_system_backend_namespace" {
  command = plan
  variables { backend_namespace = "kube-public" }
  expect_failures = [var.backend_namespace]
}
run "optional_alb_entry" {
  command = plan
  variables {
    alb_entry = {
      hostname        = "dr.fixture.example.com"
      certificate_arn = "arn:aws:acm:ap-northeast-3:111111111111:certificate/11111111-1111-1111-1111-111111111111"
      waf_arn         = "arn:aws:wafv2:ap-northeast-3:111111111111:regional/webacl/fixture/11111111-1111-1111-1111-111111111111"
      subnet_ids      = ["subnet-11111111", "subnet-22222222"]
      scheme          = "internet-facing"
    }
  }
  assert {
    condition     = length(helm_release.alb_entry) == 1 && yamldecode(helm_release.alb_entry[0].values[0]).hostname == "dr.fixture.example.com"
    error_message = "Only explicitly supplied routing inputs may instantiate the ALB Ingress."
  }
}
run "reject_seoul_certificate" {
  command = plan
  variables {
    alb_entry = {
      hostname        = "dr.fixture.example.com"
      certificate_arn = "arn:aws:acm:ap-northeast-2:111111111111:certificate/11111111-1111-1111-1111-111111111111"
      waf_arn         = "arn:aws:wafv2:ap-northeast-3:111111111111:regional/webacl/fixture/id"
      subnet_ids      = ["subnet-11111111", "subnet-22222222"]
      scheme          = "internet-facing"
    }
  }
  expect_failures = [var.alb_entry]
}
run "reject_foreign_secret" {
  command = plan
  variables { backend_secret_arn = "arn:aws:secretsmanager:ap-northeast-3:222222222222:secret:fixture-abcdef" }
  expect_failures = [var.backend_secret_arn]
}
run "reject_shared_namespace" {
  command = plan
  variables { backend_namespace = "kube-system" }
  expect_failures = [var.backend_namespace]
}
