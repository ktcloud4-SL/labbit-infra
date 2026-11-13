# 반자동 복구 모형 · pre-merge audit

2026-11-13 KST / LBT-60. 사용자 요청: 별도 브랜치에서 승인·중단·재개를 모의 구현·시험,
기존4NOT_VERIFIED/HOLD 유지, 실제AWS·Slack0. 개인 PRE_MERGE_AUDIT.md 전체와 CONTRIBUTING.md를 읽고 적용했다.
branch `codex/feat/LBT-60-recovery-approval-simulation`, base/current main `eab14c79b7b8fbc63f3c19831eafde4e78c61dc4`.
PR56의 `e9b7642`에서 파생하지 않았다. 기존 브랜치·미검증 판정·Archive 코드는 변경하지 않았다.
HEAD는 이 검토 기록을 포함하는 로컬 commit으로 연결한다. 원격push·새PR·merge·실배포·메시지 전송은 이번 범위에 없다.

## 전체 diff·SSOT

[validation](validation.json)은 전체 staged/unstaged/untracked diff의 파일별 목적·byte/SHA·최종 테스트 소스·정의 라인을 기록한다.
신규Simulator·리허설driver·테스트·합성Plan·runbook·이audit/Evidence, CI/attribute만 변경한다.
기존 Lambda 사전점검·판정계약·기존ASL의 모든 tracked bytes를 base와 대조한다.
HTTP/OpenAPI·Realtime·Connector·DB schema·runtime/backend 제품코드는 호출/변경하지 않는다.
대신 D-24의 Reconciliation 전 Mutation 금지와 LBT60 전환 순서를 모형의 조건 이름/후속범위에 반영한다.
실제 app/DB 계약 통합 검증이나 Failover/Failback 완료로 간주하지 않는다.

최신 원문 직접 조회: Jira LBT-60 updated `2026-11-13T12:29:24.091+0900`, AC·댓글11221/11222;
Confluence60850179(공통 검증계약), 60260353(복구 실행기 제안), D-24 6815749(운영 결정)을 읽었다.
11222는 PR56 Writer/Reader **Source/CI PASS_SCOPED**이고 독립 실재실행·실환경 인수가 아니다.
2A06 BLOCKED·4NV/HOLD와 실제 승인/Principal/보관처/비용 미확정은 유지한다.
제안 문서의 SFN/SSM 채택·승인 TTL·담당 분담을 확정 운영정책으로 취급하지 않는다.

