# LBT-57 Osaka Infra G5 전 준비

2026-10-29 기준 비배포 준비안. 기준 소스는 labbit-infra main `2b494893bb13fe75f10442868e039739e15648bb`이다. Warm Standby는 D-24 v13으로 확정됐다. Infra/Data는 aws/terraform/environments/osaka/warm-standby, ALB/Argo/Istio/Secrets Store CSI bootstrap은 별도 aws/terraform/environments/osaka/bootstrap에 구현했다. 로컬 검증·Mock plan·Helm 렌더 및 AWS metadata/Pricing 읽기 전용 조회를 수행했으며 실제 AWS/Kubernetes plan/apply/install은 미수행이다.

## 선행과 결정

- [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57)의 직접 Blocks 선행은 완료된 LBT-49이다. LBT-152/153 Done은 현재 직접 선행 링크가 아니며, 설계 입력을 상호 검토하면서 준비할 수 있다.
- [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749)는 Primary Multi-AZ, Cross-Region Replica/PITR, 운영자 판단 및 Reconciliation 전 Mutation 재실행 금지를 확정한다. Warm Standby는 확정됐고 평시 Compute/LB/NAT/Node 규격은 별도 입력으로 정한다.
- [LBT-56 #10824](https://samsunglions.atlassian.net/browse/LBT-56?focusedCommentId=10824)는 Warm Standby, Web 1/Backend 1(api,realtime)/Worker Off와 동일 FQDN·Route53/ALB 방향의 설계 입력이다. Jira는 설계 완료이며 Warm Standby 전략은 공식 D-24 v13에도 반영됐다.
- [LBT-152/153 인계](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435)는 Review Draft이며 환경 분리·복구 순서·Stop Gate·Capacity 입력을 제공한다. 개인 증거 도구와 GitOps PR #89 정적 CI는 실환경 DR 증거가 아니다.
- [10/29 G5 사전점검 v2](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/49020930)는 당시 공식 전략·G4 제품 검증·Osaka Infra/Cost 부족으로 HOLD를 제안했다. 이후 D-24 v13으로 전략은 확정됐다. 나머지 운영 승인과 구분한다.

## 서울 코드에서 전환할 경계

| 원본 | 재사용 범위 | Osaka 구현 전 결정과 검증 |
| --- | --- | --- |
| environments/seoul/01-network 및 modules/vpc | subnet/output 구조 | 독립 state key, Osaka provider/AZ, 비중첩 CIDR 승인. NAT 상시 생성 기본값을 복사하지 않고 평시 비용·AZ 장애 영향을 결정 |
| environments/seoul/02-cluster 및 modules/eks | EKS·addon 구조 | cluster/name/tag, KMS admin, API 접근, node group/Pod 슬롯·surge·CSI·Argo 소유권 결정. Seoul node 기본값과 Argo 설치를 복제하지 않음 |
| environments/seoul/03-data/main.tf 및 modules/rds | SG·Secret·Pod Identity 패턴 | 현 모듈은 새 Primary 생성용. Cross-Region Replica와 PITR 경로를 분리 설계. Source DB ARN, backup retention, region별 KMS/권한, subnet, encryption, engine 호환성, snapshot 보존 결정 |
| 각 backend.tf 및 terraform_remote_state | 계층별 state 분리 패턴 | Osaka 고유 key와 source/destination 참조를 명시. state 저장 리전과 resource 리전을 혼동하지 않음. 서울 state 덮어쓰기 금지 |
| 02-cluster/secrets.tf, 03-data Pod Identity | CSI·SA 연결 방식 | backend SA는 GitOps가 생성하고 Infra는 같은 namespace/name의 Pod Identity 연결·SPC·Namespace를 관리. 실제 namespace/role/SPC/Secret 참조는 output과 대조. 서울 cluster/Secret ARN·Pod Identity 연결 참조를 Osaka에 잘못 재사용하지 않는다. SA 이름 backend는 양 리전에서 같을 수 있다. |
| scripts/deploy-seoul.ps1, destroy-seoul.ps1, bind-dns.ps1 | 단계 구분 참고 | 서울 전용·자동 apply/삭제/DNS 명령을 Osaka에 사용하지 않음. DB Promote·DNS Cutover는 별도 승인 절차 |

## LBT-59와 LBT-60에 전달할 입력표

아래는 제안 인수 항목이며 Terraform output 키나 공식 API schema가 아니다. 실제 조회한 값과 미승인 입력은 [사용자 결정 목록](aws-osaka-user-decisions.md)에 구분했다. Infra/Data는 서빈, Delivery/Drill은 희철과 합의한다.

| 항목 | 제공 근거와 수용 검사 |
| --- | --- |
| EKS 대상 | region, cluster 식별자, namespace, 접근 역할 참조. 올바른 계정/리전/클러스터 확인 |
| Network/Capacity | VPC/subnet/AZ 참조, node·Pod 슬롯, requests/limits/surge, image/CSI/ALB 기동시간. 평시와 복구 시 용량·비용 별도 |
| Data recovery | source/replica 또는 PITR 참조, lineage, read-only/writer 상태, endpoint, engine/schema, backup retention, lag와 WAL/ledger 증거. endpoint 변경을 가정하지 않음 |
| Identity/Secret | region별 KMS 및 role/SA/SPC/Secret 이름 참조만 전달. DSN/password/token/state/plan 원문 공유 금지 |
| Traffic | ALB/ACM 참조와 생성 주체, 동일 FQDN/TLS/Origin/Gateway/Service 매핑. 제한된 Control 연결과 사용자 업무 개방을 구분 |
| Evidence/Cost | tested commit·승인 ID·시험창·예상 자원시간/비용 상한·중단권자·cleanup 책임자·유지 대상. 모두 실제 결정 필요 |

## 생성과 검증 순서

1. 확정된 Warm Standby 기준으로 평시 자원·비용·시험창/승인자를 정하고 G4 기준선과 source revision을 고정한다. 결정 전 실행용 root module의 자원 수를 추정하지 않는다.
2. 독립 Osaka root/state와 provider를 구현한다. network를 먼저 준비하고, cluster와 data의 의존 그래프를 분리한다. DB 복구는 network/KMS에, Pod Identity는 cluster와 Secret에 의존한다. 서울의 단순 01→02→03 순서를 무조건 강제하지 않는다.
3. 복사본 또는 격리된 작업 경로에서 fmt, init -backend=false, validate를 수행한다. init은 외부 provider/module 다운로드가 필요하다. 이 결과는 AWS 유효성이나 plan을 대신하지 않는다.
4. 승인된 읽기 전용 자격·분리 backend로 각 계층 plan을 검토한다. network 출력이 없으면 cluster/data plan 제약을 기록하고 fake 값을 실제 plan 증거로 표시하지 않는다. 예상 add/change/destroy, 계정/region/state, 독립 Primary 오생성, 서울 변경, 공개 DB/과대 권한, 삭제·snapshot 정책을 확인한다. raw plan/state는 비밀값 포함 가능하므로 커밋하지 않는다.
5. G5 및 별도 실행 승인 후 network/KMS → 승인된 DB 복제·복원과 cluster → Identity/CSI/Secret → 비활성 Delivery 순으로 의존성에 맞게 적용한다. 부분 실패 시 실제 생성 자원/state를 조회하고 blind apply나 import를 반복하지 않는다.
6. Fencing 증거 없이 DB Promote하지 않는다. 이전 DB Writer, API/Worker Dispatch 및 Connector 기수락·실행·UNKNOWN 작업을 각각 확인한다. Worker Off/Pod 중지/DNS 변경만으로 PASS 불가.
7. 단일 Writer·DB RW/schema 확인 → 앱 제한 Health → 승인된 제한 트래픽/Connector Control → 쓰기 가능한 DB에서 Reconciliation-only 및 UUID/generation 대조 → 별도 운영 승인 후 사용자 업무·Mutation 개방. 관련 Backend 기능은 미구현 입력으로 HOLD한다.

## Failback과 정리

Osaka Primary 유지 → 새 Seoul Replica 역복제 → Osaka Write/Worker/Provider Freeze와 기수락 작업 확인 → 동일 lineage의 최종 WAL replay·ledger/schema 대조 → Seoul Promote → 제한된 연결 → Reconciliation → 승인 후 업무 → 새 Osaka Replica로 재보호한다. ReplicaLag 0만으로 정합성 PASS 불가. Promote 후 DNS만 되돌리는 자동 rollback은 금지한다.

정리 전 현재 Writer와 보존할 DB/snapshot/KMS/Secret/state의 소유권을 확정한다. 앱 유입·작업을 차단하고 Ingress/ALB·연결 종료를 실제 확인한 뒤 Identity/cluster/network 의존성을 역순 정리한다. 활성 Primary·재보호 Replica·공유 DNS/state/KMS를 일괄 destroy하지 않는다. DB 최종 snapshot/복구 가능성과 키 보존을 확인하고 별도 삭제 승인을 따른다. timeout/응답 유실은 삭제 성공이 아니라 결과 불명으로 조회한다. 잔존 NAT/EIP/ALB/ENI/EBS/snapshot/backup/로그와 과금 종료·평시 유지 대상을 기록한다.

## 현재 판정

Warm Standby Infra/Data 및 ALB/Argo/Istio/CSI bootstrap IaC를 준비했다. 범위·필수 입력·실행 방법은 [foundation README](../../aws/terraform/environments/osaka/warm-standby/README.md)와 [bootstrap 운영 입력표](../../aws/terraform/environments/osaka/bootstrap/README.md#필요한-운영-입력)를 따른다. 실제 AWS plan/apply와 Fencing/DR/Capacity/비용 증거는 없으며 운영 실값·credential 주입·Delivery 앱 연결·실환경 검증이 남아 있다. LBT-57 전체 완료 및 G5 진입 가능 판정은 보류한다.

## 추가 사전 준비 (2026-10-29)

[선행 자원 root](../../aws/terraform/environments/osaka/prerequisites/README.md), [조회/입력 조립 도구](../../aws/terraform/environments/osaka/preflight/README.md), [사용자 결정 목록](aws-osaka-user-decisions.md)을 추가했다. 서울 source 자동 백업이 실제 0일이므로 현재 복제본 생성은 차단된다. 서울 7일 backup 변경 opt-in은 별도 승인 후 사용하는 코드이며 기본 0일을 유지한다. 최신 전체 검토는 [prelaunch audit](../evidence/2026-10-29-LBT-57-prelaunch-audit.md)와 source manifest를 기준으로 한다. 기존 두 audit는 앞 단계 검증의 역사 기록이며 현재 코드/보안 버전 전체를 증명하지 않는다.

최신 사용자 선택은 [Spot 구성·비용](aws-osaka-spot-capacity.md) 기준: platform1 medium OD/gitops1 medium OD/service1 medium Spot/전용관측0. 이전 노드 사양·가격 후보를 대체한다. 최신 검증은 [3대 audit](../evidence/2026-10-29-LBT-57-three-node-audit.md)를 따른다.
