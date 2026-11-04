# LBT-57 · Synthetic DB ACK Ledger / 복구 대조 준비

2026-11-04. **지금은 offline 준비·새 localhost PG16 시험만 수행한다. 실제 AWS/RDS 쓰기는 11/05 배포 이후**다. Source는 별도 테스트 VPC/RDS가 아니라 **기존 서울 Terraform으로 그날 새로 생성할 서울 RDS `labbit_db`**다. 삭제된 DB/원본 데이터 복구가 아니다. [정적 합성 Fixture](aws-osaka-synthetic-data.md), [DB 전환](aws-osaka-db-transition.md), [공동 패킷 §7](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/53149698)을 연결한다.

초기 Migration·정적 Fixture 입력은 [기존 EKS Job](aws-seoul-db-jobs.md)으로 분리한다. 지속 ACK collector의 원본은 계속 장애 대상 리전 밖 PC에서 수집한다. [전용 사설 관리 EC2·SSM](aws-seoul-db-management.md)으로 DB에 연결하는 경로를 준비하며, 실제 관리 ENI 소유권·TLS·Fencing 차단을 배포 후 검증한다. 정적 Job readback이나 SSM 연결 성공은 지속 쓰기 ACK/RPO 증거가 아니다.

## 담당·측정 범위

- 서빈: DB 쓰기·COMMIT 응답 수집·복구 후 대조 원본과 **수집·보관 경로 선정/준비·공유**. 희철: 전달받은 같은 Run의 원본을 Drill Timeline·RTO/RPO 판정표에 연결. 쓰기 주기·clock 근거는 함께 맞춘다. 검토자 이름을 입력하는 것은 실제 2인 검증 완료가 아니다.
- `scripts/osaka_dr_ledger.py`는 **DB 프로토콜 COMMIT 성공 응답의 클라이언트 수신**을 기록한다. Backend HTTP/API 성공 ACK, 제품/Connector E2E, 정확한 서버 COMMIT 시각을 입증하지 않는다. `server_success_ack_at_utc=null`; `client_received_commit_ack_at_utc`는 psql의 post-COMMIT 표식을 collector가 읽은 UTC이며 프로세스 출력/스케줄 지연을 포함할 수 있다. `created_at`은 고정 합성 payload다.
- 기존 `organizations/users/classes/class_memberships` baseline을 사용하며 신규 제품 schema/table/migration은 만들지 않는다. 해당 합성 조직에 **sequence별 합성 classes 행**을 추가하는 최소 DB canary 후보다. 이름·UUID는 synthetic임을 표시하며 인증/Provider/Operation은 만들지 않는다. 제품 시험 범위/최종 Fixture 인수를 대신하지 않는다.
- baseline App revision·Migration의 정확한 version/name/checksum 집합, Run/Fixture/sequence/request ID·marker 전체 payload를 연결한다. 받은 Migration은 채택할 앱 버전에 연결한다. 새로운 Migration 산출물을 다시 요청하는 절차가 아니다. 아직 받지 않은 Backend digest만 인수하고, live writer는 digest가 null이면 시작하지 않는다. registry/실제 배포 이미지 일치 확인은 별도 인수다.

## 오늘 할 일에 포함할 자체 작업

기존 일정의 ‘희철과 보관 위치·쓰기 주기·clock 조율’과 별도로 **ACK 수집·UNKNOWN 처리·복구 DB 대조·Evidence 패키지 구현 및 로컬 검증**이 서빈의 준비 작업이다. 서울 배포 설정/정적 Fixture와 함께 변경을 정리·리뷰하고 원격 반영을 준비한다. 이 문서/코드의 로컬 작성이 원격 push·PR 반영·G5 GO·실행 완료를 뜻하지 않는다.

## 수집·보관 경로 (11/04 서빈 선정)

**로컬 원본 Root는 `C:\Users\user\Documents\Labbit-DR-Evidence\LBT-60\<RUN_ID>`**, 팀 공유·추가 보관은 **기존 비공개 `ktcloud4-SL/labbit-infra`의 `runbooks/evidence/dr/LBT-60/<RUN_ID>/`**로 정했다. 희철 계정의 repo 읽기 권한을 직접 확인했다. 새 AWS 저장소/권한을 만들지 않는다. [보관 기준·접근권한·보존/공유 절차](../evidence/dr/LBT-60/README.md)를 따른다. 원격에는 아직 실행 원본을 업로드하지 않았다.

