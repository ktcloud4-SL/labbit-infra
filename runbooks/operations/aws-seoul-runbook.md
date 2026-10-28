# AWS Seoul Primary 인프라 프로비저닝 및 서비스 연동 Runbook

본 문서는 AWS Seoul 리전(`ap-northeast-2`)의 G4 통합 검증 인프라 프로비저닝(Terraform `01 → 02 → 03`), Multi-AZ 상태 검증, Secrets Store CSI Driver, Istio Ingress Gateway 배포, Route53 도메인 연결, AWS WAF (Count 모드) 연동 및 테스트 종료 후 리소스 정리(Teardown) 표준 절차를 정의합니다.

---

## 1. Terraform 인프라 생성 순서 (`01 → 02 → 03`)

의존성 순서에 따라 반드시 아래 순서대로 `terraform apply`를 수행합니다.

```bash
# 1) 01-network (VPC, 2-AZ Public/Private/DB Subnet, NAT Gateway)
cd aws/terraform/environments/seoul/01-network
terraform init
terraform apply

# 2) 02-cluster (EKS 1.36 labbit-seoul-cluster, WAF Web ACL, ACM, Route53)
cd ../02-cluster
terraform init
terraform apply

# 3) 03-data (RDS Multi-AZ PostgreSQL, Secrets Manager, 관측성 S3/Pod Identity)
cd ../03-data
terraform init
terraform apply
```

### EKS `kubeconfig` 연결 및 Multi-AZ 상태 확인 (LBT-55 Evidence)
```bash
# 1) EKS kubeconfig 갱신
aws eks update-kubeconfig --region ap-northeast-2 --name labbit-seoul-cluster

# 2) 워커 노드의 2-AZ(ap-northeast-2a, 2c) 분산 배치 확인
kubectl get nodes -L topology.kubernetes.io/zone -L labbit.io/node-role

# 3) EKS Pod Identity Agent DaemonSet 정상 동작 확인
kubectl get pods -n kube-system -l app.kubernetes.io/name=eks-pod-identity-agent

# 4) RDS PostgreSQL Multi-AZ 활성화 상태 확인 ("true" 확인 필수)
aws rds describe-db-instances \
  --db-instance-identifier labbit-seoul-rds \
  --region ap-northeast-2 \
  --query "DBInstances[0].MultiAZ"
```

### EKS 팀원 접근 권한(Access Entry) 확인 및 팀원 접속 가이드
`02-cluster` 프로비저닝 시 `access_entries.tf`에 의해 `root` 및 팀원 계정(`admin1` ~ `admin8`)에 `AmazonEKSClusterAdminPolicy`가 자동 부여됩니다.

```bash
# 1) EKS Access Entry 등록 상태 확인 (root 및 admin1~admin8 등록 여부 검증)
aws eks list-access-entries --cluster-name labbit-seoul-cluster --region ap-northeast-2 --output table

# 2) 팀원(admin1~admin8) 접속 절차 안내
# ① [필수] 접속 전 현재 공인 IP가 02-cluster/terraform.tfvars의 whitelist_ips에 등록되어 있는지 확인
curl -s https://checkip.amazonaws.com

# ② 팀원 로컬 PC에서 EKS kubeconfig 갱신
aws eks update-kubeconfig --region ap-northeast-2 --name labbit-seoul-cluster

# ③ 클러스터 연결 및 노드 조회 정상 응답 확인
kubectl get nodes
```

---

## 2. Secrets Store CSI Driver + ASCP 설치 및 재설치 (단일 경로)

중복 설치를 방지하기 위해 **Helm(`kube-system` 네임스페이스) + AWS 공식 ASCP 매니페스트** 단일 경로만 사용합니다.

