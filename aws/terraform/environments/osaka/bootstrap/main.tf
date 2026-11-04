locals {
  platform = { "labbit.io/node-role" = "platform" }
  gitops   = { "labbit.io/node-role" = "gitops" }
  argo_resources = {
    controller     = { requests = { cpu = "50m", memory = "192Mi" }, limits = { memory = "256Mi" } }
    applicationSet = { requests = { cpu = "50m", memory = "128Mi" }, limits = { memory = "192Mi" } }
    dex            = { requests = { cpu = "20m", memory = "64Mi" }, limits = { memory = "128Mi" } }
    notifications  = { requests = { cpu = "20m", memory = "64Mi" }, limits = { memory = "128Mi" } }
    redis          = { requests = { cpu = "50m", memory = "128Mi" }, limits = { memory = "192Mi" } }
    repoServer     = { requests = { cpu = "50m", memory = "192Mi" }, limits = { memory = "256Mi" } }
    server         = { requests = { cpu = "50m", memory = "128Mi" }, limits = { memory = "192Mi" } }
  }
  # Jinhee Seoul topology with Argo/Istio security updates.
  releases = {
    alb = {
      name   = "aws-load-balancer-controller", repo = "https://aws.github.io/eks-charts", chart = "aws-load-balancer-controller", version = "1.8.1", namespace = "kube-system"
      values = { clusterName = var.cluster_name, region = "ap-northeast-3", vpcId = var.vpc_id, replicaCount = 1, updateStrategy = { type = "RollingUpdate", rollingUpdate = { maxSurge = 0, maxUnavailable = 1 } }, resources = { requests = { cpu = "100m", memory = "128Mi" }, limits = { memory = "192Mi" } }, nodeSelector = local.platform, serviceAccount = { create = true, name = "aws-load-balancer-controller" } }
    }
    argocd = {
      name = "argocd", repo = "https://argoproj.github.io/argo-helm", chart = "argo-cd", version = "10.11.6", namespace = "argocd"
      values = merge({ for name, resources in local.argo_resources : name => { resources = resources } }, {
        global          = { nodeSelector = local.gitops, deploymentStrategy = { type = "Recreate" } }
        server          = { resources = local.argo_resources.server, service = { type = "ClusterIP" }, ingress = { enabled = false } }
        redisSecretInit = { resources = { requests = { cpu = "10m", memory = "32Mi" }, limits = { memory = "64Mi" } } }
        configs         = { params = { "server.insecure" = false } }
      })
    }
    csi = {
      name   = "csi-secrets-store", repo = "https://kubernetes-sigs.github.io/secrets-store-csi-driver/charts", chart = "secrets-store-csi-driver", version = "1.6.1", namespace = "kube-system"
      values = { linux = { registrar = { resources = { limits = { memory = "64Mi" } } }, livenessProbe = { resources = { limits = { memory = "64Mi" } } }, crds = { resources = { requests = { cpu = "10m", memory = "32Mi" }, limits = { memory = "64Mi" } } } }, syncSecret = { enabled = false }, enableSecretRotation = true, rotationPollInterval = "2m", tokenRequests = [{ audience = "sts.amazonaws.com" }, { audience = "pods.eks.amazonaws.com" }] }
    }
    ascp = {
      name   = "secrets-provider-aws", repo = "https://aws.github.io/secrets-store-csi-driver-provider-aws", chart = "secrets-store-csi-driver-provider-aws", version = "3.1.4", namespace = "kube-system"
      values = { awsRegion = "ap-northeast-3", "secrets-store-csi-driver" = { install = false } }
    }
  }
}

resource "helm_release" "controllers" {
  for_each         = local.releases
  name             = each.value.name
  repository       = each.value.repo
  chart            = each.value.chart
  version          = each.value.version
  namespace        = each.value.namespace
  create_namespace = true
  values           = [yamlencode(each.value.values)]
  atomic           = true
  cleanup_on_fail  = true
  wait             = true
  timeout          = 600
  depends_on       = [aws_eks_pod_identity_association.alb]
}

# Separate releases establish CRD -> CNI -> control plane -> gateway ordering.
resource "helm_release" "istio_base" {
  name             = "istio-base"
  repository       = "https://istio-release.storage.googleapis.com/charts"
  chart            = "base"
  version          = "1.30.7"
  namespace        = "istio-system"
  create_namespace = true
  atomic           = true
  timeout          = 600
}
resource "helm_release" "istio_cni" {
  name       = "istio-cni"
  repository = "https://istio-release.storage.googleapis.com/charts"
  chart      = "cni"
  version    = "1.30.7"
  namespace  = "kube-system"
  atomic     = true
  timeout    = 600
  values     = [yamlencode({ resources = { requests = { cpu = "100m", memory = "100Mi" }, limits = { memory = "160Mi" } } })]
  depends_on = [helm_release.istio_base]
}
resource "helm_release" "istiod" {
  name       = "istiod"
  repository = "https://istio-release.storage.googleapis.com/charts"
  chart      = "istiod"
  version    = "1.30.7"
  namespace  = "istio-system"
  atomic     = true
  timeout    = 600
  values     = [yamlencode({ nodeSelector = local.platform, cni = { enabled = true }, pilot = { cni = { enabled = true } }, autoscaleEnabled = false, replicaCount = 1, rollingMaxSurge = 0, rollingMaxUnavailable = 1, updateStrategy = { type = "RollingUpdate", rollingUpdate = { maxSurge = 0, maxUnavailable = 1 } }, resources = { requests = { cpu = "500m", memory = "512Mi" }, limits = { memory = "768Mi" } } })]
  depends_on = [helm_release.istio_cni]
}
resource "helm_release" "gateway" {
  name       = "istio-ingressgateway"
  repository = "https://istio-release.storage.googleapis.com/charts"
  chart      = "gateway"
  version    = "1.30.7"
  namespace  = "istio-system"
  atomic     = true
  timeout    = 600
  values     = [yamlencode({ nodeSelector = local.platform, replicaCount = 1, autoscaling = { enabled = false }, strategy = { type = "RollingUpdate", rollingUpdate = { maxSurge = 0, maxUnavailable = 1 } }, resources = { requests = { cpu = "100m", memory = "128Mi" }, limits = { memory = "256Mi" } }, service = { type = "ClusterIP" } })]
  depends_on = [helm_release.istiod, helm_release.controllers]
}
resource "helm_release" "backend_contract" {
  name             = "osaka-backend-contract"
  chart            = "${path.module}/charts/backend-contract"
  namespace        = var.backend_namespace
  create_namespace = false
  atomic           = true
  timeout          = 300
  values           = [yamlencode({ serviceAccount = var.backend_service_account, secretArn = var.backend_secret_arn })]
  depends_on       = [helm_release.app_namespace, helm_release.controllers, helm_release.istiod]
}