```text
C:\Users\user\Documents\Labbit-DR-Evidence\LBT-60\<RUN_ID>\
  data/                       # --run-dir (변경 전 원본 수집 대상)
    run.json                  # synthetic baseline, candidate 주기/수량/Owner/검증자
    storage-layout.json       # 서빈의 보관 경로 선정 기록 (준비 당시 run.json은 변경하지 않음)
    write/events.jsonl        # START → INTENT → ACK/UNKNOWN/NOT_SENT → END
    write/result.json         # 완료 여부와 원본 hash; crash면 없을 수 있음
    source-snapshot.json      # 별도 새 세션 readback
    osaka-snapshot.json        # read-only 복구 대조, region/UTC/WAL/schema
    comparison.json           # 누락/중복/내용·baseline 불일치/UNKNOWN/연속 sequence
    clock/summary.json        # 비민감 clock 요약 + 원본 참조 (미수집)
    lineage/reference.json    # 마스킹 계보/실물 식별 증거 참조 (미수집)
  seal.json                   # data 전체 파일 목록·SHA256, data 밖에 둠
  restricted/                 # 내부 Endpoint/관리 clock·lineage 원문, Git 복사 금지
```

기존 `.local/`은 과거 준비/시험 staging으로 보존하고 실제 Run 원본 수집은 위 Git 밖 전용 Root를 사용한다. 로컬 ACL은 현재 사용자/SYSTEM/Administrators로 제한했다. **경로 선정·폴더 생성·repo read 권한 확인은 실제 DB 원본 수집/업로드/복사본 검증 완료와 다르다.** 서울 Pod 임시 디스크만 쓰고 장애 후 옮기는 방식은 외부 원본 영속화가 아니다. 서울 내부 Migration/정적 seed Job과 Ledger 수집 위치는 구분하고 PC Tailscale을 유일한 접속 수단으로 고정하지 않는다. 파일 fsync도 원격 업로드/실시간 이중 기록·디스크 암호화를 증명하지 않는다.

원본에는 credential·DSN·password·token·민감 Provider/Terminal payload를 넣지 않는다. 도구는 psql 임의 stdout/stderr를 저장하지 않고 synthetic 결과/상관정보만 수집하며 대상 host/user/DB는 hash로 남긴다. 내부 Endpoint·관리 clock/lineage 원문은 restricted에 별도 보존하고 data에는 비민감 원본/구분된 요약만 넣는다. data 고정→seal→전체 같은 bytes 복사 순서를 지키며 일부 제외/수정 후 같은 seal을 재사용하지 않는다. 최소 G6 인수/프로젝트 최종 발표·검토 종료까지 보존하고 자동삭제하지 않는다. repo 기존 회원권한을 사용하며 폴더별 2인 ACL로 표현하지 않는다. 실제 다운로드/hash 대조·2인 검증은 남는다.

## 지금: offline 준비

Python3.11+ 표준 라이브러리만 필요하다. Infra 루트에서 실행한다.

```powershell
python scripts/osaka_dr_ledger.py prepare --fixture-manifest '<선택한 정적 Fixture>/manifest.json' --output '.local/dr-ledger/<새 Run 폴더>' --count 10 --interval-seconds 1 --max-duration-seconds 60 --owner seobin --verifier heechul
```

**10회·1초·최대60초는 코드 동작을 확인하기 위한 후보값이며 팀 합의값이 아니다.** 실제 count/주기/전체 시간 상한은 희철과 시험창에 맞춰 고정한다. 최대 count1000·간격0.1~60초·elapsed상한3600초를 넘지 않는다. 실행 중 DB 지연도 전체 monotonic deadline에 포함한다. 입력된 주기는 ACK 후 대기 시간이며 정확한 요청 발생률을 보장하지 않는다.

prepare는 DB에 접속하지 않는다. 새 폴더만 생성하며 overwrite하지 않는다. source와 Osaka는 **같은 `run.json`/RUN_ID/Fixture ID**를 사용한다. 같은 Run을 다른 폴더로 다시 준비해 쓰더라도 DB의 기존 marker와 strict baseline/PK 검사가 차단한다.

## 배포 후: 명시적으로 실행할 순서

1. 실제 서울 RDS identity/계보·Backup/KMS·대상 계정/리전/사설 접근/TLS를 먼저 확인한다. 받은 Migration과 확정 App revision·이미지 digest를 연결하고 `labbit-migrate up` → 정적 `seed.sql` → 정적 `verify.sql`을 실행한다. 이 도구는 Migration/seed나 Infra apply를 대신 실행하지 않는다.
2. 보관 Root·실행 위치·UTC 동기화/복수 계층 offset·오차 근거·주기/시험창·Owner/2인 검증자를 고정한다. `run.json`은 실행 후 수정하지 말고 clock/계보 증거를 별도 파일로 추가한다. clock 근거 없는 숫자 RPO를 만들지 않는다.
3. Git 밖의 접근 제한 `PGSERVICEFILE`/`PGPASSFILE`, 신뢰할 RDS CA(`PGSSLROOTCERT`)를 준비한다. service에 직접 RDS host/user/DB를 설정한다. Collector는 ambient PG password/options/DSN을 무시하고 TLS `verify-full`, connect timeout5초와 SQL timeout/lock 제한을 사용한다. CLI 인수에는 비밀번호/DSN을 넣지 않는다.