| 요구사항·원문 | 구현 경계 | 자동/모의 검증 | 실제 Evidence·잔여 |
| --- | --- | --- | --- |
| 사용자: 별도브랜치·AWS/Slack없이모의·4NV/HOLD | Simulator.validate_plan/_report, 고정synthetic account/target, noSDK/APIadapter | realtarget/executeTRUE/동적command거부, all5steps·7caseHOLD | 실제AWS/Slack0. 결과는 모형뿐 |
| [60260353](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60260353): RUN/대상/계획/승인만료·반려·중단 | perstepchallenge=RUN/planSHA/targetSHA/generation/nonce/TTL, commandCAS/idempotence | 승인전advance차단·반려terminal·crossRUN/oldapproval/staleRev·만료boundary·재승인 | SIM_OPERATOR는 인증된사용자가아님. 실제UI/IdP/권한/callback미구현 |
| 같은제안: 명령성공≠검증성공·실패시HOLD | _simulate command/verification/condition분리, _applyRESULT | COMMAND_ONLY/FAIL/NV에서HOLD·단계정체·승인으로우회불가 | 실제Fencing/SingleWriter/Health 미확인 |
| 같은제안: 중복/부분성공/재시작·기록·재조회 | SQLiteFULL INTENT→fake→RESULT, 고정Plan·hashchain, phase별resume | duplicatecommand·동시승인·diskcommit실패·subprocess강제종료·semanticreplay | 실제mutation재조회/해소경로없음. UNKNOWN은cancel만허용, 복구재실행없음 |
| [LBT60 AC](https://samsunglions.atlassian.net/browse/LBT-60): 전체writerfreeze→DB→app→health→traffic | FENCING조건 API/Claim/Dispatch/Worker/Job/session/restart/acceptedUNKNOWN, fiveSTEPlist | 순서/각새승인·plan/target/time반환검사 | 실제전체writer배제/DB/session/traffic미검증 |
| [D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749): Reconciliation전Mutation재실행금지 | traffic후에도syntheticMutationFreeze, deferred필드 | complete시에도HOLD/false와deferred확인 | ProviderReconciliation/업무재개/Failback재보호/공식RTO/RPO후속 |
| [60850179](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179)/[11222](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11222): 기존검증판정/실인수분리 | 기존Lambda/ASL/contract불변, 새schemaSIMULATION_ONLY | 기존전체회귀·contract138/예제4, unchangedbyte검사 | 기존READY_FOR_HUMAN_REVIEW도GO아님. 새모형과실사전점검미연계 |

## 수정 전 findings·재검증

초기 소스 snapshot3개와 첫31tests/ERROR3 로그, 두번째 소스2개와 최초 전체회귀 환경실패를 보존한다.
모든 finding은 수정 전 사용자에게 위치·위험·재현·영향·회귀 방향을 보고했다.

| ID·심각도 | 검토한revision·위치·재현 | 수정·회귀 |
| --- | --- | --- |
| F-RS-01 / P3 | initialsource Simulator:161,169–177; show→EXPIRED인데resume→RESUME_STATE거부 | expiredview도새generation/challenge발급, TTL정확boundary/재승인시험. reviewer독립재현 |
| F-RS-02 / P3 | initialtest:215/219; sqlitecontextmanager가connection닫지않아Windows임시파일정리2ERROR | fixtureclosing+commit, hash/semantic변조거부와cleanup검증. 제품보관소삭제실패로과장하지않음 |
| F-RS-03 / P3 | secondsource Simulator:177; UNKNOWN후전체TTL만료시사유가SIM_RUN_EXPIRED로덮임 | UNKNOWN/knownFAIL HOLD사유보존, 두outcome만료회귀. 모의재현 |
| F-RS-04 / P3 | secondsource Simulator:192–194; PRAGMA실패mock에서close호출0 | setup예외시close, 실제외부DB아닌Mock접속자원수명시험 |
| F-RS-D01 / P3 | 최초runbook재현절, rehearsal:59; freshclone `.local`없으면FileNotFoundError | 문서·CI의명시부모폴더생성추가. reviewer독립subprocess재현. runtime source변경없음 |
| F-RS-ENV01 / 검증환경 | SDK복사완료전전체회귀시작, botocore.vendored등import실패6(265discovered) | 복사완료·pinimport확인후전체다시실행. 초기로그보존. 제품코드나테스트skip으로우회하지않음 |

초기35개이전31개실패는 최종로그로 덮지 않는다. 잘못된 상대경로로 예제검증 인터프리터가 시작되지 않은
명령도 있었으며, 절대경로로 다시 실행한 실제 예제4개 성공과 구분한다.
검토file/line은 initial/second source snapshot과 validation의최종정의라인으로추적한다.

## 실패·보안·수명주기 검토

- 입력: exactschema/타입/size·duplicateJSON/nonfinite거부·합성target고정·실행false·해시·canonical bytes.
  Plan변경·실target·SDK/command입력은허용하지않음. SHA자체가운영승인/원본서명인것은아님.
- 상태: 승인/거절·기한·stop/resume·cancelterminal·종료replay·세대와phase를재검증.
  오래된승인중복이STOP을되돌리지않고, 실패/HOLD는승인으로우회할수없음.
- 실패·재시작: INTENT선commit, RESULTcommit실패/child종료/응답유실은UNKNOWN보존·다음단계금지.
  knownRESULT후재개는다음미실행단계새승인. 실제AWS상태재조회/불명결과해소는구현하지않아자동재시도없음.
- 동시성: BEGINIMMEDIATE·expectedrevision으로한승인승자. INTENTcommit후다른connectioncancel이면원래ownership상실.
  reviewer가이race를별도ad-hoc모의재현했다. RESULT transaction중엔즉시강제취소불가·단계경계중단이며실mutationrollback아님.
- 수명: 기존RUN파일O_EXCL보존, overwrite없음. setupconnection/transaction/failure자원종료. temp디렉터리는합성fixture만사용.
  파일/명령상한128events/2MB/16KB. host공격·동일사용자rewrite/전체rollback·물리전원장애는보장하지않음.
- 민감정보: syntheticPlan/actor/관측만평문, rawprovidererror/credential/token없음. SDK/HTTP/Secret/Slack경로없음.
  CLI모든실패도HOLD. 제한저널암호화·운영승인인증·원격보관은기존후속Gate이며이모형을실로그저장소로사용하지않음.
- 공유범위: 기존Lambda/ASL/실Runbook/계약불변. CI는기존testtrigger확장+새Windowsstdlibtest와합성리허설만추가.
  운영IAM·TF·패키징/배포설정은변경없음. 비용청구·서비스중단·리소스cleanup효과없음.

## 실행·검토·판정

Windows Python3.12.14, 신규35개와전체357개 PASS·error/failure/skip0, 별도contract138/예제4 PASS다.
35개는357개의부분집합으로합산하지않는다. 이브랜치는main기반이므로PR56의504개와다른suite다.
신규35개는 `-S` 표준라이브러리만으로 실행했다. subprocess는실제로로컬child를종료했고AWS는아니다.
[신규로그](tests.log), [전체회귀](runtime-all.log), [공통계약](contract-tests.log), [예제4](examples.log),
[7개리허설](rehearsal.json)과원본/게시SHA를validation에연결한다. 리허설시각은고정합성으로RTO실측이아니다.
최초전체실행환경실패와최종실행을구분하며pass건수·error·skip은원본log와일치해야한다.
기존가격JSON은전체suite의합성fixture출력이지실AWS조회/단가재조사가아니다.
CI설정은정적검사만이며새브랜치를push/PR하지않았으므로새Linux/Windows원격CI는미실행이다.
기존TF코드불변·새단계는SDK없음이므로실TF/provider/AWS시험은해당없음이다.

분리 reviewer `/root/review_recovery_simulation`은코드·SSOT·failure/restart/race·producer/consumer·문서·CI를검토했다.
33개와최종35개를직접독립실행해PASS/skip0을확인했다. 전체회귀는원본로그검토이지독립전체재실행은아니다.
최종inventory17+self=18·testedsource4개·초기snapshot5/5·로그5개·불변phase1 43개를독립대조했다.
리허설7개의49개보고서도Plan연결·기대상태·HOLD/4NV일치를확인했다. 이후수정은최종검토메타데이터뿐이다.
ignoreddependency는pin요구사항으로재현가능하고
audithelper는hash/게시용도이며제품실행에필수미추적코드는없다.

최종판정은 **오프라인모의증분 구현·로컬검토완료**다. 요구사항·전체diff·회귀·독립검토closure를충족했다.
원격CI는미실행이므로향후DraftPR게시시실제결과를별도로확인한다. 로컬commit까지만진행한다.
실인증승인·실작업adapter/SFN연계·독립Fencing·조회재개/Reconciliation·실보관·실DR/Failback은미구현/미검증이다.
기존4NOT_VERIFIED·전체HOLD를유지하며제품DR완료나실행/게시승인을부여하지않는다.