### ① 최초 설치 (또는 업그레이드)
```bash
# 1) Secrets Store CSI Driver Helm 설치
helm repo add secrets-store-csi-driver https://kubernetes-sigs.github.io/secrets-store-csi-driver/charts
helm repo update

helm upgrade --install csi-secrets-store secrets-store-csi-driver/secrets-store-csi-driver \
  --namespace kube-system \
  --set syncSecret.enabled=true \
  --set "tokenRequests[0].audience=pods.eks.amazonaws.com"

# 2) AWS Provider (ASCP) 설치
kubectl apply -f https://raw.githubusercontent.com/aws/secrets-store-csi-driver-provider-aws/main/deployment/aws-provider-installer.yaml
```

### ② 설치 상태 확인
모든 워커 노드에 DaemonSet Pod가 `Running` 상태인지 확인합니다.
```bash
kubectl get daemonset,pods -n kube-system -l app=secrets-store-csi-driver
kubectl get daemonset,pods -n kube-system -l app=csi-secrets-store-provider-aws
```

### ③ 장애 시 재설치 절차
클러스터 재생성 또는 드라이버 오류 시 아래 순서로 정리 후 **① 최초 설치** 명령을 다시 실행합니다.
```bash
kubectl delete -f https://raw.githubusercontent.com/aws/secrets-store-csi-driver-provider-aws/main/deployment/aws-provider-installer.yaml --ignore-not-found
helm uninstall csi-secrets-store -n kube-system
```

---

## 3. Istio Ingress Gateway 설치 (D-16 Public Entry 연동)

우리 팀의 표준 아키텍처(D-16 결정: `Route53 → ALB → Istio Ingress Gateway → Web/Backend`)에 따라, ALB의 트래픽을 수신할 Istio Service Mesh 및 Ingress Gateway를 배포합니다.

### ① Istio Helm 차트 설치
```bash
# 1) Istio 공식 Helm 저장소 등록
helm repo add istio https://istio-release.storage.googleapis.com/charts
helm repo update

# 2) Istio 기본 CRD (Base) 설치
helm upgrade --install istio-base istio/base \
  -n istio-system \
  --create-namespace

# 3) Istiod (Service Mesh 제어면) 배포
helm upgrade --install istiod istio/istiod \
  -n istio-system \
  --wait

# 4) Istio Ingress Gateway 배포 (ALB 백엔드 타겟용)
helm upgrade --install istio-ingressgateway istio/gateway \
  -n istio-system \
  --wait
```

### ② Istio Ingress Gateway 정상 기동 확인
```bash
kubectl get pods,svc -n istio-system
```

---

## 4. DB DSN Secret CSI 마운트 Smoke 검증

운영 Backend 앱 배포 전, 인프라 레벨에서 `labbit/seoul/rds-dsn` Secret이 `/var/secrets/labbit/db-dsn` 경로로 정상 마운트되는지 검증합니다.

> **보안 주의:** 어떠한 경우에도 DSN 원문을 `cat`, `kubectl logs`, Jira 코멘트 등에 평문으로 출력하지 않습니다.

```bash
# 1) Namespace 및 ServiceAccount 준비 (아직 생성되지 않은 경우)
kubectl get ns labbit || kubectl create namespace labbit
kubectl get sa backend -n labbit || kubectl create serviceaccount backend -n labbit

# 2) Smoke Pod 및 SecretProviderClass 배포 (프로젝트 루트 기준)
kubectl apply -f runbooks/manifests/aws-secret-csi-smoke.yaml

# 3) Pod 기동 및 파일 읽기 성공 확인 ("DSN file readable" 한 줄만 출력되어야 함)
kubectl wait --for=condition=Ready pod/secret-smoke-test-pod -n labbit --timeout=60s
kubectl logs secret-smoke-test-pod -n labbit

# 4) 검증 완료 후 Smoke Pod 삭제
kubectl delete pod secret-smoke-test-pod -n labbit
```

---

## 5. 관측성 S3 버킷 및 Pod Identity 인계 (LBT-172)

관측성 담당자가 Loki(LBT-146) 및 Tempo(LBT-106)를 배포할 수 있도록, `03-data`에서 프로비저닝된 S3 버킷명과 ServiceAccount 계약을 확인하고 인계합니다.