```powershell
# 아래는 목요일 실제 대상 확인 후의 형식. 지금은 실행하지 않는다.
$run = 'C:\Users\user\Documents\Labbit-DR-Evidence\LBT-60\<RUN_ID>\data'
$baseline = (Get-Content -Raw "$run/run.json" | ConvertFrom-Json).fixture
python scripts/osaka_dr_ledger.py write --run-dir $run --psql '<psql 실행파일>' --service seoul-dr-source --expected-host '<서울 실Endpoint>' --expected-database labbit_db --expected-user '<실행 role>' --confirmed-app-revision $baseline.app_revision --confirm LBT57_SYNTHETIC_LEDGER_WRITE
```

4. Collector는 요청을 보내기 **전에 INTENT를 flush+fsync**, `COMMIT;` 다음의 고유 psql 표식을 수신한 경우에만 ACK를 기록한다. ACK는 `INSERT RETURNING`/row timestamp/readback에서 추정하지 않는다. 원본 기록 실패·timeout·연결 유실은 추가 쓰기를 중단한다. 프로세스 시작 전 실패만 NOT_SENT, 시작 뒤 응답 불명은 UNKNOWN이다. COMMIT은 됐지만 응답이 없을 수 있다. 같은 Run을 자동 재전송·재시작하지 않는다. crash의 unresolved INTENT도 UNKNOWN으로 취급한다. **Collector 강제 종료만으로 DB Fencing이 완료되지는 않는다.** fault 진입 전 남은 psql/DB 세션·진행 중 transaction 및 재시작 차단을 별도 확인한다.
5. 쓰기 종료 후 새 read-only 세션의 source snapshot을 남긴다. 실제 Osaka 복제 후 또는 승인된 복구 시점에 같은 방식으로 Osaka snapshot을 만든다. `--service/expected-host/user`는 각 실물에 맞추고 `--region ap-northeast-2` 또는 `ap-northeast-3`을 명시한다. Snapshot은 실패 시 빈 결과로 성공 처리하지 않고 새 output 파일만 쓴다.

```powershell
python scripts/osaka_dr_ledger.py snapshot --run-dir $run --output "$run/osaka-snapshot.json" --psql '<psql>' --service osaka-dr-recovery --expected-host '<Osaka 실Endpoint>' --expected-database labbit_db --expected-user '<관측 role>' --confirmed-app-revision $baseline.app_revision --confirm LBT57_SYNTHETIC_LEDGER_SNAPSHOT --region ap-northeast-3
python scripts/osaka_dr_ledger.py compare --run-dir $run --snapshot "$run/osaka-snapshot.json" --output "$run/comparison.json"
```

6. 대조는 sequence 최고값뿐 아니라 마지막 **연속** 복구 sequence·성공 ACK 전체 identity/payload·누락/중복/예상 외 행·baseline 조직/사용자/수업/멤버십·정확한 Migration을 확인한다. ACK1,2,3 중 복구1,3은 최대3이어도 연속1·누락2다. UNKNOWN row를 발견하면 `committed_observed_not_ack_sequences`에 기록하며 과거 ACK로 소급하지 않는다. `marker_consistency=MATCH`도 **marker/baseline 대조 범위**다. Single Writer·Fencing·복제 lineage·실제 standby role·동일 history의 LSN 관계는 별도 검토한다. `rpo_seconds=null`과 원본RPO NOT_MEASURED를 유지하고 희철이 실제 fault/clock/계보 근거로 판정표에 연결한다.
7. **Ledger marker가 있는 동안 기존 정적 `verify.sql`은 정상적으로 거절한다.** 해당 단계는 이 marker-aware snapshot/compare를 사용한다. 기존 검사를 marker를 무시하도록 변경하지 않는다. 시험 종료·증거 보존 후 marker cleanup을 먼저 하고, 정적 verify/cleanup을 이어간다.

## Evidence 고정·복사 후 대조

Collector가 종료된 뒤 clock/계보/비교 자료를 넣고 data 폴더를 고정한다. 완전/불완전 모두 원본 파일 hash를 보존할 수 있으며, seal의 `collection_status=INCOMPLETE`는 실패를 숨기지 않는다. hash는 서명이나 권한·업로드 증거가 아니다.

```powershell
python scripts/osaka_dr_ledger.py seal --run-dir $run --output '<RUN_ID 폴더>/seal.json'
# 반영 승인 후 private labbit-infra의 고정 commit에서 해당 Run을 내려받고 별도 검증자가:
python scripts/osaka_dr_ledger.py verify-seal --run-dir '<내려받은 Run>/data' --manifest '<내려받은 Run>/seal.json' --output '<내려받은 Run>/copy-verification.json'
```

