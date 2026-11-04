# LBT-57 · 서울 Source 합성 데이터 준비

2026-11-03. **목요일 11/05 배포 후 입력**한다. 기존 서울 Terraform으로 재생성할 `labbit-seoul-rds`/`labbit_db` 대상이며 별도 Source VPC·RDS를 추가하는 스크립트가 아니다. [서울 재배포](aws-seoul-dr-redeploy.md) 및 [G5/G6 패킷 §7](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/53149698)의 Source/Ledger 경계를 유지한다.

## 준비한 범위

- `scripts/generate_osaka_synthetic.py`: Python 표준 라이브러리와 로컬 Git 조회만 사용. DB/AWS 접속·Migration·입력을 실행하지 않는다.
- `manifest.json`, `seed.sql`, `verify.sql`, `cleanup.sql` 생성. 출력 폴더는 새 경로만 허용하며 기존 Run 파일을 덮어쓰지 않는다. 중간 디스크 오류 시 불완전 폴더를 실행하지 말고 새 경로로 재생성한다.
- 기본 **조직1·수업1·강사1·학생3·멤버십4** 후보. 외부 생성 UUIDv5와 동일 tenant FK로 식별한다. `local_accounts`, 암호·세션·Connector·LabExecution·Operation·Provider 자원은 생성하지 않는다. 로그인·서비스 전체 복구 시험용 bootstrap을 대신하지 않는다.
- 스키마는 App의 `db/migrations` 소유다. 별도 제품 DDL이나 Migration 수정은 없다. 후보 App main `fd1933c76d725e3f28e94ff2ed69a89fbcddf84d`의 Migration10개를 로컬 시험한다. **받은 Migration은 이번 배포 App revision과 연결하고, 아직 받지 않은 경우 Backend image digest를 인수한다.** 별도 Migration 산출물을 다시 요청하지 않는다. 실제 채택 이미지/Fixture 범위와 이 후보가 같은지는 배포 전에 맞춘다.

## 지금: offline 생성

Infra 저장소 루트에서 Python3.11+로 실행한다. App checkout은 채택할 commit을 별도로 checkout하고 SQL 변경/미추적 SQL이 없어야 한다. 생성기는 Windows 개행과 무관하게 **Git HEAD SQL blob 원본 bytes SHA256**을 기록하며 작업 SQL 내용이 다른 경우 거절한다.

```powershell
$runId = [guid]::NewGuid().ToString()
python scripts/generate_osaka_synthetic.py --app-root ../labbit-app --run-id $runId --students 3 --output ".local/synthetic/$runId"
```

받은 Migration과 채택 App commit·이미지 digest를 연결한 후 `--backend-digest ghcr.io/ktcloud4-sl/backend@sha256:<64자리>`로 새 폴더에 재생성하고 아래 로컬 검사를 재실행한다. digest는 문자열 형식·인수 기록이며 이미지 registry 조회/서명 검증이나 PM의 채택을 자동 입증하지 않는다. `baseline_status=CANDIDATE_REQUIRES_DEPLOYMENT_FREEZE`는 최종 기준과 연결할 준비 상태다. `--fixture-time`은 합성 row의 고정 `created_at` 입력이며 실제 실행/ACK 시각이 아니다.

현재 준비 패키지: `.local/synthetic/prepared-20261103-0d57dd91` (Run ID `0d57dd91-4fc1-41f0-9e3a-2cae840d6003`, 학생3). credential 없는 로컬 생성물이며 아직 배포 대상에 입력하지 않았다.

## 목요일: 실제 대상 확인 후 입력

**11/04 실행 방식:** 초기 Migration → seed → 정적 대조는 [기존 EKS Job 패키지](aws-seoul-db-jobs.md)를 사용한다. 아래 psql 예시는 SQL의 수동 실행 계약이며 PC 직접 DB 접속·Tailscale을 필수로 정한 것이 아니다. EKS Job 생성기도 같은 canonical SQL/기준선/직접 RDS host를 사용한다. Fencing 이후 service Job을 관리 접속 예외로 허용하지 않는다.

1. 실제 Source 계정/Seoul 리전/RDS resource ID·Endpoint·논리 DB·사용자를 AWS 인수값과 대조한다. 기존 삭제된 DB 계보를 재사용했다고 기록하지 않는다. private 관리 경로·TLS·SG 및 Source 쓰기 가능 상태 확인이 먼저다. SQL의 host/user/DB 검사는 이 인프라 확인을 대체하지 않는다.
2. 광근 확정 이미지·Migration 기준을 고정하고 **`labbit-migrate up`을 먼저 실행**한다. 운영 환경은 `LABBIT_DATABASE_DSN_FILE`을 사용하며 DSN/비밀번호를 CLI·Git·공유 로그에 넣지 않는다. 실제 적용 ledger와 Fixture의 version/name/checksum **전체 집합**이 일치해야 한다. 미래 Migration 추가/누락/체크섬 차이도 차단한다.
3. 제한 권한 PGSERVICEFILE/PGPASSFILE과 신뢰 CA로 `sslmode=verify-full`을 설정한다. 서비스의 **직접 RDS host**와 `expected_host`를 일치시킨다. SSH 로컬 포워드 주소를 RDS host인 것처럼 입력하지 않는다. psql은 각 SQL마다 새 프로세스로 `-X -w -f`를 사용한다. **`-1/--single-transaction`·이미 열린 transaction·interactive `\i` 재사용은 금지**한다. SQL이 transaction과 session lock을 소유하며 오류 때 프로세스 종료로 lock/미commit transaction을 해제해야 한다. 아래는 목요일 실행 형식이며 **현재 실행하지 않는다**.

