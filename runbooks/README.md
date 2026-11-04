# Labbit Infrastructure Runbooks & Operations Catalog

본 디렉터리는 **Labbit 클라우드 인프라의 표준 운영 절차서(Runbook), 보안 검증 가이드, 관측성 연동 문서 및 검증 매니페스트**를 관리하는 중앙 카탈로그입니다.

---

## 1. 디렉터리 구조 및 분류 기준

현업 SRE/DevOps 표준에 따라 문서의 목적과 생명주기(Lifecycle)에 맞추어 4대 영역으로 격리되어 있습니다.

```text
runbooks/
├── README.md                      # [색인] 런북 종합 카탈로그 (현재 문서)
│
├── operations/                    # 1. 인프라 프로비저닝, 노드/워크로드 배치, 라이프사이클
│   ├── aws-seoul-runbook.md
│   ├── aws-lifecycle-runbook.md
│   ├── aws-seoul-workload-placement.md
│   └── aws-seoul-ebs-controller-placement.md
│
├── security/                      # 2. 보안 정책, 접근 제어, 컴플라이언스 검증
│   ├── aws-seoul-networkpolicy-preflight.md
│   ├── aws-seoul-psa-rbac-preflight.md
│   ├── aws-seoul-kms-admin-role.md
│   └── aws-secret-csi-smoke.md
│
├── observability/                 # 3. 모니터링, 로깅, 트레이싱 연동
│   └── aws-seoul-grafana-cloudwatch.md
│
├── manifests/                     # 4. 검증 및 테스트용 Kubernetes 매니페스트 (YAML)
│   ├── aws-secret-csi-smoke.yaml
│   ├── aws-seoul-networkpolicy.yaml
│   ├── unauthorized-psa-test.yaml
│   └── unauthorized-secret-test.yaml
│
├── evidence/                      # [증적] JIRA 및 보안/릴리즈 검증 결과 캡처 및 아티팩트
└── validation-logs/               # [로그] 클러스터 사전 검증 터미널 로그 원문
```

---

## 2. 상황별 빠른 가이드 (Quick Navigation)

G5 전 Osaka Infra 인수·전환·검증 준비: [LBT-57 Osaka 준비안](operations/aws-osaka-pre-g5.md) (Warm Standby 확정, Infra/Data IaC·로컬 검증 준비, 실제 AWS 검증 전).

서울 재배포 Source와 DR 관리: [재배포](operations/aws-seoul-dr-redeploy.md) · [Migration/합성 데이터 EKS Job](operations/aws-seoul-db-jobs.md) · [전용 사설 EC2+SSM](operations/aws-seoul-db-management.md) (로컬 준비, AWS 미적용).

| 작업 상황 | 목적 | 권장 런북 |
| :--- | :--- | :--- |
| **인프라 전체 배포** | Seoul 리전 01 ➔ 02 ➔ 03 프로비저닝 및 기본 서비스 연계 | [aws-seoul-runbook.md](operations/aws-seoul-runbook.md) |
| **인프라 전체 파괴** | 과금 방지를 위한 03 ➔ 02 ➔ 01 역순 안전 Teardown | [aws-lifecycle-runbook.md](operations/aws-lifecycle-runbook.md) |
| **K8s Pod 격리 검증** | VPC CNI NetworkPolicy 4종 규칙 적용 및 통신 통제 테스트 | [aws-seoul-networkpolicy-preflight.md](security/aws-seoul-networkpolicy-preflight.md) |
| **K8s 접근 보안 검증** | EKS PSA Restricted v1.36 차단 및 SA 토큰 격리 검증 | [aws-seoul-psa-rbac-preflight.md](security/aws-seoul-psa-rbac-preflight.md) |
| **DB Secret 연동 점검** | Secrets Store CSI + ASCP 드라이버 정상 동작 Smoke 테스트 | [aws-secret-csi-smoke.md](security/aws-secret-csi-smoke.md) |
| **노드 그룹/테인트 운영** | Core / Platform / App 노드 라벨 및 테인트 스케줄링 | [aws-seoul-workload-placement.md](operations/aws-seoul-workload-placement.md) |
| **EBS 스토리지 제어** | EBS CSI Controller 노드 배치 및 토폴로지 설정 | [aws-seoul-ebs-controller-placement.md](operations/aws-seoul-ebs-controller-placement.md) |
| **KMS 암호화 키 관리** | KMS Admin 전용 역할 생성 및 EKS Secret 키 분리 | [aws-seoul-kms-admin-role.md](security/aws-seoul-kms-admin-role.md) |
| **CloudWatch 모니터링** | Grafana 연동용 최소 권한 CloudWatch Pod Identity 설정 | [aws-seoul-grafana-cloudwatch.md](observability/aws-seoul-grafana-cloudwatch.md) |