```bash
# 1) S3 버킷명 조회 (Loki / Tempo 배포 시 helm values 입력값)
cd aws/terraform/environments/seoul/03-data
echo "Loki Bucket: $(terraform output -raw loki_s3_bucket_name)"
echo "Tempo Bucket: $(terraform output -raw tempo_s3_bucket_name)"

# 2) EKS Pod Identity 바인딩 계약 확인
# - Loki: namespace 'observability', ServiceAccount 'loki' -> labbit-seoul-loki-s3-role
# - Tempo: namespace 'observability', ServiceAccount 'tempo' -> labbit-seoul-tempo-s3-role
aws eks list-pod-identity-associations --cluster-name labbit-seoul-cluster --region ap-northeast-2
```

---

## 6. Ingress 배포, Route53 도메인 연결 및 WAF Count 연동 (LBT-50, LBT-155)

쿠버네티스 Ingress를 배포하여 ALB가 생성된 후, AWS 콘솔에 들어가지 않고 CLI 한 줄로 Route53 Alias A 레코드를 자동 등록하고, **LBT-50 원칙(정상 트래픽 확인 후 WAF 연결)**에 따라 WAF Web ACL(Count 모드)을 연계합니다.

### ① Route53 Alias A 레코드 자동 등록
```bash
# 1) Ingress에서 생성된 ALB의 DNS 조회 (호스트 주소가 뜰 때까지 대기)
ALB_DNS=$(kubectl get ingress -n istio-system -o jsonpath='{.items[0].status.loadBalancer.ingress[0].hostname}')
echo "생성된 ALB DNS: $ALB_DNS"

# 2) Route53 Hosted Zone ID 및 ALB Canonical Zone ID 조회
ZONE_ID=$(aws route53 list-hosted-zones-by-name --dns-name "jinnythecloud.cloud." --query "HostedZones[0].Id" --output text | sed 's/\/hostedzone\///')
ALB_ZONE_ID=$(aws elbv2 describe-load-balancers --region ap-northeast-2 --query "LoadBalancers[?DNSName=='$ALB_DNS'].CanonicalHostedZoneId" --output text)

# 3) Route53에 labbit.jinnythecloud.cloud Alias A 레코드 자동 등록 (UPSERT)
aws route53 change-resource-record-sets \
  --hosted-zone-id "$ZONE_ID" \
  --change-batch "{
    \"Comment\": \"Auto map labbit.jinnythecloud.cloud to ALB\",
    \"Changes\": [
      {
        \"Action\": \"UPSERT\",
        \"ResourceRecordSet\": {
          \"Name\": \"labbit.jinnythecloud.cloud\",
          \"Type\": \"A\",
          \"AliasTarget\": {
            \"HostedZoneId\": \"$ALB_ZONE_ID\",
            \"DNSName\": \"$ALB_DNS\",
            \"EvaluateTargetHealth\": false
          }
        }
      }
    ]
  }"
```

### ② Public Entry 도메인 접속 검증 (WAF 연결 전 정상 통신 확인)
```bash
# 도메인으로 HTTPS 200 OK 응답 확인
curl -I https://labbit.jinnythecloud.cloud
```

### ③ AWS WAFv2 Web ACL (Count 모드) 연결 (LBT-50, LBT-155)
HTTP/WSS 정상 통신을 확인한 후, WAF Web ACL을 ALB에 연결합니다.

> **연결 방식 안내:** Kubernetes Ingress 매니페스트에 어노테이션(`alb.ingress.kubernetes.io/wafv2-acl-arn: <WAF_ARN>`)을 넣거나, 아래 CLI로 실행 중인 ALB에 즉시 바인딩할 수 있습니다.

