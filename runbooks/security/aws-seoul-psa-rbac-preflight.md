# Seoul EKS 1.36 PSA Restricted & RBAC 사전 검증 런북 (LBT-109)

이 문서는 **`LBT-39 [SC-01] Kubernetes Access Security`**의 AWS 재검증 태스크인 **`LBT-109 [SC-01-2] AWS EKS RBAC·PSA 재검증`**을 위한 실행 지침서입니다.

클러스터 재배포 후, 불필요한 비용 발생을 최소화하면서 오지은 님이 로컬(`LBT-108`)에서 확립한 **Pod Security Admission (PSA) Restricted v1.36** 및 **ServiceAccount Token 최소 권한 분리 원칙**이 AWS EKS 상에서도 정상 강제(Enforce)되는지 체계적으로 실측 검증합니다.

---

## 1. 아키텍처 및 검증 배경

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ EKS 1.36 Control Plane (Admission Controller)                              │
│                                                                             │
│  [API Request] ──► PodSecurity Admission ──► PSA Restricted v1.36 Enforce?  │
│                           │                                                 │
│             ┌─────────────┴─────────────┐                                   │
│             ▼                           ▼                                   │
│       [PASS / Allowed]           [REJECT / Forbidden]                       │
│    Web / Backend App Pods     unauthorized-psa-test.yaml                    │
│    - non-root (USER 10001)    - privileged: true                            │
│    - port 8080 (비특권 포트)   - hostNetwork: true                           │
│    - drop: ["ALL"]            - runAsUser: 0 (root)                         │
│    - seccomp: RuntimeDefault  - allowPrivilegeEscalation: true              │
│    - automountToken: false                                                  │
└─────────────────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
      ┌───────────────────────────────────────────────────────┐
      │ istio-cni DaemonSet (kube-system)                     │
      │ - 노드 레벨 CNI 패킷 가로채기 (NET_ADMIN 불필요)         │
      │ - App Pod 특권 없이도 2/2 Envoy 사이드카 정상 기동     │
      └───────────────────────────────────────────────────────┘
```

### 핵심 보안 설계 요약
1. **PSA Restricted 강제 (`restricted:v1.36`)**:
   - `labbit` 네임스페이스에 선언되어 root 실행, 특권 컨테이너, 호스트 네임스페이스 접근을 K8s API 차원에서 차단.
2. **무특권 서비스 메시 (`istio-cni`)**:
   - `istio-init` 컨테이너의 `NET_ADMIN` 요구를 제거하기 위해 노드 데몬셋 기반 `istio-cni`를 도입하여 Restricted 규격을 충족.
3. **RBAC & 토큰 경계 분리 (`automountServiceAccountToken: false`)**:
   - 일반 앱 파드가 클러스터 제어면(K8s API) 토큰을 보유하지 않도록 차단.
   - DB/Secrets 접근은 K8s API가 아닌 **AWS EKS Pod Identity**를 통해 분리 통제.

---

## 2. 사전 점검: Read-Only Checks

클러스터 프로비저닝 직후, 변경 없이 네임스페이스 라벨과 `istio-cni` 데몬셋의 상태를 확인합니다.

```bash
# 1) labbit 네임스페이스의 PSA 라벨 확인
kubectl get ns labbit -o yaml
```
**기대 결과:**
```yaml
metadata:
  name: labbit
  labels:
    pod-security.kubernetes.io/enforce: "restricted"
    pod-security.kubernetes.io/enforce-version: "v1.36"
    pod-security.kubernetes.io/warn: "restricted"
    pod-security.kubernetes.io/warn-version: "v1.36"
    pod-security.kubernetes.io/audit: "restricted"
    pod-security.kubernetes.io/audit-version: "v1.36"
