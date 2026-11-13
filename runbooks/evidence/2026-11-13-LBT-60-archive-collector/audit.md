# LBT-60 · SDK Collector·암호화 페이지 저장/재개 audit

2026-11-13 KST. 개인 PRE_MERGE_AUDIT.md 전체·CONTRIBUTING.md를 읽고 적용했다.
사용자 승인 범위는 **실 Collector 연결·페이지별 안전한 저장·중단 후 재개 구현/모의 시험·기존 Draft PR56 반영**이다.
실제 AWS 조회/생성/변경/업로드/삭제·Slack 전송·merge는 수행하지 않았다.

## 버전·전체 변경 검토

- repo `ktcloud4-SL/labbit-infra`, branch `codex/docs/LBT-60-dr-stage2-preparation`.
  base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `c3d411e6c285c9c40a6c761e31d05b1e0df0bdde`.
  최신 main `eab14c79b7b8fbc63f3c19831eafde4e78c61dc4`를 fetch해 확인했다. main의 합성데이터5파일은 경로 중복이 없다.
  publication HEAD는 이 기록을 포함한 commit이며 실행 미커밋 소스는 [validation.json](validation.json) tested source SHA에 묶는다.
- 누적 파일별 목적·크기·SHA inventory는 base부터 staged/unstaged/untracked까지 포함하고 자기 자신만 제외한다.
  parent135파일은 [선행 audit](../2026-11-13-LBT-60-archive-terraform/audit.md)와 inventory134개로 대조한다.
  이번 직접 심층 검토는 신규 Collector/Journal/40tests/request/runbook·CI와 기존 proposal/실행안/attributes 연결이다.
  변경하지 않은 누적 parent 코드의 심층 검토는 선행 audit에 의존하며 전체를 새로 심층 분석했다고 주장하지 않는다.
- 기존 CloudWatch core/scope Plan·Storage SDK/probe·TF/IAM·Lambda/ASL·공통 판정과 과거 실제/합성 Evidence는 불변이다.
  과거2A Artifact index36개와 storage rehearsal index4개의 bytes/SHA를 재검증한다.
- infra repo에 contracts/http·connector·realtime·db/migrations·runtime·docs/backend owning 경로가 없다.
  변경은 제품/API/DB/VM 복구 기능을 수정하지 않는다. 해당 제품 Integration/E2E를 인수한 것이 아니다.

## 최신 SSOT·요구사항 추적성