```bash
# 1) ALB ARN 및 WAF Web ACL ARN 조회
ALB_ARN=$(aws elbv2 describe-load-balancers --region ap-northeast-2 --query "LoadBalancers[?DNSName=='$ALB_DNS'].LoadBalancerArn" --output text)
WAF_ARN=$(cd aws/terraform/environments/seoul/02-cluster && terraform output -raw waf_web_acl_arn)

# 2) ALB에 WAF Web ACL 연결
aws wafv2 associate-web-acl \
  --web-acl-arn "$WAF_ARN" \
  --resource-arn "$ALB_ARN" \
  --region ap-northeast-2

# 3) WAF 연결 상태 확인
aws wafv2 get-web-acl-for-resource \
  --resource-arn "$ALB_ARN" \
  --region ap-northeast-2 \
  --query "WebACL.Name"
```

### ④ CloudWatch WAF Count 메트릭 확인 (LBT-155 보안 검증 Evidence)
* 실제 애플리케이션 트래픽을 발생시킨 후, CloudWatch 콘솔 또는 CLI로 메트릭을 확인합니다.
* **확인 메트릭:**
  * `labbit-seoul-alb-waf-metric` (전체 허용 트래픽)
  * `AWSManagedRulesCommonRuleSetMetric` (Count된 룰셋 매칭 트래픽)
* 이 메트릭 화면을 캡처하여 **`LBT-155` (보안 검증) 및 `LBT-55` (G4 증적)**에 첨부합니다.

---

## 7. 테스트 종료 및 리소스 정리 (Teardown & Cleanup)

과금 방지를 위해 테스트 완료 후에는 생성의 **역순**으로 리소스를 정리합니다.

### ① 사전 정리: Kubernetes Ingress / ALB 제거 
AWS Load Balancer Controller가 생성한 ALB와 Security Group이 남아 있으면 Terraform이 VPC/Subnet을 삭제할 수 없습니다. 반드시 K8s 리소스를 먼저 삭제합니다.
```bash
# Ingress 및 서비스 리소스 삭제 확인 후 AWS 상에서 ALB가 완전히 삭제되었는지 확인
kubectl get ingress -A
```

### ② Terraform 역순 삭제 (`03 → 02 → 01`)
```bash
# 1) 03-data 삭제 (RDS, Secrets Manager, S3, IAM/Pod Identity)
cd aws/terraform/environments/seoul/03-data
terraform destroy

# 2) 02-cluster 삭제 (EKS, NodeGroup, WAF, ACM, Route53)
cd ../02-cluster
terraform destroy

# 3) 01-network 삭제 (NAT Gateway, EIP, Subnet, VPC)
cd ../01-network
terraform destroy
```

### ③ Secrets Manager 재구축 정책 안내
* `03-data/main.tf`의 `aws_secretsmanager_secret`(`labbit/seoul/rds-password`, `labbit/seoul/rds-dsn`)에는 **`recovery_window_in_days = 0`**이 설정되어 있습니다.
* 따라서 `terraform destroy` 실행 시 30일 복구 대기기간 없이 즉시 삭제되며, 다음 재시험 시 동일 이름으로 즉시 `terraform apply` 재구축이 가능합니다.

### ④ 잔존 비용 리소스 최종 점검
`terraform destroy` 완료 후 아래 명령으로 과금 리소스가 남아 있지 않은지 최종 확인합니다.
```bash
# 1) 미삭제 ALB 확인
aws elbv2 describe-load-balancers --region ap-northeast-2 --query "LoadBalancers[].LoadBalancerName"

# 2) 미삭제 NAT Gateway 및 탄력적 IP(EIP) 확인
aws ec2 describe-nat-gateways --region ap-northeast-2 --filter "Name=state,Values=available,pending" --query "NatGateways[].NatGatewayId"
aws ec2 describe-addresses --region ap-northeast-2 --query "Addresses[].PublicIp"

# 3) 미삭제 EBS 볼륨 확인
aws ec2 describe-volumes --region ap-northeast-2 --query "Volumes[].{ID:VolumeId,State:State,Size:Size}"
```
