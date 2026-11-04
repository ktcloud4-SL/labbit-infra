# Osaka Infra 보안 준비·인수 계약

2026-11-03 SA 소유권 갱신. Warm Standby / medium 3대 유지. 코드·오프라인 검증 범위이며 AWS 적용 승인이나 G5 통과가 아니다.

| 영역 | 현재 Infra 구현 | 실제 적용 전 확인·담당 |
|---|---|---|
| Backend Secret | 정확한 Osaka Secret ARN의 GetSecretValue/DescribeSecret, 별도 Secret CMK의 Decrypt만 허용. ViaService=Secrets Manager + 해당 SecretARN encryption context. Pod Identity trust/association은 cluster·namespace·SA 일치 | 서빈: 승인된 비밀 주입 경로, 실제 Secret version·CSI 파일 읽기·권한 거절 시험. 값은 Git/채팅/tfvars에 넣지 않음 |
| RDS 복제/승격 | Replica CMK를 Secret CMK와 분리. Backend에 RDS API/CreateGrant 권한 없음. private encrypted Replica 및 보호 설정 유지 | 서빈·진희: 실행 주체의 RDS 권한, 양 리전 키 정책/DescribeKey/CreateGrant 및 source backup7 입력 확인. 실제 생성/복제/승격은 승인 후 |
| CSI | Secrets Store CSI/ASCP 유지, 파일 마운트 사용. syncSecret=false로 Kubernetes Secret 복사와 그 쓰기 RBAC 제거. 파일 rotation 유지 | 진욱·희철: GitOps에서 SA create:true로 생성, Infra Pod Identity와 같은 namespace/name 사용. Namespace·SecretProviderClass는 Infra 소유로 유지하고 DSN file을 참조. 런타임 마운트/회전은 미검증 |
| 관리자 접근 | EKS private endpoint 활성 + public endpoint 승인 IPv4 allowlist. /0 및 /1 조합 등 Internet 규모의 주소 합계 거절. Argo ClusterIP/외부 ingress 없음 | 사용자: 승인 관리자 공인 CIDR, 외부망 CIDR 제공. 서빈: 실제 endpoint/접속 시험. Tailscale을 신규 설치한 것은 아님 |
| WAF | 초기 Count 기본. Block은 별도 승인 참조 입력 필요. approval 문자열 자체는 승인 검증기가 아님 | 보안·서빈: 승인된 실제 ALB 연결/Count 동작/업무 정상 통과 확인. Count는 공격/Standby 접근 차단 수단 아님 |
| PSA/VAP | Infra의 별도 Namespace release가 Restricted v1.36 라벨을 먼저 생성하고 SPC가 뒤따름. Backend SA는 별도 GitOps chart가 생성. VAP 신규 정책은 생성하지 않음 | 희철: Namespace 중복 적용/prune 금지. 주희(Security): PSA/Istio 주입 실제 admission 검증, VAP 구체 Policy/Binding·negative test 인수(현재 미확인) |
| NetworkPolicy | 앱 GitOps 소유, 이 Infra PR에서 구현했다고 표시하지 않음 | 희철: Osaka 전용 정책에서 Alloy4318/Prom9090 의존 제거, Web→Backend 직접 접근 거부·Gateway 최소 인그레스. DNS/DB/CSI 및 필요한 provider 경로를 포함해 실제 enforcement 시험 |
| 전환 안전성 | 이전 Writer 격리 런북·opt-in DB SG 코드·SELECT 점검 SQL은 별도 운영 문서에 준비 | 서빈·광근·희철: Seoul Worker/Provider/Writer fencing, 기수락/UNKNOWN reconciliation, Osaka Single Writer 입증 후 별도 Worker 승인. Worker OFF/Count/503만으로 안전 판정 금지 |

CIDR 검사는 주소 수 합계를 상한으로 사용하므로 중복·중첩이 큰 목록도 보수적으로 거절한다. 작은 범위라는 이유만으로 승인된 관리자 망이라고 판정하지 않으며 실제 CIDR 소유·접속 경로 확인은 필수다.

RDS 암호화와 Secrets Manager 복호화는 다른 서비스 권한이다. 기존 Backend 정책도 ViaService/context로 제한되어 있었으므로 별도 키 입력 강제는 기존 임의 RDS 복호화 결함의 수정이 아니라 용도 분리 방어 강화다. Secrets Manager의 리전 간 Secret 복제, DSN 값 복사 또는 KMS Multi-Region Key 복제를 이 변경이 생성하지 않는다.

현재 대기: 진욱 공통 Chart Recreate·Web 포트/서울 회귀 결과, 희철 Osaka NetworkPolicy/Delivery 검증, 광근 업무 쓰기 차단·Worker/Reconciliation 조건, 주희(Security) PSA/VAP 기준·실집행 및 상세 PR 검토. [추가 4개 Infra 인수 계약](../operations/aws-osaka-delivery-infra-readiness.md)에 standard CNI 초기 허용·미허용 RDS egress·Secret version·Namespace 수명주기를 구분했다. 실제 Output·정식 plan·IAM/KMS grant·ALB/TLS/Origin 및 Linux 스케줄링은 승인 후 확인한다. 삭제/키 폐기는 기존 보호·recovery window를 유지하고 별도 승인·복구 가능성 확인 후 수행한다.
