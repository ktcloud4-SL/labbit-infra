# aws/terraform/environments/seoul/02-cluster/helm.tf

# 1. Helm Provider 설정 (EKS 클러스터 API와 통신)
provider "helm" {
  kubernetes {
    host                   = module.eks_cluster.cluster_endpoint
    cluster_ca_certificate = base64decode(module.eks_cluster.cluster_certificate_authority_data)

    exec {
      api_version = "client.authentication.k8s.io/v1beta1"
      args        = ["eks", "get-token", "--cluster-name", module.eks_cluster.cluster_name, "--region", "ap-northeast-2"]
      command     = "aws"
    }
  }
}

# 2. AWS Load Balancer Controller Helm 릴리즈 배포
resource "helm_release" "aws_load_balancer_controller" {
  name       = "aws-load-balancer-controller"
  repository = "https://aws.github.io/eks-charts"
  chart      = "aws-load-balancer-controller"
  namespace  = "kube-system"
  version    = "1.8.1"

  # EKS 클러스터 이름 전달
  set {
    name  = "clusterName"
    value = module.eks_cluster.cluster_name
  }

  # alb.tf에 이미 선언된 Pod Identity ServiceAccount 매핑
  set {
    name  = "serviceAccount.create"
    value = "true"
  }

  set {
    name  = "serviceAccount.name"
    value = "aws-load-balancer-controller"
  }

  wait    = true
  timeout = 300

  # EKS 클러스터와 IAM 권한이 완전히 준비된 후 배포되도록 명시적 의존성 지정
  depends_on = [
    module.eks_cluster,
    aws_eks_pod_identity_association.alb_controller
  ]
}

# 3. Istio Base (CRD 설치)
resource "helm_release" "istio_base" {
  name             = "istio-base"
  repository       = "https://istio-release.storage.googleapis.com/charts"
  chart            = "base"
  namespace        = "istio-system"
  create_namespace = true
  version          = "1.30.6" # 클러스터 istiod와 버전 일치

  depends_on = [
    module.eks_cluster
  ]
}

# 4. [피드백 반영] istio-cni 릴리즈 추가
resource "helm_release" "istio_cni" {
  name       = "istio-cni"
  repository = "https://istio-release.storage.googleapis.com/charts"
  chart      = "cni"
  namespace  = "kube-system" # CNI 플러그인은 kube-system에 배치
  version    = "1.30.6"

  depends_on = [
    helm_release.istio_base,
    module.eks_cluster
  ]
}

# 5. [피드백 반영] istiod 배포 및 cni.enabled=true 활성화
resource "helm_release" "istiod" {
  name       = "istiod"
  repository = "https://istio-release.storage.googleapis.com/charts"
  chart      = "istiod"
  namespace  = "istio-system"
  version    = "1.30.6"

  values = [file("${path.module}/helm-values/platform-placement.yaml")]

  # 핵심 설정: CNI 활성화
  set {
    name  = "cni.enabled"
    value = "true"
  }

  # 버전/차트에 따라 pilot.cni.enabled도 함께 설정 (팀 values 규약)
  set {
    name  = "pilot.cni.enabled"
    value = "true"
  }

  depends_on = [
    helm_release.istio_base,
    helm_release.istio_cni,
    helm_release.aws_load_balancer_controller
  ]
}

# 6. Istio Ingress Gateway 배포 (D-16 표준 진입로)
resource "helm_release" "istio_ingressgateway" {
  name       = "istio-ingressgateway"
  repository = "https://istio-release.storage.googleapis.com/charts"
  chart      = "gateway"
  namespace  = "istio-system"
  version    = "1.30.6"

  values = [file("${path.module}/helm-values/platform-placement.yaml")]

  depends_on = [
    helm_release.istiod
  ]
}

# 7. ArgoCD Helm 릴리즈 배포 (GitOps 엔진 자동 프로비저닝)
resource "helm_release" "argocd" {
  name             = "argocd"
  repository       = "https://argoproj.github.io/argo-helm"
  chart            = "argo-cd"
  namespace        = "argocd"
  create_namespace = true
  version          = "7.7.0" # 최신 안정 버전
  # ArgoCD 모든 파드를 gitops 전용 노드로 자동 배치
  values = [
    yamlencode({
      global = {
        nodeSelector = {
          "labbit.io/node-role" = "gitops"
        }
      }
    })
  ]
  depends_on = [
    module.eks_cluster
  ]
}

# ------------------------------------------------------------------
# 8. Tailscale Operator 배포 (사설 접근 제어 및 Ingress 연동)
# ------------------------------------------------------------------
resource "helm_release" "tailscale_operator" {
  name       = "tailscale-operator"
  repository = "https://pkgs.tailscale.com/helmcharts"
  chart      = "tailscale-operator"
  namespace  = kubernetes_namespace.tailscale.metadata[0].name
  version    = "1.104.1"

  # 오퍼레이터 Pod의 호스트명 및 관리자 태그 지정
  set {
    name  = "operatorConfig.hostname"
    value = "labbit-aws-operator"
  }

  set {
    name  = "operatorConfig.defaultTags[0]"
    value = "tag:labbit-aws-operator"
  }

  # Ingress 프록시 Pod가 생성될 때 자동으로 부여될 Tailnet 태그
  set {
    name  = "proxyConfig.defaultTags"
    value = "tag:labbit-aws-ops-ui"
  }

  # API 서버 프록시는 비활성화 (순수 Ingress/Service 라우팅 목적)
  set {
    name  = "apiServerProxyConfig.mode"
    value = "false"
  }

  depends_on = [
    module.eks_cluster,
    kubernetes_secret.tailscale_operator_oauth
  ]
}

# ------------------------------------------------------------------
# 9. Prometheus Operator CRDs 사전 설치 (ServiceMonitor CRD 지원)
# ------------------------------------------------------------------
# 주의: kube-prometheus-stack(91.8.0, operator v0.94.1)과 버전을 동기화해야 합니다.
# prometheus-operator-crds 32.0.1 = operator v0.94.1 기준 CRD
# 향후 관측성 스택(kube-prometheus-stack) 업그레이드 시 이 차트 버전도 함께 올려야 합니다.
resource "helm_release" "prometheus_crds" {
  name        = "prometheus-operator-crds"
  repository  = "https://prometheus-community.github.io/helm-charts"
  chart       = "prometheus-operator-crds"
  namespace   = "kube-system"
  version     = "32.0.1"
  depends_on = [module.eks_cluster]
}