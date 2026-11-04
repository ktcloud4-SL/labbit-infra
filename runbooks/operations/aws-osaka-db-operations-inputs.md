# LBT-57 DB 격리 구현·운영 입력 (AWS 미적용)

2026-10-30. Warm Standby/medium3대 구성 유지. [전환 런북](aws-osaka-db-transition.md)의 G0~7을 대체하지 않는다.

## 구현된 준비 범위

Seoul `03-data`의 `db_quarantine=null` 기본값은 기존 normal SG를 유지한다. 명시적 non-null 입력이면 `modules/db-network-fence`가 PostgreSQL5432를 전용 admin SG에서만 허용하는 quarantine SG를 만들고 **RDS 연결 목록 전체를 그 SG 하나로 교체**한다. 기존 normal SG는 별도 유지되지만 RDS에서는 분리한다. 이 root 밖에서 추가된 SG/drift도 실제 plan/실물에서 확인해야 한다.

admin/workload SG 중복·normal SG 재사용·빈 목록·잘못된 ID·다른 VPC의 admin SG·빈 승인 참조를 거부한다. 이는 **입력 구조 검사**이며 실제 승인/ENI 부착/모든 경유 경로의 독립성을 입증하지 않는다. 실제 EKS 노드/Pod/Proxy/배치에 admin SG가 붙어 있다면 격리 실패이므로 HOLD. admin SG에는 필요 전용 관리 실행 위치만 소속돼야 한다. 관리 host/Bastion/VPN/SSM 경로는 자동 생성하지 않으며 기존 승인 경로를 확인한 뒤 사용한다. 관리 경로를 확보하지 못하면 격리를 실행하지 않는다.

Outbound는 기존 IPv4 전체 허용 동작을 유지하며, 이것이 복제를 보장하지는 않는다. 앱 신규 접근 제거·기존 연결 종료·Provider fencing·WAL/marker·Single Writer는 독립 조건이다. `quarantined` output은 선언된 네트워크 모드일 뿐 PASS가 아니다.

## 로컬 입력 예시 (합성 값, 실행 금지)

다음은 입력 형태 설명이다. 실제 tfvars는 ignored `.local`에 작성하고 Secret/DSN/password를 넣지 않는다. 이 예시는 운영 SG를 지정하지 않으며 승인되지 않았다.

```hcl
source_backup_retention_days = 7
db_quarantine = {
  run_id                      = "dr-fixture-001"
  approval_reference          = "REPLACE-WITH-ACTUAL-APPROVAL-REFERENCE"
  admin_security_group_ids    = ["sg-22222222"]
  workload_security_group_ids = ["sg-44444444"]
}
```

backup7은 차기 생성/승인 윈도우 입력 예시이며 기존 DB 격리 때 무심코 함께 변경하지 않는다. 현재 source 백업값·다른 root 입력을 정확히 보존하고 전체 plan을 검토한다. `03-data`에는 DB 외 Secret/IAM/ECR/S3도 있어 실행 시 격리 외 변경이 섞이면 HOLD. `-target`으로 검토를 대체하지 않는다. baseline default/null로 재apply하면 normal 접근이 다시 열릴 수 있다. **활성 격리 입력은 다음 실행에도 계속 공급**하고 CD/자동apply를 동결한다. promotion 후 격리를 해제하거나 이 root를 그대로 재apply하지 않는다. source/replica 역할과 drift를 먼저 재검토한다.

## 채울 운영 입력·Evidence 참조

비밀값 대신 승인된 저장소의 참조 ID를 기록한다. 실제 값은 전부 미확인 상태로 시작한다.

