# LBT-57 · 합성 데이터 생성 준비 Pre-merge Audit

2026-11-03. 사용자 `PRE_MERGE_AUDIT.md` 전체를 읽고 적용했다. 요청 범위는 **로컬 생성 스크립트·실행서 준비**, 실제 RDS 입력은 **11/05 목요일 배포 후**다. 이 감사는 LBT-57 전체 완료나 G5/G6 GO가 아니다.

## 1. 기준·전체 변경과 승계

- Repo `ktcloud4-SL/labbit-infra`, branch `codex/LBT-57-seoul-redeploy`.
- PR38 base `2b494893bb13fe75f10442868e039739e15648bb`; HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`; 원격 main `ca66c4de14d9f66d9b14a99b0a8416005cdf4a82`를 이번에 `git ls-remote`로 재확인했다.
- 전체 candidate **175파일**, base→HEAD **152파일**, staged/unstaged/untracked를 합친 로컬 delta **28파일**(겹침 포함). 이번 신규 delta는 생성기·unit·PG harness·운영문서·findings·audit·results **7개 새 파일**과 기존 Seoul 운영문서1개 갱신이다. 기존 Seoul 로컬 준비21파일의 기능은 보존한다.
- [results](2026-11-03-LBT-57-synthetic-results.json)에 전체175경로·파일별 목적/검토 방식·source byte/LF hash173개를 기록했다. audit/results 자체2개는 순환 hash를 피하려 제외한다. 기존166-entry manifest는 모두 대조했다. 기존 운영문서는 수정 전 snapshot과 byte/LF hash가 같음을 확인하고 새 문서만 직접 delta 리뷰했다. 나머지165파일은 현재 bytes/LF 그대로 일치한다.
- 기존152 PR diff와 Seoul 준비는 [기존 audit](2026-11-03-LBT-57-seoul-redeploy-audit.md) 및 그 이전 SA publish audit의 전체 검토를 승계한다. 기존 Terraform/Helm/plan 검증을 이번에 전부 재실행했다고 주장하지 않는다. 이번 범위에서 새 SQL 계약/앱consumer/실행 경계를 직접 검토하고 Python 전체 기본 회귀를 재실행했다.
- 기존 Source전용10.30 VPC·marker DB·SSM 대안의 다른 worktree 변경은 미선정 대안으로 보존하고 현재 candidate에서 제외한다. 현재 선택 경로는 **기존 Seoul Terraform 재생성 RDS의 labbit_db**다.

## 2. 직접 확인한 최신 SSOT

- 최신 사용자 지시 및 제공된 광근/희철/주희 회신. 최종 Backend digest/Migration 기준을 광근이 배포 전 공유한다는 사실과 후보값을 구분했다. 목요일 이후 실제 입력 조건을 우선한다.
- [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57) 본문·최신댓글(최신 updated2026-11-03T11:02:52+09:00), [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문·댓글을 직접 읽었다. Source 부재/신규 Synthetic·원본RPO 제외, DB/WAL/Schema/ACK 인수, 최종scope/G5G6 책임이 관련된다.
- [공동 패킷53149698](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/53149698) §7 Ledger·UTC·원본, §9 Owner 및 최신 인수 부록. 코드 준비와 실환경 승인·Single Writer·Fencing·Failback을 구분한다. 패킷의 과거 SA 재합의 문구는 최신 사용자 확정 **GitOps SA 생성/Infra PodIdentity·NS·SPC**보다 우선하지 않는다.
- Infra `CONTRIBUTING.md`, App `AGENTS.md`/`CONTRIBUTING.md`/`TESTING.md`, App `db/migrations/README.md`, 000001 및 현재10개 migration, `migration.go`/`migrate.go`/`dsn.go`, `cmd/labbit-migrate`, `runtime/` 계약을 직접 확인했다. App candidate는 현재 main **fd1933c76d725e3f28e94ff2ed69a89fbcddf84d**이며 최종 채택으로 간주하지 않는다.
- 적용 경계: DB physical schema·UUID bootstrap·tenant FK/RESTRICT·checksum·migration-before-rollout·DSN FILE가 직접 관련된다. HTTP/Connector/Realtime/Provider 계약은 변경하지 않고 해당 실행행·인증·payload·Terminal 본문도 생성하지 않는다. 따라서 이 준비를 제품 E2E로 인정하지 않는다. App 코드는 수정하지 않아 App `make setup/test` 전수는 이번 Infra delta에 해당 없음; 실제 owning migration runner는 build/up 실행했다. Notion/브라우저/외부 검색은 필요 없음; 연결된 Jira/Confluence와 로컬 Git 원문을 사용했다.

## 3. 요구사항→구현→검증 추적성

| 요구사항·AC | 원문·기준 | 구현·경계 | 실제 자동검증·tested source | 실환경/공백·판정 |
|---|---|---|---|---|
| 지금 생성만, 실제 입력 목요일 이후 | 최신 사용자 요청 | `generate_osaka_synthetic.py:28,197–235`, 미래 psql 단계 분리 | unit5 중 Git외 command 거부/파일산출·overwrite 거부; 후보 패키지 생성. results source hash 고정 | AWS/실RDS 접속 없음. 준비 범위 충족 |
| 기존 Seoul labbit_db에 canonical 관계형 데이터 | 사용자 Source방향; App000001/README tenant·외부UUID | `fixture():58–82`, TABLES, typed recordset, 별도 operator SQL | actual PG16.15+actual labbit-migrate10개,1/4/1/4 행 tenant·membership 대조, unrelated row 보존 | 최소 관계형 후보. 로그인·제품Lab/Provider·최종Fixture범위 미확정 |
| Migration/image 기준 분리 | 광근 회신; App migration.go 원본bytes SHA256 | `migration_baseline():32–55`, manifest App SHA/digest, common exact ledger 집합 | 변경 checksum·future version 거부/무쓰기, working SQL 내용/집합 비교; 실제runner ledger와일치 | digest null·후보10개. 최종 freeze 후 재생성·동일로컬검사 필요 |
| 잘못된 대상·무확인 mutation 방지 | 최신 사용자시점·Seoul/Osaka 인수 | `common():119–155`, explicit host/currentDB/user/revision/confirm; writer recovery거부 | target/host/user/confirm/revision 부정 실제PG 무쓰기; readonly verify PASS | 실제계정/리전/resourceID/TLS/접속경로·실Replica recovery분기는 미검증, SQL보조guard가대체않음 |
| 원자성·중복·동시성/재시작 | App runner lock/checksum·운영원본 보존 | `sql_package():171–194`, session lock BEFORE snapshot, transaction INSERT, no upsert | 중복PK 유지·중간users충돌 rollback·경쟁migration commit후새기준거부 실제PG PASS | 응답유실이면 UNKNOWN, 재조회전재전송금지. 강제kill/실네트워크응답유실은미실행 |
| 내용정합·정리 범위 | canonical DDL RESTRICT·Owner수명주기 | `comparison():104–116`, `owned():95–101`, cleanup reverse table order | rowpayload drift verify/cleanup거부, externalFK cleanup전체rollback, unrelated row유지 | 현재Writer/계보/유지기준 확인후만cleanup. RDS/백업/KMS 삭제명령없음 |
| 원본RPO와합성·ACK 구분 | 광근·희철 회신; packet§7 | snapshot kind=PERSISTED_FIXTURE_READBACK, synthetic_only/NOT_MEASURED, 운영문서Ledger경계 | COMMIT후별도readback·readonly환경성공, manifest·3SQL hash검증 | 지속sequence/성공ACK원장/clock/외부보관·RPO측정은미구현·미실행, 준비범위밖후속 |

## 4. Findings·실패·보안·수명주기

[수정 전 findings](2026-11-03-LBT-57-synthetic-findings.md)의 Y01은 이전 marker SQL과 현재대상 계약 차이를 새 App fixture로 처리했고 Y02 최신목요일 일정은 운영문서만 정정했다. Y03은 독립 reviewer가 stale RR snapshot을 실제PG red 재현했고 session lock-before-BEGIN으로 수정, 경쟁migration 실제PG green 회귀로 닫았다. 수정 전 commentary 후 작업했으며 별도 reviewer가 수정 코드를 재검토했다.

- 입력: nonzero UUID/학생1..100/UTC offset/immutable image 형식/원본SQL집합·내용 검사. 생성만 수행하며 output존재시거절. 디스크 부분실패 폴더는 실행하지 않고 새폴더로재생성한다. 파일수나 행수만으로checksum/payload판정않음.
- 보안: credential 없는정적합성값만출력. SQL은 `public` table을명시하고 search_path=pg_catalog; 안전한구조화값만literal로생성. DSN/password를명령/manifest에받지않음. 실제실행서비스/CA·계정/리전·인수값검사는목요일운영자단계. DB관리권한으로SQL을직접변형하는악의적운영자는보조guard의보호범위가아님.
- 동시성: migration과동일globalkey session lock을 RR snapshot전에획득,seed→commit→readback까지유지. mutation은4coretables lock5s,statement30s. 같은Run/식별자재사용은PK오류로failclosed하며갱신/중복생성않음. 앱Writer가고의로Fixture를변경하면대조실패/정리중단한다.
- 실패·재시작: transaction중실패는rollback; COMMIT후readback또는응답실패는committed일수있으므로UNKNOWN이다. 생성manifest와같은Run으로readonlyverify한후판단하며재시도자동화없음. 새psql프로세스종료가sessionlock해제경계여서 `-1`/열린transaction/interactive재사용금지를문서화했다.
- Cleanup: exactownedpayload를먼저대조하고자식→부모삭제. 외부FK가있으면앞서삭제한membership도rollback됨을실제PG확인. 다른Run/일반조직row는보존. 클러스터/RDS/네트워크수명주기는이생성기에해당없으며기존IaC감사승계,현Writer/재보호·데이터보존판단은실환경후속이다.
- local harness: ambient PG/DSN제거,새임의data·127.0.0.1·임의port만사용. local trust인증은이격리cluster만이고운영실행권장값아님. 마지막stop0/status3. 로컬data/log와ASCIIbinaryjunction은비용없는감사잔여파일로보존. PTY/SFTP/browser채널재연결은이번CLI/SQL범위에해당없음.

## 5. 실제 실행·Mock·미실행 Evidence

- **Python 전체51 PASS/0error/0skip**, 신규generator5포함. 최초전체discovery는jsonschema미설치로47실행+1import오류였고숨기지않는다. ignored `.local/synthetic/python-deps`에jsonschema4.26.0과dependencies를설치하고PYTHONPATH설정후51재실행PASS. generator단독은표준라이브러리만필요하다. 기존unit의AWS경계는Mock이며실조회성공주장않음.
- **실제 local PG16.15 integration8 PASS/0fail/0error/0skip**: 실제App runnerbuild/up10개,seed/readonlyverify/cleanup,잘못된target·checksum/futuremigration,duplicate,부분실패rollback,drift,externalFK,잠금경합. 구현자 `.local/synthetic/verification-bb3faadcc4344df680898032d9916ddf`와독립reviewer `verification-9e9a6719d3a842c29dcf021a04823a77`의results/tests/commands원본및sourcehash일치검증. 두번의8시험을서로다른16시나리오로합산않음.
- 초기canonicalbyte/WindowsGitstat/비ASCIIinitdb실패를findings와results에보존. 서버시작전실패와SQL실패를구분한다. reviewer의Y03red원본을복사하지않고원래경로/hash를별도로보존한다. 최종local서버둘모두종료확인.
- 후보Run `0d57dd91-4fc1-41f0-9e3a-2cae840d6003`, `.local/synthetic/prepared-20261103-0d57dd91`의manifest+3SQLhash를기록하고독립재생성bytes일치를확인했다. Gitignored지만운영문서에명령·입력·경로가있어재생성가능하다. 실제생성helper는repo내스크립트이며외부 `outputs/synthetic-fixture-20261103/finalize.py`는감사집합/hash계산용이고sourcehash를results에기록한다.
- **미실행:** AWS/실RDS/TLS/Tailscale/실Replica recovery분기,실환경Migration·seed,Backend로그인/API/Connector/Provider/E2E,쓰기부하·ACK원장/clock/RPO,실승격/oldwriterFencing/Failback/재보호/G5G6. Mock/localPG로이들을PASS처리않음. 이번새delta는AWS API를호출하지않았고기존Networkplan·상태조회는이전감사의역사기록이다. push/PR/merge/팀원메시지없음.

## 6. 독립 검토·판정

`/root/synthetic_fixture_review`가감사문서·최신AppSSOT·기존전체승계집합과신규코드를독립검토했다. Y03을발견/실제red재현했고새unit5·실제PG8을별도로실행해green확인했다. 신규운영문서·SQL3개재생성·기존manifest승계/최종집합까지확인한결과는results.reviewer에기록한다. 구현자와reviewer가같은워크스페이스를사용하지만별도판단·별도cluster실행이었으며독립AWS검증은없다.

**판정 범위:** 요청된로컬합성데이터생성준비는자동검증·실제localPG·독립검토로충족한다. 최종배포baseline수신후재생성/회귀와목요일실제RDS입력은남는다. 기존InfraPR38전체원격반영/병합/배포승인이나LBT57전체완료판정은아니다. 기존상태/최종가격·인수·실제관리경로/Source·Replica·Fencing·Ledger/G5G6의공백은그대로구분해후속수행한다.