```powershell
# PGSERVICEFILE/PGPASSFILE 및 인증서 경로는 Git 밖에 준비.
$env:PGSSLMODE = 'verify-full'
$env:PGSSLROOTCERT = '<검증한 RDS CA 파일>'
$package = '<최종 기준으로 생성한 패키지 폴더>'
$baseline = Get-Content -Raw "$package/manifest.json" | ConvertFrom-Json
$targetHost = '<AWS에서 확인한 서울 RDS Endpoint>'
psql -X -w 'service=seoul-dr-source' -v "expected_host=$targetHost" -v 'expected_database=labbit_db' -v 'expected_user=labbit_user' -v "confirmed_app_revision=$($baseline.app_revision)" -v 'confirm=LBT57_SYNTHETIC_SEED' -f "$package/seed.sql"
```

`seed.sql`은 단일 transaction에 입력·내용 대조·COMMIT한 뒤 별도 read-only transaction으로 영속 데이터 전체를 재조회한다. Migration runner와 같은 advisory lock을 snapshot 생성 전에 확보하고 seed/readback 끝까지 유지한다. 잠금 대기는30초, table lock은5초로 제한한다. 동일 Run 재입력은 PK 오류로 거절하며 기존 값을 갱신하지 않는다.

4. 종료코드0과 `kind=PERSISTED_FIXTURE_READBACK` JSON을 확인해 Run ID·행별 payload를 원본 증거와 보존한다. timeout·연결 단절·readback 실패는 **seed COMMIT 여부 UNKNOWN**일 수 있으므로 바로 다시 입력하지 않는다. 먼저 `verify.sql`로 같은 Run을 대조한다. 실패 원인에 따라 SQLSTATE를 확인하고 새 Run으로 회피 입력하지 않는다.
5. Replica 생성·복제 확인 후 정적 Fixture만 있는 경우 `verify.sql`을 **실제 Osaka 대상 host/user/DB**와 `confirm=LBT57_SYNTHETIC_VERIFY`로 실행한다. 검증은 read-only이며 복구 중 Replica도 허용한다. **[ACK Ledger](aws-osaka-dr-ledger.md) marker를 추가한 동안은 전용 marker-aware snapshot/compare를 사용한다.** strict 정적 검사는 marker를 예상 외 행으로 거절하며, marker cleanup 후 다시 사용한다. source/replica 계보·WAL·Schema·Single Writer·Fencing은 별도 확인한다. 행 수뿐 아니라 ID·tenant·역할·내용·고정 시각과 예상 외 행을 비교한다.

## 시험 종료 후 정리와 Ledger 경계

`cleanup.sql`은 실행 대상 재확인 후 `confirm=LBT57_SYNTHETIC_CLEANUP`으로 별도 실행한다. 내용이 원본 manifest와 일치할 때만 해당 Run의 멤버십→수업→사용자→조직을 삭제한다. 변경된 Fixture나 외부 FK 참조가 있으면 전체 transaction이 실패하므로 원인을 확인한다. 임의 CASCADE/TRUNCATE/강제 삭제로 우회하지 않는다. 다른 Run·실제 업무 데이터 및 RDS/백업/KMS/네트워크는 삭제하지 않는다. Source/Replica에 각각 독립 cleanup을 실행하지 말고 현재 Writer·복제 방향·Drill 보존 기준에 맞춘다.

이 패키지는 **정적 baseline 데이터 생성/대조**다. 별도 [ACK 수집기·복구 대조](aws-osaka-dr-ledger.md)를 함께 준비하되 정적 seed readback이나 `created_at`을 서버 성공 ACK 시각으로 사용하지 않는다. Ledger marker 정리를 먼저 하고 정적 verify/cleanup을 이어간다. 서빈의 실제 쓰기/ACK/복구 후 대조 원본과 희철의 Timeline·판정 연결, UTC clock 근거·원본 공유 저장소·쓰기 주기 확정은 실행 인수에 남는다. 합성 결과와 삭제된 원본 데이터 복구/RPO는 별도 기록한다.

## 로컬 검증 재현

```powershell
python -m unittest discover -s scripts/tests -p test_generate_osaka_synthetic.py -v
python scripts/tests/check_osaka_synthetic_local.py --app-root ../labbit-app --pg-bin '<PostgreSQL16 bin>'
```

후자는 Go로 실제 `labbit-migrate`를 build하고 새 loopback-only PG cluster에 실행한다. 외부 DSN·기존 cluster를 받지 않으며 ambient PG/DSN 설정을 제거한다. App SQL은 이미지와 같은 Git blob bytes여야 한다. Windows에서는 PostgreSQL 배포 경로와 data 경로가 ASCII여야 한다(ASCII junction을 사용하는 경우 실제 경로로 resolve하지 않음). 최종 `results.json`의 실제 시험 수·cleanup/server_stopped와 원본 `commands.jsonl`·`tests.log`를 확인한다. 로컬 데이터/로그는 보존하되 서버는 종료한다. AWS RDS·TLS·Tailscale·실제 Replica·G5/G6·실제 RPO는 이 검사에 포함하지 않는다.