missing/extra/변경 파일은 거절한다. 검증 결과를 data 안에 추가하면 seal과 달라지므로 data 밖에 둔다. 실제 2인 검증/ACL·보존/외부 업로드는 도구가 자동 완료 표시하지 않는다. 손상/잘린 JSONL은 원본 보존 후 실패로 기록하고 강제 수정·ACK 재작성하지 않는다. `.collector.lock`이 남은 crash도 해당 Run 재쓰기는 금지하고 원본 확인 후 잠금 파일의 보관/해제만 별도 판단한다.

Git 공유 경로는 루트 `.gitattributes`의 `-text -ident -filter -working-tree-encoding`을 적용한다. `core.autocrlf=true`여도 원본을 변환하지 않아야 하며 전송/수신 환경의 우선 설정을 포함해 `git check-attr` 네 속성이 각 파일에서 모두 `unset`인지 확인한다. stage blob의 hash도 원본과 대조하고, 고정 commit의 수신 사본을 다시 verify-seal한다. 실제 Run 업로드/수신 검증은 미실행이며 [상세 순서](../evidence/dr/LBT-60/README.md)를 따른다.

## 시험 후 marker 정리 (지금은 SQL 생성만 가능)

```powershell
python scripts/osaka_dr_ledger.py cleanup-sql --run-dir $run --output '<RUN_ID 폴더>/cleanup-markers.sql'
# 현 Writer·증거보존/정리 기준 확인 후, 별도 새 psql에서
# 기존 정적 seed와 같은 expected_host/database/user/revision 변수 및
# confirm=LBT57_SYNTHETIC_LEDGER_CLEANUP을 주어 -X -w -f로 실행한다.
```

생성 SQL은 Ledger에 시도된 정확한 marker UUID만 다룬다. 실제 존재 행의 tenant/name/고정 timestamp가 다르면 중단하고 외부 FK 참조가 있으면 전체 삭제가 rollback된다. 사라진 UNKNOWN marker를 생성하거나 다른 Run/일반 업무 행을 정리하지 않는다. 그 뒤 정적 `verify.sql` → 보존 기준에 따른 정적 `cleanup.sql`을 실행한다. CASCADE/TRUNCATE/Source·Replica 각각 무분별 cleanup은 금지하며 RDS/백업/KMS 삭제는 별도 Infra 수명주기다.

## 재현·검증 한계

```powershell
python -m unittest discover -s scripts/tests -p test_osaka_dr_ledger.py -v
python scripts/tests/check_osaka_ledger_local.py --app-root '<App checkout>' --pg-bin '<ASCII PostgreSQL16 bin>'
```

PG 검사는 기존 isolated bootstrap을 재사용하고 실제 `labbit-migrate`10개를 적용한 새 loopback-only cluster에 시험한다. 외부 DSN/기존 DB는 받지 않으며 종료 후 stop/status를 확인한다. Windows는 ASCII PG 설치 경로/junction과 data 경로가 필요하다. 모든 실제 RDS/TLS/private 연결·Multi-AZ/실 cross-region Replica·승격/Failback·Fencing·시간 동기화·외부 원본 보존·G5/G6·제품 API ACK·실제 RTO/RPO는 미실행이다.

psql ON_ERROR_STOP/명령 순서와 service/TLS 연결 인수는 [PostgreSQL16 psql](https://www.postgresql.org/docs/16/app-psql.html) 및 [libpq 연결](https://www.postgresql.org/docs/16/libpq-connect.html)을 따른다. 이 도구의 post-COMMIT 표식은 해당 순서에 기초한 제한된 DB 응답 증거다.

## 희철님께 전달할 초안 (미전송)

> 희철님, 원본 수집은 제 PC의 `Labbit-DR-Evidence/LBT-60/<RUN_ID>`에 하고, 비민감 Ledger 원장·DB 대조 결과·hash 목록은 기존 비공개 `labbit-infra`의 `runbooks/evidence/dr/LBT-60/<RUN_ID>/`에 보관하는 것으로 정리했습니다. 희철님 repo 읽기 권한도 확인했습니다. 실제 수집·검토·반영 후 고정 commit 링크를 공유드리면 해당 원본으로 Timeline/판정표에 연결 부탁드립니다. 내부 Endpoint/관리 원문은 Git 밖 제한 폴더에 별도 보관하겠습니다. DB COMMIT 수신 UTC는 서버의 정확한 COMMIT 시각/Backend HTTP ACK와 구분하며 UNKNOWN도 보존합니다. 실제 주기/시험창·clock 근거는 함께 맞추겠습니다. 현재는 준비 단계로 실제 RDS 쓰기/업로드·RPO 측정은 하지 않았습니다.