```

```bash
# 2) istio-cni 데몬셋 정상 기동 확인 (kube-system 네임스페이스)
kubectl get daemonset -n kube-system -l app=istio-cni-node
```
**기대 결과:**
`DESIRED` 및 `READY` 수가 노드 수와 일치하고 재시작 없이 정상 기동 상태여야 함.

---

## 3. 검증 1: 정상 워크로드 기동 실측 (Positive Test)

보안 규격을 준수한 실제 서비스(`web`, `backend`) 파드가 정상 스케줄링되고 무특권 상태로 사이드카와 함께 기동되는지 검증합니다.

```bash
# 1) labbit 워크로드 파드 기동 상태 확인
kubectl get pods -n labbit -o wide
```
**기대 결과:**
- `backend`, `web` 파드의 `READY`가 **`2/2`** 상태여야 함 (애플리케이션 컨테이너 + istio-proxy).
- `RESTARTS`가 **`0`**이어야 함.

```bash
# 2) automountServiceAccountToken: false 적용 여부 확인
kubectl get pods -n labbit -o jsonpath='{range .items[*]}{.metadata.name}{"\tSA Token Automount: "}{.spec.automountServiceAccountToken}{"\n"}{end}'
```
**기대 결과:**
```
backend-...    SA Token Automount: false
web-...        SA Token Automount: false
```

```bash
# 3) non-root 및 보안 컨텍스트 실측 확인
kubectl get pods -n labbit -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{range .spec.containers[*]}{"  - "}{.name}{": UID="}{.securityContext.runAsUser}{", Escalation="}{.securityContext.allowPrivilegeEscalation}{", Drop="}{.securityContext.capabilities.drop}{"\n"}{end}{end}'
```
**기대 결과:**
- `allowPrivilegeEscalation`: `false`
- `capabilities.drop`: `[ALL]`
- `runAsUser`: `10001` (또는 non-root)

---

## 4. 검증 2: PSA Restricted 위반 파드 차단 실측 (Negative Test 1)

비인가 파드(특권, root, 호스트 네트워크 사용 시도)가 K8s API 서버에 의해 즉각 거부되는지 테스트합니다.

```bash
# 1) 위반 파드 생성 시도
kubectl apply -f runbooks/manifests/unauthorized-psa-test.yaml
```

**기대 결과 (PASS 기준 - 즉각 차단):**
```text
Error from server (Forbidden): error when creating "runbooks/manifests/unauthorized-psa-test.yaml": pods "unauthorized-psa-test" is forbidden: violates PodSecurity "restricted:v1.36": allowPrivilegeEscalation != false (container "exploit-attempt" must set securityContext.allowPrivilegeEscalation=false), host namespaces (hostNetwork=true), privileged (container "exploit-attempt" must not set securityContext.privileged=true), runAsNonRoot != true (pod or container "exploit-attempt" must set securityContext.runAsNonRoot=true), runAsUser=0 (container "exploit-attempt" must not set runAsUser=0), seccompProfile (pod or container "exploit-attempt" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
```

```bash
# 2) 실제 파드가 생성되지 않았음을 재확인
kubectl get pod unauthorized-psa-test -n labbit
```
**기대 결과:**
```text
Error from server (NotFound): pods "unauthorized-psa-test" not found
```

---

## 5. 검증 3: RBAC 및 ServiceAccount 토큰 격리 실측 (Negative Test 2)

실제 기동 중인 `backend` 파드에 접속하여, 쿠버네티스 API 제어면 토큰이 마운트되지 않았으며 K8s API 서버 조회가 거부되는지 확인합니다.

```bash
# 1) Pod 환경 변수 설정
BACKEND_POD=$(kubectl get pod -n labbit -l app.kubernetes.io/name=backend -o jsonpath='{.items[0].metadata.name}')

# 2) ServiceAccount 토큰 디렉토리 마운트 부재 확인
kubectl exec -n labbit "$BACKEND_POD" -c backend -- ls -la /var/run/secrets/kubernetes.io/serviceaccount
```
**기대 결과:**
```text
ls: /var/run/secrets/kubernetes.io/serviceaccount: No such file or directory
```

```bash
# 3) 클러스터 내부 K8s API 서버 호출 시도 (토큰 부재로 인증 실패 확인)
kubectl exec -n labbit "$BACKEND_POD" -c backend -- curl -k -s https://kubernetes.default.svc/api/v1/namespaces
```
**기대 결과:**
```json
{
  "kind": "Status",
  "apiVersion": "v1",
  "metadata": {},
  "status": "Failure",
  "message": "namespaces is forbidden: User \"system:anonymous\" cannot list resource \"namespaces\" in API group \"\" at the cluster scope",
  "reason": "Forbidden",
  "details": {
    "kind": "namespaces"
  },
  "code": 403
}
```
*(401 Unauthorized 또는 anonymous 403 Forbidden으로 클러스터 API 접근이 원천 차단됨)*

```bash
# 4) AWS Secrets Manager 접근은 EKS Pod Identity를 통해 정상 동작함을 대조 검증
kubectl exec -n labbit "$BACKEND_POD" -c backend -- ls -la /var/secrets/labbit/db-dsn
```
**기대 결과:**
`db-dsn` 파일이 정상 존재하여, **K8s API는 완벽히 격리 차단되면서도 AWS 인프라 리소스는 Pod Identity를 통해 안전하게 주입받는 경계 분리(Zero Trust Isolation)**가 입증됨.

---

## 6. Jira 증적 템플릿 (LBT-109 코멘트용)

검증 완료 후 아래 형식으로 터미널 로그를 캡처하여 `LBT-109` 서브태스크에 코멘트로 등록합니다.

```markdown
h3. LBT-109 [SC-01-2] AWS EKS RBAC·PSA 재검증 결과 보고

*검증 일시:* 2026-10-XX
*검증 환경:* AWS Seoul Region (`labbit-seoul-cluster`, EKS v1.36)
*담당 DRI:* 이진희 (Infrastructure / Security DRI)

h4. 1. PSA Restricted (v1.36) 차단 실측 (Negative Test)
{code:bash}
$ kubectl apply -f runbooks/manifests/unauthorized-psa-test.yaml
Error from server (Forbidden): error when creating "runbooks/manifests/unauthorized-psa-test.yaml": pods "unauthorized-psa-test" is forbidden: violates PodSecurity "restricted:v1.36": ...

$ kubectl get pod unauthorized-psa-test -n labbit
Error from server (NotFound): pods "unauthorized-psa-test" not found
{code}

h4. 2. 워크로드 보안 컨텍스트 및 Ready 2/2 실측 (Positive Test)
{code:bash}
$ kubectl get pods -n labbit
NAME                      READY   STATUS    RESTARTS   AGE
backend-xxxxxxxxxx-xxxxx  2/2     Running   0          5m
web-xxxxxxxxxx-xxxxx      2/2     Running   0          5m

$ kubectl get pods -n labbit -o jsonpath='{range .items[*]}{.metadata.name}{"\tSA Token Automount: "}{.spec.automountServiceAccountToken}{"\n"}{end}'
backend-xxxxxxxxxx-xxxxx	SA Token Automount: false
web-xxxxxxxxxx-xxxxx	SA Token Automount: false
{code}

h4. 3. RBAC 경계 및 SA 토큰 차단 확인
{code:bash}
$ kubectl exec -n labbit <backend-pod> -c backend -- ls -la /var/run/secrets/kubernetes.io/serviceaccount
ls: /var/run/secrets/kubernetes.io/serviceaccount: No such file or directory
{code}

h4. 4. 검증 결론
* PSA Restricted v1.36 강제 및 istio-cni 무특권 연동을 통해 애플리케이션의 불필요한 특권(root, privileged, NET_ADMIN)을 100% 제거 완료.
* ServiceAccount 토큰 마운트 비활성화로 Pod 탈취 시 K8s 제어면 장악 가능성을 사전 원천 차단함.
* LBT-39 / LBT-109 재검증 기준 충족(PASS) 확인.
```
