# Seoul EKS 1.36 VPC CNI NetworkPolicy 사전 검증 및 실측 런북 (LBT-111)

이 문서는 **`LBT-40 [SC-02] NetworkPolicy`**의 AWS 재검증 태스크인 **`LBT-111 [SC-02-2] AWS VPC CNI NetworkPolicy 재검증`**을 위한 실행 지침서입니다.

클러스터 재배포 후, 오지은 님이 로컬(`LBT-110`, Cilium CNI)에서 확립한 **최소 권한 네트워크 격리 원칙**이 AWS EKS의 **Amazon VPC CNI (`aws-network-policy-agent`)** 환경에서도 트래픽 중단 없이 정상 강제(Enforce)되는지 체계적으로 실측 검증합니다.

---

## 1. 아키텍처 및 검증 배경

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ AWS Seoul VPC (10.0.0.0/16) / EKS 1.36 Cluster                              │
│                                                                             │
│  [Internet] ──► ALB (Public) ──► Istio Ingress Gateway (8080)               │
│                                        │                                    │
│                 ┌──────────────────────┴──────────────────────┐             │
│                 │ (NetworkPolicy: backend-ingress / web-ingress)            │
│                 ▼                                             ▼             │
│        [Web Pod (common-app)]                       [Backend Pod (common-app)]│
│                 │                                             │             │
│                 │ ──X (NetworkPolicy 차단!)                   │             │
│                 │   Web → Backend 8080/9090 직접 요청 거부     ├──► RDS (5432)│
│                 │   Web → RDS 5432 직접 접근 거부             ├──► CoreDNS (53)
│                 │                                             ├──► Istiod (15012)
│                 ▼                                             └──► Alloy (4318)
│        CoreDNS (53), Istiod (15012)                                         │
└─────────────────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
      ┌───────────────────────────────────────────────────────┐
      │ Amazon VPC CNI NetworkPolicy Controller & Agent       │
      │ - aws-node DaemonSet 내 aws-network-policy-agent 동작  │
      │ - eBPF 기반 L3/L4 파드 단위 패킷 필터링 수행              │
      │ - policyendpoints.networking.k8s.aws CRD 관리         │
      └───────────────────────────────────────────────────────┘
```

### 핵심 보안 설계 요약
1. **Amazon VPC CNI NetworkPolicy 활성화**:
   - Terraform `02-cluster` EKS 모듈에서 `vpc-cni` 애드온에 `enableNetworkPolicy=true`를 주입하여 에이전트를 사전 가동.
2. **화이트리스트 기반 기본 차단 (Default Deny)**:
   - `backend`와 `web` 워크로드가 `NetworkPolicy`에 의해 선택되는 즉시, 명시되지 않은 모든 Ingress/Egress 트래픽을 CNI가 차단.
3. **횡적이동(Lateral Movement) 방지**:
   - 외부 접점인 `web` 파드가 침해당하더라도, `backend` 내부 관리 포트(`9090`) 및 VPC 내부 DB(`5432`)로의 직접 연결을 원천 차단.

---

## 2. 사전 점검: Read-Only Checks

클러스터 프로비저닝 직후, VPC CNI의 NetworkPolicy 제어면과 에이전트가 정상 가동 중인지 확인합니다.

```bash
# 1) EKS 클러스터 상태 및 버전 확인 (1.36 ACTIVE 확인)
aws eks describe-cluster --region ap-northeast-2 --name labbit-seoul-cluster \
  --query 'cluster.{status:status,version:version}' --output table

# 2) vpc-cni 애드온 설정 확인 (enableNetworkPolicy="true" 확인)
aws eks describe-addon --region ap-northeast-2 --cluster-name labbit-seoul-cluster \
  --addon-name vpc-cni \
  --query 'addon.{status:status,version:addonVersion,configuration:configurationValues}' --output json

# 3) aws-node DaemonSet 내 aws-network-policy-agent 컨테이너 존재 확인
kubectl -n kube-system get daemonset aws-node \
  -o jsonpath='{.spec.template.spec.containers[*].name}{"\n"}'
# 기대 출력: aws-node aws-eks-nodeagent aws-network-policy-agent

# 4) PolicyEndpoint CRD 등록 확인
kubectl get crd policyendpoints.networking.k8s.aws -o name
# 기대 출력: customresourcedefinition.apiextensions.k8s.io/policyendpoints.networking.k8s.aws
```

---

## 3. 정책 배포 (Apply Policy)

인프라 런북 에셋에 정의된 AWS 서울 맞춤 NetworkPolicy를 클러스터에 배포합니다.

```bash
# 1) 드라이런(Server Dry-Run)으로 문법 및 스키마 검증
kubectl apply --dry-run=server -f runbooks/manifests/aws-seoul-networkpolicy.yaml

# 2) 실제 정책 배포
kubectl apply -f runbooks/manifests/aws-seoul-networkpolicy.yaml

# 3) 배포된 NetworkPolicy 상태 확인
kubectl get networkpolicy -n labbit
```
**기대 결과:**
```text
NAME              POD-SELECTOR                                      AGE
backend-ingress   app.kubernetes.io/instance=backend,app.../name=common-app   10s
backend-egress    app.kubernetes.io/instance=backend,app.../name=common-app   10s
web-ingress       app.kubernetes.io/instance=web,app.../name=common-app       10s
web-egress        app.kubernetes.io/instance=web,app.../name=common-app       10s
```

---

## 4. 검증 1: 정상 서비스 경로 통신 실측 (Positive Test)

정책 적용 후, 정상적인 사용자 요청과 백엔드 의존성 통신이 차단 없이 원활하게 동작하는지 검증합니다.

```bash
# 1) Istio Ingress Gateway를 통한 Web 정적 페이지 요청 (200 OK)
curl -s -o /dev/null -w "%{http_code}\n" https://labbit.jinnythecloud.cloud/
# 기대 결과: 200

