# LBT-57 · ACK Ledger / Evidence 로컬 준비 Pre-merge Audit

2026-11-04. 사용자 `PRE_MERGE_AUDIT.md` 전체를 읽고 적용했다. 요청은 **ACK 수집·복구 DB 대조·Evidence 준비**이며 실제 AWS/운영 RDS 입력은11/05 이후다. 이 기록은 로컬 준비의 감사이며 LBT-57/G5/G6 완료·배포·push 승인 기록이 아니다.

## 기준·전체 diff와 승계

- Repo `ktcloud4-SL/labbit-infra`, branch `codex/LBT-57-seoul-redeploy`. Base `2b494893bb13fe75f10442868e039739e15648bb`, HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`.
- 이번 `git ls-remote`에서 Infra main `ca66c4de14d9f66d9b14a99b0a8416005cdf4a82`, App main `fd1933c76d725e3f28e94ff2ed69a89fbcddf84d`가 기존 기준과 같음을 확인했다. 원격 PR/브랜치에 이번 delta를 올리지 않았다.
- 전체 base→HEAD+staged/unstaged/untracked **182파일**(base→HEAD152, local delta35, 겹침 포함)은 results의 파일별180항목 manifest로 고정한다. 기존175 candidate는 [11/03 synthetic audit](2026-11-03-LBT-57-synthetic-audit.md) 및 Seoul/SA audit를 승계하고 hash로 확인한다. 이번 변경은 **새 수집기·unit·PG harness·Ledger runbook·findings/audit/results 7파일**, 기존 synthetic runbook1개 갱신이다. 기존 코드·SQL·Terraform은 변하지 않았다.
- 이전 manifest173개 중 synthetic runbook1개는 변경 전 snapshot을 이전 hash와 대조하고 새 본문을 직접 검토한다. 나머지 기존 manifest 항목은 byte/LF hash 그대로인지 확인한다. 이전 audit/results는 역사 기록으로 보존한다. 전체 파일별 목적·직접/승계 검토와 source hash는 [results](2026-11-04-LBT-57-ledger-results.json)에 기록한다. 감사 자신/results는 순환 hash 때문에 제외한다.
- 기존 Terraform/Helm·plan 결과는 과거 source 범위의 검증으로 승계하며 이번에 모두 재실행했다고 하지 않는다. 별도10.30 Source RDS/marker 전용DB/SSM 대안 worktree는 최종 candidate 밖이다.

## 최신 요구사항·owning SSOT

- 현재 사용자 확정: **11/05 기존 서울 Terraform으로 새로 생성하는 서울 RDS**를 Osaka Source로 사용한다. 별도 테스트 RDS 없음. 받은 Migration을 App revision과 연결하며 Migration 재송부를 요구하지 않는다. 이미지 digest는 아직 못 받은 경우만 인수한다. SA는 GitOps 생성, Infra는 PodIdentity/NS/SPC를 관리한다. 오래된 문서의 재합의 질문을 새 blocker로 되살리지 않는다.
- [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57) 본문/댓글을 이번에 직접 조회했다. updated `2026-11-04T09:42:42+09:00`, #11065는 새로 생성할 서울 Source와 아직 미검증인 Ledger/실환경 경계를 반영한다. [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) updated `2026-11-03T11:27:38+09:00` 본문/최신 댓글에서 Seobin Data·Heechul Timeline·PM Scope, 기존/신규 Writer 및 UNKNOWN, 실제 RTO/RPO와 Cleanup 경계를 확인했다.
- [공동 실행 패킷53149698](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/53149698)은 이번에 두 번 직접 조회했다. 최신 D01은 재구축 서울 RDS Source 방향 수신, D06 Ledger, D08 clock은 실제 인수 대기. §7은 공통 Run/사건 ID·UTC·Owner·비밀 제거 원본·보관 위치·2인 검증, clock offset/오차 확인 및 실제 ACK/복원 원본 없는 숫자 RPO 금지를 요구한다. 기술 결정은 최신 사용자 확정이 우선하며 문서 PENDING을 이유로 같은 결정을 다시 묻지 않는다.
- Infra CONTRIBUTING, App AGENTS/TESTING·db/migrations README/000001 및 기존10개 Migration/runner 계약, Infra DB전환§2/4와 strict fixture verifier를 확인했다. App revision은 fd1933c 후보이며 제품 DDL/Runtime/HTTP/Connector/Realtime/Provider 계약을 변경하지 않는다. `classes`의 외부UUID·tenant FK·고정 합성 timestamp·RESTRICT 정리가 직접 영향받는다. App 코드를 수정하지 않아 App make setup/test 전수는 해당 없음; 실제 owning migration runner10개는 PG bootstrap에서 실행했다.
- PostgreSQL16 [psql](https://www.postgresql.org/docs/16/app-psql.html) 및 [libpq 연결](https://www.postgresql.org/docs/16/libpq-connect.html)을 직접 확인했다. ON_ERROR_STOP·COMMIT 다음 표식·service/TLS 인수에 적용한다. 별도 Notion/Pages/브라우저 UI는 쓰지 않았다. Jira/Confluence는 read-only이며 외부 메시지·문서 수정은 없었다.

## 요구사항 → 구현 → 시험 → 실물 증거

| 요구·원문 | 구현 파일·라인 | 자동 시험/실행 source | 실환경·공백/판정 |
|---|---|---|---|
| 현재 offline, 11/05 실입력; 기존 서울 Source | `osaka_dr_ledger.py:77,100,611`, 새 runbook3행 | prepare 실제실행·bounded/input/overwrite unit. canonical fixture의 candidate 패키지 생성 | AWS/실RDS 미접속. 서울 실제 Source 생성/Backup/KMS/사설경로·비용은 후속 |
| 실제 COMMIT 응답과 요청/row시간 구분 (packet§7) | `Psql:217`, `marker_sql:306`, `write:318`, `read_events:143` | Fake receipt 오류·순서/필수필드, 실제PG COMMIT후응답유실 row존재→UNKNOWN/0ACK | DB protocol receipt만. Backend HTTP ACK/정확한 서버commit UTC·실네트워크RPO는 미검증 |
| 쓰기전 durable INTENT, ACK 원본 실패/UNKNOWN/retry 보존 | `Events:122`, write/read_events | INTENT fsync 실패→DB0call; ACK fsync 실패→추가0call·INCOMPLETE; single-use restart·배타lock·UNKNOWN row를ACK로소급않음; 실제PG alternate output 같은Run 재쓰기거절 | fsync 실패는Mock, 강제OS전원/실스토리지failure 미실행. 파일fsync는외부복제/업로드 증명이 아님 |
| run/fixture/seq/request/전체payload·baseline·schema 대조 | `marker:68`, snapshot406, normalized434, compare469 | missing중간2/최대3/연속1; equalcount내용변조·duplicate·extra·baseline누락·identity/schema불일치. 실제PG 새readonly세션 전체대조/기준변조거절 | 실제Osaka recovery role/계보/LSN 상관·SingleWriter·WAL변경과fault boundary는 미검증 |
| 제한된 실행창·식별자/소유권·중복 | prepare77, exclusive112, write318 | count/interval/deadline 경계, fakeclock 지연시 다음INTENT없음; 실제PG strict 이전sequence·PK no-overwrite | DB query45초/lock/statement 제한과 전체monotonic 상한. 승인된 실제주기/시험창은 인수필요 |
| 정적 Fixture consumer·scoped Cleanup | snapshot376, cleanup521, synthetic runbook35·Ledger runbook | marker 중 oldverify거절→markercleanup→oldverify/cleanup PASS; 실제PG 외부FK/내용변조때전체삭제rollback·unrelated 보존 | 현재Writer·승격/역복제·보존판단 후만clean. RDS/백업/KMS destroy 기능없음 |
| 제한된 외부Evidence·원본무결성·2인 | inventory544,seal570,verify592,save_verification604 | 파일hash/extra누락·내부결과출력거절; 실제WindowsJunction외부sentinel거절/보존. seal INCOMPLETE도원본보관 | 최종공유Root/ACL/보존기간/장애리전밖durability·실업로드·실2인검증은 미인수. 로컬staging을완료경로로표시않음 |
| UTC/clock·수치RPO·원본데이터 경계 | parser210, compare469, 새runbook | UTCaware/monotonic receipt 순서·RPO null/NOT_MEASURED. 실제PG결과도RPO미산출 | clock 동기화/offset·fault실시각·복제history 없이숫자RPO확정않음. 삭제된 원본데이터복구 아님 |

## 실패·보안·수명주기 분석

- **입력/원본:** nonzeroRunUUID, canonical synthetic fixture 재구성/전체payload·정확한Migration집합·revision/digest형식, count1..1000/간격0.1..60/전체1..3600초. App SQL/DDL 임의값을 실행하지 않는다. prepare/write/output 모두 기존 경로를 덮어쓰지 않는다. partial JSONL/hash chain/필수receipt없는 ACK는 거절하며 실패원본을 고치지 않는다. 신뢰 운영자가 원본/manifest 자체를 모두 위조하는 경우를 hash서명/신원검증으로 막는 도구는 아니다.
- **실패/상태/재시작:** INTENT를 fsync하기 전 DBcontact0. psql 실행전실패만NOT_SENT, 시작후불명은UNKNOWN. COMMIT뒤표식수신만ACK이며 후속실패도ACK원본을지우지않고추가쓰기중단한다. partial/missing END/result는완전자료로판정않는다. UNKNOWN→관측row가존재해도COMMITTED_OBSERVED정보만추가하며ACK소급없음. 같은Run writer는singleuse, stale lock도자동해제/재실행않는다. 대조/원본확인후다음실행을판단한다.
- **동시성/자원:** run별collector O_EXCL lock과 DB strictpreviouspayload/UUID PK·migration sessionlock-before-RR, mutable4tables lock으로같은Run/다른output·migration경쟁시failclosed. Psql child는timeout/취소/예외시kill/wait/readerjoin/close, filesystemlock은finally해제. 실제동시migration락의기존PG회귀는11/03검증승계이며새collector의OS kill/강제poweroff는미실행이다. ownedfixture의제품writer간섭은검증오류로중단한다.
- **보안:** command에credential/DSN을받지않고privatePGservice/passfile·CA를사용하며ambientPGPASSWORD/OPTIONS/DSN을제거. 실제live는verify-full/CA필수,localtest는직접127.0.0.1일때만별도private harness에서SSLdisable. 임의stdout/stderr/providerraw를원본에저장않는다. synthetic관계형행만내보내며host/user/DB는hash. 대상계정/region/resource/TLS실물검사는SQL보조guard가대체않는다. Evidence링크/reparsepoint는순회전거절·읽기오류failclosed; 경로가고정된뒤다른악의적사용자가교체하는TOCTOU를완전방어하지않으므로ACL/원본고정은운영인수필수다.
- **Cleanup:** Ledger에시도된정확한markerID만삭제, 존재payload가변했으면거절. 외부FK면전체rollback;다른org/Run/일반행보존. 정적cleanup은marker삭제뒤만. DB간현재Writer·보존/계보정책은수동확인후,강제CASCADE/Source·Replica동시삭제없음. 실제유료자원수명주기는기존IaC감사승계및진희비용/정리기준후속이다.
- **파일/보관:** 로컬Evidence/data·PGruntime로그·ASCIIbinaryjunction은감사재현파일로남고server는종료했다. 최종공유경로/ACL/retention/외부보관위치가미정이므로‘외부에안전하게보관완료’라고하지않는다. 서울Pod임시디스크만으로DR원본보존이충족된다고하지않는다. seal은서명·업로드완료·2인판정아니다.

## 실행·Mock·skip·source 차이

- 최종 Python 전체 **69 PASS/0failure/0error/0skip**, 신규Ledger unit18 포함. 기존51의AWS경계는Mock이며이번AWS실조회성공으로확대하지않는다. ignored `.local/synthetic/python-deps`의기존jsonschema4.26.0을PYTHONPATH로사용했고수집기는표준라이브러리만사용한다. 실제WindowsJunction filesystem회귀는실행했다. fsync/timeout·deadline clock fault는Mock이다.
- **실제 local PG16.15 + 실제labbit-migrate10개 + Ledger8시험**을구현자/독립reviewer가각각다른새cluster에서실행했다. 8+8을서로다른16시나리오로합산않는다. 두최종PG실행모두sourceSHA `e2977cf675fdd94cda9f5b2492739d0096efb73ac000fda7cc4cb00eaadf58fa`, source전후일치true, stop0/status3/server_stoppedtrue. 데이터/원본commands/tests/results는경로/hash로보존한다.
- 그뒤L03/L04수정은**DB/ACK/SQL함수변경없고**stat import·inventory/seal/verify CLI출력만변경했다. PG-tested source snapshot을보존하고AST함수별비교/독립review로영향분석했다. 최종unit18/전체69는변경후hash이다. 최종파일hash에서PG를재실행했다고허위표시하지않으며이관계는results에기록한다.
- 초기PG실행의source-hash경쟁·L01redsourcehash미채집한계는[findings](2026-11-04-LBT-57-ledger-findings.md)에숨기지않았다. 기존/중간실패기록은삭제/덮어쓰기않는다.
- **미실행:** 실제AWS/RDS/TLS/권한·사설DB접근·실Replica recovery branch/계보·승격/oldWriter/SingleWriter/Fencing/Failback/재보호·BackendHTTPACK/제품E2E·UTCsync/clockoffset·최종공유RootACL/업로드·실2인검증·G5G6/RTO/RPO. 비용/시험창·PM판정미인수. 수집기지원과실행AC충족을구분한다.

## 두 번째 검토·판정 범위

`/root/synthetic_fixture_review`가최신packet/LBT60/감사지침과새코드·전체승계범위를독립검토하고L01~L04를보고했다. 구현자는사용자수정전보고후고쳤으며실제PG8·unit18 독립실행, 최종182경로/180byte·LF hash/173승계항목·69unit원본·PG양쪽raw/source영향·준비패키지/문서를직접대조해 **PASS_LOCAL_ACK_LEDGER_PREPARATION**으로closure했다. 추가확인된결함은없다. 같은워크스페이스지만별도판단·별도cluster였으며실제AWS독립검증은없다.

**요청된로컬수집기/실행서준비는검증·독립감사범위에서충족한다.** 전체LBT-57완료/PR38원격반영완료/배포가능최종판정은아니다. 남은실행인수는받은Migration↔채택App/digest연결,GitOps최종반영,비용·실규격/유지정리,최종EvidenceRoot·ACL·외부내구성/주기·clock,목요일실제Source→Replica·금요일Drill이다. PM/Owner가이미결정한Source/SA합의를다시승인받으라는뜻이아니다.
