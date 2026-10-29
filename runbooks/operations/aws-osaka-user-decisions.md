# LBT-57 — 사용자가 결정하거나 제공할 것

2026-10-29. **Warm Standby 확정**을 전제로 준비했다. AWS 변경·배포는 하지 않았다. 아래 제안은 승인 전이며, 승인 flag나 로컬 파일 생성이 G5/배포 승인이 되지 않는다.

| 결정/제공 | 준비한 제안과 필요한 답 |
| --- | --- |
| 서울 DB 백업 활성화와 변경 가능 시간 | 실제 `labbit-seoul-rds` 자동 백업 **0일**로 현재 cross-region replica 생성 불가. **7일 보존**으로 바꾸는 코드 준비. 오늘 환경 철거 후 다음 서울 재생성 때 코드 입력 7일로 생성·확인하는 방향을 사용자가 선택했다. RDS를 남기는 경우에는 별도 변경 시간 협의가 필요하다. 소스 DB를 임의 변경하지 않았다. |
| 평시 용량·예산·유지 기간 | **platform t3.medium ON_DEMAND 1대 + gitops t3.medium ON_DEMAND 1대 + service t3.medium SPOT 1대 / observability 0대**는 사용자 선택 완료. Argo gitops 분리, 관측 스택 제외. NAT 1개 / db.t3.micro Single-AZ replica 제안 유지. 유료 검증 시간·금액 상한, 검증 후 유지/정리, 담당자 결정. 실제 Pod 수용량은 생성 후 측정. |
| 접근 IP와 외부 네트워크 | EKS 관리자 접속 **공인 IPv4 CIDR**, 고객 OpenStack/VPN/사내망 CIDR 제공. Osaka **10.20.0.0/16, 3a·3c** 제안은 조회한 AWS VPC와 비중첩이나 외부망은 미확인. `0.0.0.0/0` 허용 안 함. |
| 관리 역할·DNS·보안 운영 | 전용 `labbit-osaka-bootstrap-admin` 역할을 기존 `admin3`가 assume하는 안, 동일 FQDN **labbit.jinnythecloud.cloud** 인증서 DNS 검증 담당/변경 권한, WAF 초기 **Count** 모드 제안 확인. Count는 공격 차단이나 Standby 업무 차단을 제공하지 않음. |
| 운영 credential 전달 담당/경로 | DB DSN 값·Argo repo deploy key·GHCR pull credential의 기존 보관/주입 담당과 승인 경로 확인. **값은 채팅·Git·tfvars에 전달하지 않는다.** 기존 경로를 재사용할 수 있으면 새로 발급할 필요 없음. 실제 replica endpoint와 credential 주입은 생성 후 확인. |

현재 선택 항목 소계는 **$0.3456/시간**, 24시간 **$8.2944**, 730시간 **$252.288** (AZ-a 관측단가)이다. 선택 AZ의 관측 Spot 단가를 그대로 연장한 계산이며 미래 요금 예측·전체 견적·예산 상한이 아니다. [상세 구성·비용 및 제외 항목](aws-osaka-spot-capacity.md), [원본 단가 조회](../evidence/2026-10-29-LBT-57-three-node-cost.json). 이전 On-Demand 소계는 역사 기록이다. 구성 선택은 완료했지만 예산·유지 기간과 실제 배포 승인은 미정이다.

계정 `299311846289`, 프로필 `labbit-admin3`, source DB/암호화·버전, Osaka EKS 1.36 지원·AZ·인스턴스 제공 목록, 팀 state bucket 암호화·버저닝은 읽기 전용 조회로 확인했다. 사용자가 이 값을 다시 찾아 제공할 필요 없다. 신규 Osaka 역할/KMS/Secret metadata/ACM/WAF의 ARN도 생성 후 output으로 연결하게 준비했으므로 지금 제공할 필요 없다. 이 조회는 quota·실제 launch capacity·KMS grant/IAM 허용·state lock 쓰기 검증이 아니다.

결정 이후에도 G4/G5 및 **별도의 실제 적용 승인**, 실제 plan 검토, AWS 생성·CSI/앱 연결·복제/장애 복구 검증이 남는다. 이 문서는 LBT-57 전체 완료 판정이 아니다.

## Draft PR 인수 경계 / 최신 사용자 설명

현재 RDS 데이터 보존은 일률적인 필수가 아니다. 진희/Backend Owner와 다음 시험에 필요한 데이터인지 확인하고, 초기화 가능하면 재생성, 필요하면 삭제 전 snapshot·KMS/복원 가능성을 확인한다. 차기 생성 backup7일 설정은 기존 데이터 삭제 시 보존을 보장하지 않는다. 이번 PR의 서울 backup 기본값0은 유지되므로 다음 생성 때 입력7일을 명시해야 한다. AWS 삭제·백업 변경은 수행하지 않았다.

Service Spot 5분 원인확인/10분 미복구 수동판단, Active에서 임시 On-Demand 대체 및 AZ장애 시 다른AZ복구는 **검토 중인 운영 초안**이다. 구현·승인·RTO보장이 아니며 첫 Drill 실측 후 조정한다. 자동 On-Demand fallback·다른AZ failover는 이 코드에 없다.

이번 Infra Draft에는 실제 GitOps common-app 수정/오사카 overlay를 push하지 않는다. 용량 fixture와 handoff 계약만 포함하며, 진욱 공통 Chart/서울 회귀 및 희철 Delivery Activation 변경의 리뷰·인수를 기다린다. Backend 광근 업무 접근/Claim·Dispatch 차단/Reconciliation-only, Infra 이전 Writer 격리·Single Writer와 기수락 Connector 상태 검증도 후속이다.