| 입력 | 준비·확인 주체 | 필요한 증거/현재 상태 |
|---|---|---|
| RunID·계정·Seoul/Osaka DB ARN/리소스ID·현재 endpoint·재생성 여부 | 서빈, 진희 확인 | 정확한 대상/리전/복제 source, NOT VERIFIED |
| 현재 attached SG 전체·normal 복원 목록·DB VPC | 서빈, 진희 확인 | Proxy/pooler/직접/배치 포함 전체 허용경로, NOT VERIFIED |
| 전용 admin 실행 위치·source SG·라우팅·credential 참조·종료 권한 | 서빈, 진희/보안 확인 | adminSG가 workload ENI에 없고 실제 관리 연결 가능한 증거, NOT VERIFIED |
| workload node/Pod/Proxy/Job SG 전체·소유자·정지/재기동 차단 | 서빈+광근+Delivery | 모든 source 경로 매핑, NOT VERIFIED |
| 기존 연결 probe·새 연결 probe 위치/대상/권한 | 서빈+광근 | 변경 전 성공 대조→변경 후 기존 쓰기 실패/새연결 거절; 승인 fixture, NOT VERIFIED |
| 앱 세션 PID/backend_start·client source 매핑 | 서빈+광근 | 아래 SELECT inventory→대상 검토→종료 직전 재조회, NOT VERIFIED |
| Freeze 방법·final commit marker·schema/업무 비교·canary/정리 | 광근 확인 대기 | accepted/UNKNOWN·Reconciliation-only 포함, 미확정 |
| replica replay/finalLSN lineage·승격 후 실제 writer 확인 | 서빈+광근 | 관리자 쓰기/준비tx 미해결시 HOLD, NOT VERIFIED |
| source backup 실제값·snapshot ARN/available·KMS/복원 입력 | 서빈, 진희 검토 수신 | backup7 차기 입력, 수동 snapshot 권고; 실제 생성/복원 없음 |
| run 실행/독립검증/승인자·시간창·예산·관측창·허용 손실 | 사용자/운영 협의 | 후보 RPO/RTO를 보장값으로 쓰지 않음, 미확정 |
| 지속 격리 입력 보관·CD동결/원복·승격 후 재보호 책임 | 서빈+Delivery/운영 | old/new 이중 writer 방지·무심코 normal 재개 금지, 미확정 |

사용자가 결정할 핵심은 **실행 시점/승인자·예산/유지 기간·손실 허용 기준**이다. SG ID·DB ID·Pod/세션 정보는 담당자가 실제 환경을 확인해 채우는 기술 입력이며 사용자에게 추측해 달라고 요청하지 않는다. 팀 회신이 필요한 값은 빈칸 그대로 HOLD한다.

## 세션 점검과 후속 실행 경계

[집계 SQL](aws-osaka-db-checks.sql)과 [상세 SELECT inventory](aws-osaka-db-sessions.sql)를 전용 관측 경로에서 승인 후 사용한다. 상세 SQL은 모든 DB의 client 세션 PID/backend_start/client source를 조회하고 query text·application_name·비밀값을 출력하지 않는다. client 주소도 운영 정보이므로 보관·공유 범위를 제한한다. 소유자/PID만으로 blind kill하지 말고 실제 app/admin 매핑·PID 재사용을 검토한다. 별도 종료 SQL/승격 자동화는 추가하지 않는다. prepared transaction은 기존 집계 SQL로 별도 확인한다.

지금은 source 식별·probe의 실제 credential·endpoint가 없으므로 네트워크 probe/세션 종료/승격을 실행하지 않는다. dry-run 문서와 SG 선언이 실제 차단 효과를 입증하지 않는다.

## AWS 없는 검증 재현

Terraform1.15.8, provider AWS5.100.0, Python3 기준. `init -backend=false`는 로컬 module/provider 준비이며 AWS state에 접속하지 않는다. 테스트는 전부 provider Mock·command=plan이다.

```powershell
terraform -chdir=aws/terraform/modules/db-network-fence init -backend=false -input=false
terraform -chdir=aws/terraform/modules/db-network-fence validate
terraform -chdir=aws/terraform/modules/db-network-fence test
terraform -chdir=aws/terraform/environments/seoul/03-data init -backend=false -input=false
terraform -chdir=aws/terraform/environments/seoul/03-data validate
terraform -chdir=aws/terraform/environments/seoul/03-data test -json -verbose > .local/osaka/db-fence-root-tests.jsonl
python scripts/check_db_fence_plan.py .local/osaka/db-fence-root-tests.jsonl
```

먼저 ignored `.local/osaka`를 생성한다. Mock plan 원본 JSON에는 합성 Secret 필드도 포함될 수 있어 원본을 공개하지 않는다. 요약 checker는 실제 RDS consumer의 normal/quarantine SG 값만 출력한다. 실제 plan에도 비밀값이 포함될 수 있으므로 raw JSON을 팀 채널/PR에 올리지 않는다.