---

## 3. 세부 문서 목록

### Operations (운영 및 라이프사이클)
- [aws-seoul-runbook.md](operations/aws-seoul-runbook.md): AWS Seoul 리전 Primary 인프라(VPC, EKS, RDS) 프로비저닝, ALB, Istio Ingress Gateway, WAF 연계 표준 가이드.
- [aws-lifecycle-runbook.md](operations/aws-lifecycle-runbook.md): 예산 보호를 위한 인프라 생성 순서(`01 → 02 → 03`) 및 100% 고립 리소스 없는 클린업(`03 → 02 → 01`) 가이드.
- [aws-seoul-workload-placement.md](operations/aws-seoul-workload-placement.md): EKS 노드 그룹 역할(`core`, `platform`, `app`) 분리와 테인트(Taint) 기반 워크로드 격리 기준.
- [aws-seoul-ebs-controller-placement.md](operations/aws-seoul-ebs-controller-placement.md): AWS EBS CSI 드라이버 컨트롤러의 `platform` 노드 분리 배치 및 안정성 가이드.

### Security (보안 및 컴플라이언스)
- [aws-seoul-networkpolicy-preflight.md](security/aws-seoul-networkpolicy-preflight.md): AWS VPC CNI NetworkPolicy 활성화 상태 및 인그레스/이그레스 4대 보안 정책 차단 사전 검증 절차.
- [aws-seoul-psa-rbac-preflight.md](security/aws-seoul-psa-rbac-preflight.md): EKS 1.36 PSA Restricted 네임스페이스 격리 및 ServiceAccount 토큰 비인가 사용 방지 사전 검증 절차.
- [aws-seoul-kms-admin-role.md](security/aws-seoul-kms-admin-role.md): 루트 계정 의존도를 낮추고 IAM 보안 원칙을 준수하기 위한 KMS Key Admin 분리 및 EKS 연계 절차.
- [aws-secret-csi-smoke.md](security/aws-secret-csi-smoke.md): AWS Secrets Manager에 저장된 DB 자격 증명을 Pod 내 파일로 안전하게 마운트하는 Smoke 테스트 절차.

### Observability (관측성)
- [aws-seoul-grafana-cloudwatch.md](observability/aws-seoul-grafana-cloudwatch.md): Grafana에서 AWS CloudWatch 메트릭을 조회하기 위한 읽기 전용 EKS Pod Identity 바인딩 절차.

### Manifests (테스트 및 실습용 K8s YAML)
- [aws-secret-csi-smoke.yaml](manifests/aws-secret-csi-smoke.yaml): Secrets Store CSI 동작 검증용 단기 실행 Smoke Pod.
- [aws-seoul-networkpolicy.yaml](manifests/aws-seoul-networkpolicy.yaml): EKS 네임스페이스에 적용되는 4대 VPC CNI NetworkPolicy 정의.
- [unauthorized-psa-test.yaml](manifests/unauthorized-psa-test.yaml): PSA Restricted 위반(root 권한, 호스트 네임스페이스 등)으로 배포 차단을 유도하는 보안 검증 Pod.
- [unauthorized-secret-test.yaml](manifests/unauthorized-secret-test.yaml): 비인가 ServiceAccount의 Secret 마운트 시도 차단을 유도하는 보안 검증 Pod.

- [LBT-57 사용자 결정/제공 목록](operations/aws-osaka-user-decisions.md) — AWS 미적용, source backup0 blocker 및 미승인 후보 구성
- [LBT-57 적용 전 최종 audit](evidence/2026-10-29-LBT-57-prelaunch-audit.md) — 3개 root/Mock/렌더/실제 metadata 조회 구분

- [LBT-57 선택 구성·Spot 비용](operations/aws-osaka-spot-capacity.md) — service Spot/전용관측0, AWS 미적용

배포 제품 후보: [App revision·Backend digest·Migration 전체 checksum](inputs/seoul-dr-product-candidate.json). Fixture와 EKS Job 생성기가 같은 후보를 재대조하며, 최종 실행 승인·실환경 검증과 구분합니다.
