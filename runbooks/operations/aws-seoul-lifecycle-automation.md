# AWS Seoul 인프라 라이프사이클 자동화 런북

본 문서는 `scripts/` 디렉터리에 구축된 원클릭 프로비저닝(`deploy-seoul.ps1`), Teardown(`destroy-seoul.ps1`), 및 DNS/ALB 바인딩(`bind-dns.ps1`) 스크립트의 표준 사용 절차를 정의합니다.

---

## 1. 사전 요구사항
* AWS CLI v2 (ap-northeast-2 리전 및 대상 계정 `299311846289` 로그인 완료)
* Terraform v1.5+
* kubectl v1.28+

---

## 2. 전체 인프라 원클릭 배포 (Provisioning)

터미널(PowerShell)에서 아래 명령어 실행 시 `global/ecr` ➡️ `01-network` ➡️ `02-cluster` ➡️ `03-data` ➡️ `DNS 바인딩`까지 전자동 순차 프로비저닝됩니다.

```powershell
.\scripts\deploy-seoul.ps1
```

### 배포 파이프라인 단계별 세부 내역:
1. **[Step 0] `global/ecr`**: 영구 보존용 공통 ECR(`backend`, `web`) 저장소 및 GitHub Actions OIDC Role 생성
2. **[Step 1] `seoul/01-network`**: VPC, Private/Database 서브넷, Single NAT Gateway, S3 Gateway Endpoint
3. **[Step 2] `seoul/02-cluster`**: EKS 1.36 클러스터, 6노드 그룹, LBC, Istio CNI/Gateway, WAF WebACL, ALB Ingress
   - 완료 후 로컬 `kubeconfig` 자동 갱신 (`aws eks update-kubeconfig`)
4. **[Step 3] `seoul/03-data`**: DR 연계용 PostgreSQL 16.15 (Multi-AZ, gp3, 백업 7일), Secrets Manager, 관측성 S3/Pod Identity, **전용 SSM 사설 관리 EC2(t3.micro)**
5. **[Step 4] DNS 바인딩**: 배포 완료 프롬프트에서 `Y` 입력 시 Route53 `labbit.jinnythecloud.cloud` 및 `*.preview...` A 레코드를 서울 ALB DNS로 자동 바인딩

---

## 3. DNS 단독 바인딩 (Route53 -> ALB)

ALB가 이미 생성되어 있는 상태에서 도메인 연결만 갱신하거나 확인하려는 경우:

```powershell
.\scripts\bind-dns.ps1
```

---

## 4. 전체 인프라 원클릭 정리 (Teardown / Cleanup)

테스트 종료 후 야간/주말 비용 방지를 위해 인프라를 완전히 회수할 때 실행합니다. VPC 종속성(Dependency Lock) 에러를 방지하기 위해 안전한 역순으로 삭제합니다.

```powershell
.\scripts\destroy-seoul.ps1
```

### 파괴 파이프라인 단계별 세부 내역:
1. **[Step 0] K8s Ingress 선삭제 및 AWS ALB 삭제 대기**: AWS 상에서 ALB가 완전히 삭제될 때까지 Polling 대기
2. **[Step 1] `seoul/03-data` 파괴**: RDS, Secrets Manager, 관측성 S3 버킷, 관리 EC2 삭제
3. **[Step 2] `seoul/02-cluster` 파괴**: EKS 클러스터, 노드 그룹, WAF 삭제
4. **[Step 3] `seoul/01-network` 파괴**: VPC, 서브넷, NAT Gateway 회수
*(참고: 영구 보존용 `global/ecr` 및 `global/budgets`는 과금이 거의 발생하지 않으므로 삭제 대상에서 제외됩니다)*