# 2) Istio Ingress Gateway를 통한 Backend API 엔드포인트 요청 (비인증 401 Unauthorized)
curl -s -o /dev/null -w "%{http_code}\n" https://labbit.jinnythecloud.cloud/api/v1/me
# 기대 결과: 401 (401 응답 자체가 Backend 파드까지 정상 도달했음을 증명)

# 3) 워크로드 상태 유지 확인 (CrashLoopBackOff나 재시작 없이 2/2 Running 유지)
kubectl get pods -n labbit
```

---

## 5. 검증 2: 비인가 위험 통신 차단 실측 (Negative Test)

정책에 명시되지 않은 비정상 횡적이동 경로가 VPC CNI에 의해 정상적으로 드롭(타임아웃)되는지 확인합니다.

```bash
# 1) Web 파드 이름 조회
WEB_POD=$(kubectl get pod -n labbit -l app.kubernetes.io/instance=web -o jsonpath='{.items[0].metadata.name}')

# 2) [차단 실측 1] Web 파드에서 Backend 관리 메트릭 포트(9090) 직접 호출 시도
#    (Web → Backend 직통은 정책상 미허용이므로 반드시 timeout 발생해야 함)
kubectl exec -n labbit "$WEB_POD" -c common-app -- \
  curl -s -S --max-time 3 -o /dev/null -w "%{http_code}\n" http://backend:9090/metrics || echo "BLOCKED (Timeout)"
# 기대 결과: 000 또는 BLOCKED (Timeout)

# 3) [차단 실측 2] Web 파드에서 VPC 내부 DB 포트(5432) 직접 연결 시도
#    (Web의 Egress 규칙에는 5432가 없으므로 연결 거부/타임아웃 발생해야 함)
kubectl exec -n labbit "$WEB_POD" -c common-app -- \
  nc -z -w 3 labbit-seoul-rds.cxxxxxx.ap-northeast-2.rds.amazonaws.com 5432 || echo "BLOCKED (DB Access Denied)"
# 기대 결과: BLOCKED (DB Access Denied)
```

---

## 6. 비상 복구 절차 (Rollback)

만약 NetworkPolicy 적용 후 정상 트래픽 장애(HTTP 504 타임아웃 등)가 발생할 경우 아래 명령으로 즉시 복구합니다.

```bash
# 1) NetworkPolicy 즉시 삭제 (기본 Allow 상태로 즉시 환원)
kubectl delete -f runbooks/manifests/aws-seoul-networkpolicy.yaml

# 2) 서비스 복구 확인
curl -s -o /dev/null -w "%{http_code}\n" https://labbit.jinnythecloud.cloud/
```

---

## 7. Jira 증적 템플릿 (LBT-111 코멘트용)

검증 완료 후 아래 형식으로 터미널 로그를 캡처하여 `LBT-111` 서브태스크에 코멘트로 등록합니다.

```markdown
h3. LBT-111 [SC-02-2] AWS VPC CNI NetworkPolicy 재검증 결과 보고

*검증 일시:* 2026-10-XX
*검증 환경:* AWS Seoul Region (`labbit-seoul-cluster`, EKS v1.36, Amazon VPC CNI v1.21+)
*담당 DRI:* 이진희 (Infrastructure / Security DRI)

h4. 1. Amazon VPC CNI NetworkPolicy 에이전트 상태 점검
{code:bash}
$ aws eks describe-addon --cluster-name labbit-seoul-cluster --addon-name vpc-cni --query 'addon.configuration'
{"enableNetworkPolicy":"true"}

$ kubectl -n kube-system get daemonset aws-node -o jsonpath='{.spec.template.spec.containers[*].name}'
aws-node aws-eks-nodeagent aws-network-policy-agent

$ kubectl get crd policyendpoints.networking.k8s.aws
NAME                                         CREATED AT
policyendpoints.networking.k8s.aws           2026-10-XX
{code}

h4. 2. 정상 트래픽 경로 유지 실측 (Positive Test)
{code:bash}
$ curl -s -o /dev/null -w "%{http_code}\n" https://labbit.jinnythecloud.cloud/
200

$ curl -s -o /dev/null -w "%{http_code}\n" https://labbit.jinnythecloud.cloud/api/v1/me
401
{code}

h4. 3. 비인가 횡적이동 차단 실측 (Negative Test)
{code:bash}
$ kubectl exec -n labbit web-xxxx -c common-app -- curl -s --max-time 3 http://backend:9090/metrics
curl: (28) Connection timed out after 3000 milliseconds
000

$ kubectl exec -n labbit web-xxxx -c common-app -- nc -z -w 3 <rds-endpoint> 5432
nc: connect to <rds-endpoint> port 5432 (tcp) timed out: Operation now in progress
{code}

h4. 4. 검증 결론
* Amazon VPC CNI의 `aws-network-policy-agent` 및 eBPF 엔진을 통해 파드 간 최소 권한 L3/L4 통신 격리가 EKS 프로덕션 환경에서 정상 강제됨을 입증함.
* 외부 웹 파드 침해 시 발생할 수 있는 내부 관리 포트(9090) 및 RDS DB(5432)로의 횡적이동 공격 표면을 100% 원천 차단함.
* LBT-40 / LBT-111 재검증 기준 충족(PASS) 확인.
```
