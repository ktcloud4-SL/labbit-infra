# AWS Secret CSI 주입 구조 및 스모크 테스트 가이드

> **관련 티켓**: LBT-62 ([G1-Prep] AWS1 Minimal Infra / Secret Readiness), LBT-98 (Secret CSI 주입 구조 구현 및 오프라인 검증 완료)  
> **목적**: EKS 애플리케이션 파드가 AWS Secrets Manager의 DB 비밀번호를 로컬과 동일한 파일 경로(`/mnt/secrets/db-password`)로 안전하게 주입받는지 검증

---

## 1. 파일 계약 (File Contract) 기준

* **Local K8s**: Kubernetes Secret ➔ Read-only file mount (`/mnt/secrets/db-password`)
* **AWS EKS**: Secrets Manager (`labbit/seoul/rds-password`) ➔ EKS Pod Identity (`labbit-app-sa`) ➔ Secrets Store CSI Driver + ASCP ➔ Read-only file mount (`/mnt/secrets/db-password`)
* **원칙**: 인프라 환경이 바뀌어도 **애플리케이션 컨테이너 내부의 파일 경로 및 읽기 방식은 100% 동일하게 유지**합니다.

---

## 2. 역할 분담 (R&R)

* **Infra**:
  * Secrets Manager (`labbit/seoul/rds-password`) 및 랜덤 암호 생성 (`03-data/main.tf`)
  * IAM Policy & Role, EKS Pod Identity Association 구성 (`03-data/main.tf`)
  * EKS Pod Identity Agent 애드온 활성화 (`modules/eks/main.tf`)
* **Platform**:
  * EKS 클러스터에 Secrets Store CSI Driver 및 AWS Provider(ASCP) Helm 설치
  * 네임스페이스 및 `labbit-app-sa` ServiceAccount 생성
* **Application**:
  * 컨테이너 내부 마운트 경로 확인 및 애플리케이션 연동

---

## 3. 검증용 매니페스트 (Smoke Test Manifest)

### Step 1: SecretProviderClass 정의
AWS Secrets Manager의 비밀값을 쿠버네티스 파일 시스템으로 매핑합니다.

```yaml
apiVersion: secrets-store.csi.x-k8s.io/v1
kind: SecretProviderClass
metadata:
  name: labbit-db-secret-provider
  namespace: default
spec:
  provider: aws
  parameters:
    objects: |
      - objectName: "labbit/seoul/rds-password"
        objectType: "secretsmanager"
        objectAlias: "db-password"
```

### Step 2: 스모크 테스트 파드 배포
Pod Identity로 권한을 부여받은 ServiceAccount(`labbit-app-sa`)를 장착하고 비밀번호 파일 마운트를 검증합니다.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: secret-smoke-test-pod
  namespace: default
spec:
  serviceAccountName: labbit-app-sa
  containers:
  - name: busybox
    image: public.ecr.aws/docker/library/busybox:latest
    command: ["sh", "-c", "echo 'Secret successfully mounted:'; cat /mnt/secrets/db-password; sleep 3600"]
    volumeMounts:
    - name: secret-volume
      mountPath: "/mnt/secrets"
      readOnly: true
  volumes:
  - name: secret-volume
    csi:
      driver: secrets-store.csi.k8s.io
      readOnly: true
      volumeAttributes:
        secretProviderClass: "labbit-db-secret-provider"
```

---

## 4. 검증 명령어 및 결과 확인

```bash
# 1. 매니페스트 적용
kubectl apply -f runbooks/aws-secret-csi-smoke.yaml # 또는 상기 yaml 적용

# 2. 파드 상태 확인 (Running 확인)
kubectl get pod secret-smoke-test-pod

# 3. 로그를 통해 마운트된 비밀번호 확인
kubectl logs secret-smoke-test-pod

# 4. 검증 완료 후 테스트 리소스 정리 (비용 및 잔존 리소스 방지)
kubectl delete pod secret-smoke-test-pod
kubectl delete secretproviderclass labbit-db-secret-provider
```