[Jira LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문·최신11218 댓글
(updated **2026-11-13 11:11:09.775 KST**), [Confluence62881813](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813)
본문v7 및 최신 **footer64782338(11/13 11:08 KST)**를 직접 확인했다. 사용자 제공 최신 QA 회신과 대조했다.
`c3d411e` 정적 설계 PASS_SCOPED / 실수집 준비 BLOCKED / 실제 보존·독립 Readback NV는 당시 판정이다.
이번 모의 구현을 희철의 새 독립 인수나 실제 실행 승인으로 소급하지 않는다. 2A-03만 기존 PASS_SCOPED, 2A-06/12자원 인수는 BLOCKED다.

| 요구사항·원문 | 구현 위치·자동 분기 | 실제 실행 Evidence / 남은 공백 |
| --- | --- | --- |
| 현재 요청: 실제 AWS 없이 연결 구현 | collector validate_request/build_reader/collect_live, disabled request template, CI | [신규40](tests.log), full469, Stubber·fake credentials. AWS API0/업로드0/변경0/삭제0/Slack0 |
| QA1: 실제 Collector·명시 identity | exact Osaka TLS endpoint·no default chain/refresh/proxy·1attempt·STS role+RoleId, SDK scope whitelist | factory/Stubber/in-process unit assertions. SDK parsed JSON임을 명시. 실 wire/IAM·STS/Logs 미실행 |
| QA1: 페이지별 저장 후 진행 | Journal INTENT transaction → PAGE encrypted commit → next call, authenticated encrypted Head | beforeintent/page commit 실패, afterpage/FINAL fault 및 subprocess os._exit. 네트워크/서비스실제·물리전원장애 NV |
| QA1: 중단/재개·UNKNOWN 구분 | cached-prefix replay→freshSTS→nextpage, no auto retry with pending intent, TTL/workwindow/limits | 모든5개 페이지 경계 재개·pending·신원변경·시간·상한·손상 시험. 실 token만료/credential만료는 서비스 미시험 |
| 제한된 안전 로컬 보관 | WindowsProtection DPAPI CurrentUser + exact user DACL, Journal path/file/lock guards | nativeWindows2개를 합성 데이터로 실제 OS 실행. BitLocker/backup·관리자/wholeDBrollback·악성호스트 보호 아님 |
| 증거 시각·SHA/완료 재검증 | original core verify beforeFINAL, encrypted seq/previous/head, scope+request byte binding | progressing/backwards clock·tail/cipher tamper·wrongcontext. self SHA는 진위/외부 인수 근거 아님 |
| QA2: 실제 Principal·독립 경로·승인·보관처 | disabled request null, exact RoleId/role checks and reference shape; runbook input gates | actual refs/role/host/backend/Owner 아직 미확정. 문자열 authenticity·서울 비의존성 검증 아님 |
| QA3: 실제 IAM 허용/거부·쓰기/버전·독립 Readback | 기존 Archive TF/실행안 불변, 새 Collector는 S3 권한/호출 없음 | 실행·배포·S3 연결 미실행. DPAPI저널만 업로드해 독립 Archive로 인정하지 않음 |
| QA4: 보존 중 IAM제거/collection변경 통제 | 기존 TF/runbook 경고 + request/context binding | 다른 raw request/collection로 reuse 거부. 실제 운영 변경통제/권한 적용 NV |
| QA5: CW30일 Readback·정확UTC·11/18목표/fallback | 실행안/runbook 그대로 별도 의사결정 | 실제 retention 조회/변경0, 대체 보관처 미식별/승인대기. 12자원7/1/4는 제안만 |
| 4NV/HOLD/false·독립QA 분리 | receipt/failure paths·원래 core+Plan safety | 모든 합성 성공도 NOT_VERIFIED/HOLD. 원격보관/DR/RTO/RPO 미인수 |

함수/클래스별 최종 라인과 실행 소스 SHA는 validation.json에 있다. 외부 서비스 semantics는 runbook의 AWS/Microsoft/SQLite 1차 문서로 확인했다.

## 수정 전 findings·해결

각 발견은 수정 전 사용자 commentary로 보고하고 회귀를 추가했다. 분리 reviewer 지적도 코드/모의·로컬 재현으로 확인했다.

| ID·심각도 | 초기 미커밋 파일·라인·근거 | 재현/영향·수정·회귀 |
| --- | --- | --- |
| F-COL-01 / P2 | collector.py 초기 durable/replay_clock, initial log:213 FINAL_HASH | advancing clock에서 core와INTENT started를 별도측정해 완료 reopen해시불일치. 같은began 공유; 진행clock/모든페이지재개/최종verify PASS |
| F-COL-02 / P2 | journal.py 초기:80–112 rootDACL, :152–162 DBopen | reviewer native:child Everyone읽기허용이어도 root검사성공. lock/DB/rollback 각각 safe-path·hardlink·DACL검사+새childprotected권한; native permissivechild거부 PASS |
| F-COL-03 / P3 | test 파일 초기 sqlite 변조2곳 | withsqlite3가 연결close를 뜻하지 않아 Windows Temp정리2ERROR. closing으로명시종료; 반복suite 정상정리 |
| F-COL-04 / P2 | collector.py SDKReader 초기:62–69 | reviewer injectedfake:직접Reader에서임의시간창/limit10000 dispatch. 정확scope/window/fieldset/limit/mask/name/token강제; 범위우회회귀 전송0 |
| F-COL-05 / P2 | collector.py 수정중finalization 약:234/:274 | reviewer JumpClock:crosspage역전인데FINAL생성. cache시각검사+모든FINAL전 core.verify; noFINAL/재개새호출0 회귀 |
| F-COL-06 / P2 | SDKReader 초기직접call 경계, 코드분석 | Runner밖직접Reader는STS전Logs가능. Reader자체 identity gate 및RoleId확인; 직접call 신원gate회귀 PASS. Runner가live공개entry임은별도명시 |
| F-COL-07 / P2 | boundary initial collector.py:91 | 직접SDK예외의private본문RuntimeError노출1ERROR. 안전LOG_QUERY_FAILED로대체; privatebody비노출회귀 |
| F-COL-08 / P2 | boundary initial Journal.close | db.close예외시lock해제누락1FAIL. finally로핸들해제, close실패회귀 |

최초30개는27PASS/3ERROR, 경계추가40개는38PASS/1ERROR/1FAIL이었다. [초기 로그](initial-tests.redacted.log)와
[경계 초기 로그](boundary-initial-tests.redacted.log)에 유지한다. 개인 절대 경로만 `<repo-or-runtime>`로 치환했으며 원본 로그 SHA를 validation에 기록한다.
최초30개 실행 source3파일 SHA snapshot은 [initial-source-hashes.json](initial-source-hashes.json)에 있다.
그 최초 source전체는 로컬 snapshot으로 보존했으나 Git에는 해시만 게시한다. 수정중 각 reviewer 재현/경계40의 완전한 source snapshot은 별도 게시하지 못했다.
따라서 모든 초기 상태를 Git만으로 그대로 재실행할 수 있다고 주장하지 않는다. 재현조건·초기라인과 최종라인/SHA를 구분한다.

## 실패·보안·수명주기 분석

- 승인 template은 DISABLED/false/null로 거부한다. 승인된request는 scope/hash/role/RoleId/workwindow/refs를 요구한다.
  참조를채웠다는이유로진짜승인/독립경로검증은아니다. 준비Plan false와 별도live opt-in을혼동하지않는다.
- SID전용DPAPI및DACL은 실제Windows합성자료로확인했다. DB/sidecar/lock 모두검사하고 추가파일·링크/재분석지점·hardlink·UNC·비고정drive를거부한다.
  fake protection은 시험전용이며 live entry는 이를선택할수없다. raw low-level Python API는 신뢰된 내부주입경계이지 악성Python호출자 sandbox가아니다.
- SQLite FULL transaction에서INTENT를먼저commit하므로 응답유실/서명·권한실패/저장실패/프로세스사망은 UNKNOWN으로보존한다.
  PAGE완료상태만재생후다음으로진행한다. 자동재시도·토큰제거·상한확대·새창으로바꿔이어붙이기·lock파일삭제는없다.
- DPAPI인증·encryptedHead/seq/hashchain은레코드손상/누락을검출한다. 전체DB의과거본rollback·동일사용자/관리자침해는입증/방지하지않는다.
  process interruption 시험과 하드웨어/전원장애·파일시스템내구성보장은별개다. Windows fixed disk 이외의 live 플랫폼은 failclosed다.
- 로그32호출·원본8MB·20stream·페이지1.2MB·identity8session·저널100record/40MB상한을유지한다.
  두token24h만료보다짧은실행/재개창을적용하되, 실token거부는새collection검토로돌리고자동새토큰발급/재시작하지않는다.
- SDKconnect3/read5는idle/connect제한이며absolutewallclockdeadline아니다. 실제진행중요청강제취소·응답이늦게오는경우는intentHOLD로분리한다.
  최초/재개신원확인은실제계정에서미시험이며fakeSTS/RoleId회귀로만검증했다.
- 캐시의잘못된페이지/시각/요청/해시는새STS/Logs전에거부한다. 완료재개는새신원확인이라고주장하지않는다.
  정상pagination/같은해시도원본진위·로그전체성/지연유입없음·Slack수신·DR복구성공은아니다.
- 원본은publicentry의in-memory archive반환에만존재한다. 출력/평문export·Git/Slack게시·S3upload코드는없다.
  DPAPI보관본은사용자/장비종속이므로원격독립QA Archive를대체하지않는다. 별도Writer와원격암호화/버전읽기/보존인수는남아있다.
- 테스트가생성한로컬합성임시파일만정리했다. 실제12자원정리/Secret·Webhook/retention·권한변경은없다.

## 실행·Mock·실환경·skip 구분

[신규40개](tests.log)와 [전체469개](runtime-all.log)는 Windows Python3.12에서 failure/error/skip0으로 실행했다.
그중native2개는합성자료의DPAPI/DACL을실제로OS에호출한것이며나머지는Fake/Stubber·in-process/subprocess시험이다.
AWS/Slack/실네트워크/원격보관/E2E시험은0회다. SDK실제wire응답/권한효과/비서울경로·retention은미검증이다.
전체suite의가격JSON출력은기존합성fixture 결과이며이번실비용조회가아니다.

UbuntuCI의전체469에는Windows native2개가명시적skip이다. 별도WindowsCI는신규40개와native2개를실행한다.
공통138·예제4·기존TF Mock6+8+42·패키징/readiness·기존합성CLI는새HEAD CI에서후속확인한다.
code불변의parentCI를신규결과로소급하지않는다. 실행환경·원본로그·tested SHA를PR본문새CI링크와연결한다.

분리 reviewer `/root/review_archive_collector`는개인audit·최신Jira11218/Confluencefooter·parentinventory를직접확인했다.
초기코드에서ACL·SDKscope·globalclock문제를독립재현했고최종40개를독립실행했다(native2포함,0fail/skip).
최종전체469는제출로그검토이며독립재실행했다고표시하지않는다. 신규문서/proposal/CI도직접검토했다.
누적parent심층검토는선행audit의존이다. 희철의독립QA인수를대신하지않는다.

재현은 [Collector runbook](../../operations/aws-dr-cloudwatch-collector.md)의pin설치/신규40명령과
`python -m unittest discover -s scripts/tests -p test_*.py -v`다. 개인로컬helpers는audit용hash/scan수집기이며제품/테스트실행의필수의존이아니다.
inventory는base부터변경path목록의bytes/SHA를계산해validation목록과대조한다(자기자신제외).

판정범위는 **새Collector/암호화저널/재개코드·준비문서·오프라인/로컬OS검증·기존Draft증분반영**이다.
실환경실행준비인수/Principal·보관처·승인·새QA·실제AWS/IAM/S3/retention·독립Readback은미완료다.
4NV/HOLD/Draft를유지하며audit는배포/실행/merge권한을부여하지않는다.
