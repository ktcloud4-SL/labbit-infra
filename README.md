# Labbit Infrastructure

Labbit의 **Local Kubernetes 사전환경**과 **AWS 운영 인프라**를 코드와 검증 기록으로 관리하는 저장소입니다.

> 초기 Local 구성 스냅샷: 2026-09-23  
> 당시 확인 사항: Local kubeadm Node/Worker bootstrap 자동화와 6개 Node Ready를 기록했습니다. 선언 라벨·Worker 재프로비저닝 검증은 당시 잔여였습니다. 이 문구는 현재 완료 상태를 뜻하지 않으며, 최신 Task/검증 Evidence는 Jira에서 확인합니다.

## 저장소 책임

이 저장소에서 관리할 범위는 다음과 같습니다.

- VMware Workstation 기반 Local Multi-VM 구성
- Local Kubernetes bootstrap과 공통 기반 네트워크
- Local PostgreSQL 실행 기반과 관리 경로
- AWS Terraform 기반 VPC, EKS, RDS, S3, IAM, LB 등
- 환경 구축·검증·복구 Runbook과 실행 증거

다음 항목은 이 저장소의 직접 책임이 아닙니다.

- 애플리케이션 코드, DB Migration, API·Realtime 계약, Runtime Contract: [labbit-app](https://github.com/ktcloud4-SL/labbit-app)
- Connector의 OpenStack 제어 로직과 고객 Credential 관리
- 학생 실습 VM 내부의 교육용 Kubernetes
- 팀 결정·정책·담당자·일정의 원본 관리

현재 저장소 역할은 실제 Git 기준으로 구분합니다. Application/Runtime Contract는 [labbit-app](https://github.com/ktcloud4-SL/labbit-app), Kubernetes Helm·Argo CD·Istio 배포 정의는 [labbit-gitops](https://github.com/ktcloud4-SL/labbit-gitops), Local/AWS Infrastructure·Terraform·실행 Runbook은 이 저장소가 원본입니다. 배포 선언이 있다는 사실만으로 실제 Runtime 검증 완료를 의미하지 않습니다.

## 현재 Architecture Baseline

| 영역 | Local 1차 | AWS 목표 |
| --- | --- | --- |
| 실행 환경 | VMware Workstation Multi-VM | Amazon EKS |
| Kubernetes | kubeadm 1.36.4 + Ansible Node/Worker bootstrap | EKS 1.36 목표 |
| CNI | Cilium 1.20.2 설치·6개 Node Ready 확인 | Amazon VPC CNI |
| 공통 네트워크 정책 | 표준 `networking.k8s.io/v1` NetworkPolicy | 표준 NetworkPolicy + VPC CNI 기능 검증 |
| Service Mesh | Istio + Istio CNI 조합 검증 | EKS 내부 SaaS 구간에 Istio 적용 |
| 제품 진입 | Cloudflare Tunnel → cloudflared → Istio Gateway | Route53 Alias → Internet-facing ALB(ACM HTTPS 443 종료) → Istio Ingress Gateway. WAF는 AWS2 Count baseline 이후 단계적 적용 |
| 운영자 접근 | Tailscale Gateway/Operator 후속 적용 검토 | AWS 관리 경로 + Tailscale Operator 후속 검토 |
| PostgreSQL | PostgreSQL 16 전용 VM | Amazon RDS for PostgreSQL |
| Metrics | Prometheus 계열 + Grafana | Prometheus 계열 + Grafana |
| Logs | Alloy → Loki → Grafana | Alloy → Loki → S3 → Grafana |
| Traces | OpenTelemetry → Alloy → Tempo → Grafana | OpenTelemetry → Alloy → Tempo → S3 → Grafana |
| Pod Autoscaling | HPA/KEDA 동작과 scaling signal 검증 | HPA/KEDA 적용 범위 검증 후 확정 |
| Node Autoscaling | VMware 고정 VM이므로 Karpenter 검증 대상 아님 | Karpenter NodePool·scale-out/in 검증 |
| Secret | Kubernetes Secret의 read-only file 주입 초안 | Secrets Manager + Pod Identity + CSI/ASCP |
| Persistent Storage | Local StorageClass, R2/SeaweedFS 후보 비교 | EBS gp3, Amazon S3 |

Local 환경은 AWS를 그대로 복제하는 환경이 아닙니다. 공통 Kubernetes 계약과 애플리케이션 실행 조건을 먼저 검증하고, AWS 전환 시 인프라 계층만 교체하는 것이 목적입니다.

## 확정된 기준

- 운영 목표 환경은 AWS이며 중앙 SaaS는 EKS와 RDS PostgreSQL을 사용합니다.
- 1차 사전 검증 환경은 VMware Workstation 기반 Local Multi-VM입니다.
- 제품 공개 진입은 HTTPS/WSS 443을 기준으로 합니다.
- AWS1/Seoul Public Entry 실행안은 **Route53 Alias → Internet-facing ALB(AWS Load Balancer Controller, IP target) → Istio Ingress Gateway**입니다. TLS는 ALB의 ACM HTTPS 443 Listener에서 종료하고, G1의 ALB→Gateway 구간은 HTTP로 유지합니다. WAF 전체 tuning·blocking을 G1/G2 완료조건으로 두지 않습니다. 결정 원본은 [D-16](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6914050)입니다.
- Connector는 고객 환경에서 중앙 SaaS로 outbound persistent WSS를 연결합니다.
- Istio는 중앙 SaaS의 내부 서비스 구간에 적용하며, 고객 OpenStack과 Connector 외부 연결은 Mesh 범위에서 제외합니다.
- API/Control, 장시간 Operation, Terminal·Live, Preview는 lifecycle과 종료 특성이 다른 논리 역할로 구분합니다.
- Terminal·Live 본문과 고객 OpenStack Credential은 중앙 로그·DB·Object Storage에 저장하거나 반출하지 않습니다.
- 실제 설치 성공과 장애·확장·복구 검증 완료를 구분해 기록합니다.

## 아직 확정하지 않은 항목

다음 항목은 Confluence의 구현 초안 또는 검토 후보이며, Git에 값을 넣기 전에 팀 결정이 필요합니다.

- Control Plane 최초 `kubeadm init`·Cilium 재설치·전체 클러스터 복구 자동화 범위
- Worker 재프로비저닝·재가입·라벨 자동 복구의 실제 장애 검증
- Frontend hosting: EKS Web Pod 또는 Object Storage + CDN
- AWS2에서 WAF Count baseline을 확인한 뒤 필요한 Managed Rule을 Block으로 전환할지와 운영 tuning 범위. AWS1/Seoul Public Entry 실행안은 위에서 확정했으며 NLB·ALB→Gateway 이중 TLS·Mesh 전면 mTLS는 G1 기본안에서 제외
- Application workload의 Deployment·Pod·Replica 경계
- Istio 적용 Namespace와 Ambient/Sidecar 등 세부 방식
- KEDA 도입 대상과 Relay/Worker의 실제 scaling signal
- Local Loki·Tempo Object Storage: Cloudflare R2 또는 SeaweedFS
- AWS DR의 Pilot Light/Warm Standby, RPO/RTO와 자동화 범위

1차 Local 환경은 실제 Multi-AZ, EKS 관리형 제어면, RDS Multi-AZ, ALB/WAF, Karpenter, Cross-Region DR을 입증하지 않습니다. 이러한 항목은 AWS 단계에서 별도 검증합니다.

## 인프라 레포지토리 디렉터리 구조

아래 구조는 HashiCorp의 'Standard Module Structure' 및 장애 반경(Blast Radius) 격리 원칙에 따라 구성되었습니다.

```text
labbit-infra/
├─ local/                            # 로컬 개발환경(VMware) 구축 스크립트
│  ├─ vm-base/                       # Ubuntu 24.04 기본 이미지 및 패키지 셋업
│  ├─ tailscale-gateway/             # Subnet Router 라우팅 설정
│  ├─ kubernetes/                 
│  │  └─ kubeadm/                    # kubeadm 1.36 Node 준비·Worker Join·라벨 재현
│  └─ postgres/                      # 독립된 로컬 PostgreSQL 세팅
│
├─ aws/terraform/                    # AWS 클라우드 프로비저닝 (IaC)
│  ├─ modules/                       # HashiCorp Standard Module Structure 기반 자체 모듈
│  │  ├─ vpc/ | eks/ | rds/ | s3/ | iam/ | alb/
│  │
│  └─ environments/                  # 리전 및 상태(State) 물리적 격리 폴더
│     ├─ seoul/                      # Primary 리전 (운영 환경)
│     │  ├─ 01-network/              # [사용 모듈: vpc] 가장 먼저 생성되며 변경이 없는 뼈대
│     │  ├─ 02-cluster/              # [사용 모듈: eks] K8s 클러스터·노드, ALB Controller IAM·ACM
│     │  └─ 03-data/                 # [사용 모듈: rds, s3] 장애 시 데이터 유실과 직결되는 민감한 계층
│     │
│     └─ osaka/                      # DR(재난 복구) 리전 (추후 확장 시)
│        ├─ 01-network/ | 02-cluster/ | 03-data/
│
├─ runbooks/
└─ README.md
```

## 구현 순서

1. Local VM/Network/Bootstrap 값을 팀에서 확정합니다.
2. 반복 가능한 VM 및 Kubernetes bootstrap을 구현합니다.
3. CNI, DNS, Service, NetworkPolicy, Istio와 HTTPS/WSS 경로를 검증합니다.
4. PostgreSQL, Storage, Secret 주입과 백업·복원 절차를 검증합니다.
5. Metrics·Logs·Traces 수집과 민감정보 비수집을 검증합니다.
6. Probe, graceful shutdown, WebSocket draining과 rollout을 검증합니다.
7. 같은 계약을 유지하면서 AWS Terraform으로 VPC/EKS/RDS 기반을 구축합니다.
8. AWS에서 ALB/WAF, VPC CNI, EBS/S3, Pod Identity, Karpenter와 DR을 별도 검증합니다.

Seoul `02-cluster`는 현재 `modules/alb`를 호출하지 않습니다. `modules/alb`의 Istio NodePort target group은 사용 중인 배포 선언이 아닙니다. G1/G2 GitOps Ingress는 ALB에서 Backend/Web으로 직접 연결하도록 작성됐으며, D-16의 ALB → Istio Ingress Gateway 목표로 전환하는 실제 경로는 LBT-51에서 확정·검증해야 합니다. 다음 새 EKS 클러스터의 1.36/VPC CNI NetworkPolicy 설정은 [사전 확인 절차](runbooks/security/aws-seoul-networkpolicy-preflight.md)를 따릅니다.

## 검증 기록 원칙

각 구현은 다음 정보를 함께 남깁니다.

- 사전 조건과 대상 환경
- 실행 명령과 사용한 Git revision
- 기대 결과와 실제 결과
- 실패 확인 위치
- 롤백·복구·자원 정리 절차
- 비용이 발생하거나 남아 있는 자원
- 검증하지 못한 범위

설치되었다는 사실만으로 HA·확장·복구가 검증됐다고 표시하지 않습니다.

## 보안 및 협업 규칙

Git/PR 협업 규칙은 [CONTRIBUTING.md](CONTRIBUTING.md)를 기준으로 합니다.

- Jira Task가 있는 작업은 branch와 PR 제목에 `LBT-*`를 남깁니다.
- Commit에는 Jira key를 강제하지 않습니다.
- `main` 반영은 Squash Merge를 사용하고 merge 후 작업 브랜치는 삭제합니다.
- Terraform state, 실제 `*.tfvars`, Credential, kubeconfig, 실제 `.env`, 평문 Secret은 Git에 추가하지 않습니다.

## Confluence 기준 문서

- [플랫폼 설계 — 인프라·배포·관측·복구](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6520866)
- [D-16 · SaaS 배포환경·플랫폼 구성](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6914050/D-16+SaaS)
- [결정 목록](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6619182)
- [Local 실행환경 설계 — AWS 이식성 기준](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/14385279/Local+AWS)
- [Kubernetes Node Labeling & Scheduling 규칙 — Local/EKS](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/18317414/Kubernetes+Node+Labeling+Scheduling+Local+EKS)
- [Repository 구조 예시 — 참고용 초안](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/16810012/2026-09-22+Repository)
- [인프라(Terraform) 레포지토리 구조 및 State 격리 전략](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/16744501/2026-09-22+Terraform+State)

설계 기준이 바뀌면 Confluence 결정 페이지를 먼저 갱신하고, 실제 구현과 검증 결과는 이 저장소에서 함께 변경합니다.
