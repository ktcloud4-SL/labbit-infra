# 전체 복구 모형 v2 — pre-merge audit

2026-11-18 KST / LBT-60. 사용자 요청: 기존 3단계 브랜치에서 전체 복구·실패 처리 연결 및 모의 시험.
개인 PRE_MERGE_AUDIT.md 전체와 저장소 CONTRIBUTING.md를 읽었다. 하위 AGENTS/TESTING은 없다.
실제 AWS·Slack 금지, 4개 NOT_VERIFIED·HOLD 보존, Stage2 PR #56 변경 없음이 이번 권한 경계다.

## 버전·전체 변경 범위

- branch: `codex/feat/LBT-60-recovery-approval-simulation` / 기존 Draft PR #57.
- 시작 HEAD: `d6cbb620e385f65dddf811c4d47f4e9e2f6018ca`.
- PR base/merge-base: `eab14c79b7b8fbc63f3c19831eafde4e78c61dc4`.
- fetch로 확인한 latest main: `2f34902b2c805bd39429ff0e49fd8f725a4f83f5`.
  base 이후 main 변경은 Seoul/Terraform 배포 영역이며 이번 simulator/공유 판정/CI 경로와 겹치지 않는다.
- 신규 미커밋 소스·전체 PR 파일·tracked/unstaged/untracked는 [validation](validation.json)에 byte/SHA와 목적을 기록한다.
  ignored `.local`의 SDK/시험 의존성은 기존 pinned requirements로 재현하고 제품 실행에는 필요 없다.
- 기존 11/13 PR 전체 18개 파일도 검토 대상으로 포함했다. 그날 manifest inventory 17개는
  **당시 HEAD의 Git blob**과 전부 일치한다. 과거 소스/시험/CI 결과를 이번 소스의 검증으로 대체하지 않는다.
  역사 audit의 deferred 범위는 v1 설명이며 이번 v2 제안 모형과 분리한다.

신규 model·v2 simulator 연결·full test·rehearsal·Plan·Runbook·CI/attributes·이 패킷을 검토했다.
기존 v1 Plan/시험 및 11/13 Evidence는 보존한다. 전체 inventory와 정의 라인은 validation이 열거한다.
기존 Lambda/ASL·공통 판정·SDK 패키징·Terraform·State·IAM·제품 코드 변경은 없다.
PR base와 현재의 해당 경계 bytes를 대조하며, CI는 읽기 권한·오프라인 명령만 유지한다.
최종 LF 소스/Plan 해시를 시험 직전에 고정하고 재검증했다. 초기 CRLF 소스와 중간본도 별도 식별한다.

## 최신 SSOT 추적성

이번 턴에 Jira LBT-59/60 본문·최신 관련 댓글과 Confluence63275012 **v13**을 직접 읽었다.
LBT-60 최신 #11240은 Stage2 기존 Evidence의 범위 한정 인수이며 전체 운영 인수는 미확정이다.
LBT-59 #11239는 Worker 포함 B안 기술 권고이며 PM·Backend·GitOps 범위/비용/실행창 승인은 PENDING이다.
이를 실제 제어 API·epoch 계약이나 운영 승인으로 바꾸지 않는다.

| 요구사항·원문 | 구현 파일/경계 | 자동 테스트·실제 실행 | 실환경 Evidence·공백 |
| --- | --- | --- | --- |
| 사용자: 3단계·모의 전용·4NV/HOLD | simulator validate_plan/_report, model 고정 synthetic 상태 | v1 보안 입력·전체 22단계·전 보고서 real_operations/slack_sends=0 확인 | 외부 호출 없음. 실 DR 승인/복구 미검증 |
| [LBT-60 AC](https://samsunglions.atlassian.net/browse/LBT-60): 전체 Writer 격리→DB→앱→건강점검→트래픽 | model SPECS의 PRECHECK/FENCING/DB_PROMOTION/앱/검증/트래픽 | full_roundtrip, model_rejects_stale_writer, 매 단계 새 승인과 RECHECK | 실제 Fencing/DB 승격/HTTP/Single Writer 미검증 |
| [LBT-59 #11239](https://samsunglions.atlassian.net/browse/LBT-59?focusedCommentId=11239): Worker 대기·신규 접수 차단, UNKNOWN 정산 후 활성화 | model WORK_RECONCILIATION→WORKER_ACTIVATION→FUNCTIONAL_VERIFICATION→MUTATION_REOPEN | 정산 미확인/타 리전 provider 활성 시 점검 실패, Worker COMMAND_ONLY HOLD | 실제 Backend pause/admission·Connector/provider 조정 미구현. 승인 전 제안 |
| 같은 권고: Failback·역복제·재보호 | model FAILBACK_PRECHECK부터 FINAL_VERIFICATION까지 별도 승인 12단계 | 정상 왕복, failback_reject, partial_failback_failure, failback crash | 실제 역복제/ACK·데이터/작업 완료/재보호 미검증 |
| [공통 계약](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179), 기존 승인 모형: 명령≠검증·실패 HOLD | simulator _recheck/_apply/_validate_observation, generation/Plan/Target/시각/hash | 22×5 작업 실패, 22×4 사전점검 실패, command-only·변조·중복·순서 누락 | 사전점검 Finalize와 실제 연계하지 않음. fixture 기대값을 실제 상태 검증으로 확대하지 않음 |
| 사용자: 중단·재개/실패 처리 | STOP/EXPIRE/RESUME, 새 challenge와 작업 직전 RECHECK | stop/resume·만료 boundary·현재 점검 실패 시 과거 PASS 사용 금지 | 실제 인간 인증·승인 UI/callback·실 실행 lock 미구현 |
| LBT-60 안전 중단·증거 수집 | SQLite RECHECK+INTENT 원자 저장, RESULT 별도 저장, unresolved_intent | disk 실패·실제 로컬 child 종료·동시 CANCEL·idempotency·semantic replay | UNKNOWN 자동 재시도/해소/보상 없음. 외부 상태 재조회 및 수동 정산 후 새 실행은 후속 |
| [현재 Gate v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/63275012): 기존 FAIL/4NV/HOLD | 기존 사전점검 bytes 보존, 모든 모형 출력 HOLD/false | 기존 회귀·contract138·예제4, 보고서 gate 검사 | ReplicaLag FAIL을 입력/해제/재판정하지 않음. 공식 RTO/RPO 미측정 |

HTTP OpenAPI·Connector·Realtime·DB migration·runtime/backend 계약은 변경/호출/입력으로 소비하지 않는다.
실제 제품 API 이름과 제어 경로를 새로 정의하지 않고 LBT59/60의 제안 조건 이름만 고정 합성 모형에 반영한다.
그 계약들의 구현 적합성/실환경 안전성을 이번 독립 로컬 모형의 검증으로 대신할 수 없다.

## 수정 전 findings 및 해결

| ID·심각도 | 초기 소스 위치·재현·영향 | 해결·회귀 |
| --- | --- | --- |
| F-S3-01 / P2 (모형 경계) | initial simulator:136에서 RESULT replay가 _simulate 호출. 중복 요청 hook 30회≠1회. 실제 외부 호출은 없음 | pure _fixture_observation으로 분리. same_command/show/completed 재생은 실행 hook 0회·단일 실행 총1회 |
| F-S3-02 / P3 | initial simulator:325→141, 정상22단계 후 advance가 종료 거부 대신 IndexError | phase 선검사. 완료/실패/HOLD 후 advance를 명시 Blocked로 거부 |
| F-S3-03 / P2 (결과 표시) | initial simulator:232, UNKNOWN 후 CANCEL에서 certainty가 UNKNOWN에서 마지막 상태로 바뀜. 실제 결과 해소 없음 | unresolved_intent를 별도 보존, cancel 후에도 manual_reconciliation_required=true/UNKNOWN. 전22단계 timeout·unknown 및 동시cancel 회귀 |
| F-S3-CI-01 / P2 (검증 누락) | 초기 CI:43와 Runbook:64의 *simulation* 패턴이 v1 *simulator* 파일 제외 | 공통 test_dr_recovery*.py로 수정, 두 모듈 총53 실행. Windows timeout은 추가198개 FULL fsync 시나리오를 고려해10분 |

F-S3-01/02/03은 수정 전에 사용자에게 위치·재현·영향·회귀 방향을 보고했다.
CI 패턴은 구현 중 스스로 확인해 수정했고 독립 reviewer도 같은 누락을 확인했다. 해당 보고는 수정 후 이루어진 절차 한계가 있다.
초기 소스 3개 원본을 SHA 검증 후 base64 보존한다. 초기13 tests의 failure194/error1은
각각194개 별도 결함이 아니라 주로 replay hook 경계 1개가 실패 matrix에 반복 노출된 결과다.
초기 취소 표시 문제는 보존된 초기 소스를 다시 실행해 JSON으로 재현했다.
중간49개 PASS와 최종53개 PASS를 구분하고, 초기 실패 로그를 최종 로그로 덮어쓰지 않았다.

## 실패·보안·수명주기 검토

- 입력: v1/v2 exact schema, synthetic account/target·고정 순서, 두 fixture allowlist·TTL/hash/canonical bytes.
  운영 실행 true·동적 command/단계 목록·실계정 입력은 거부한다. 실제 승인/Secret/DB 응답은 입력하지 않는다.
- 승인: RUN/Plan/Target/단계/generation/nonce/TTL에 바인딩. 단계마다 새 승인, stop/expire/resume 후 이전 승인 무효.
  RUN TTL 연장·반려/취소/종료 재활성화 없음. SIM_OPERATOR label은 인증/권한 증거가 아니다.
- 재점검: 승인 후 현재 generation/모의 상태/관측 시각의 RECHECK. 실패/조회불명 모형은 INTENT도 만들지 않고 HOLD.
  성공 RECHECK와 INTENT는 동일 transaction에 저장한다. 이 사이 저장 실패는 둘 다 rollback되어 실행0이다.
- 결과/실패: 명령 성공만으로 진행하지 않음. 알려진 FAIL/NV는 그 단계 HOLD, UNKNOWN/TIMEOUT/RESULT 저장 유실은
  미해결 INTENT. 다음 단계·blind retry·resume·자동 보상·자동 Failback 없음. CANCEL은 bookkeeping만 수행한다.
- 재시작: INTENT 선commit→모의 작업→RESULT 별도 commit. 실제 로컬 child를 강제 종료해 재실행 차단 확인.
  RESULT 저장 완료 후엔 다음 미실행 단계에서 새 승인. 저널 재생은 pure 검증이며 실행 hook을 부르지 않는다.
- 순서/외부 정합성: Writer=NONE 단계와 역복제/정산/재보호를 명시한다. 타 Writer의 admission/Worker/provider는
  동시에 활성화할 수 없도록 모형 invariant를 검사한다. 이는 실제 AWS/DB/NetworkPolicy 단일 Writer 증거가 아니다.
  Failback 후반 실패에서 서울/오사카를 임의로 다시 활성화하거나 traffic을 되돌리지 않는다.
- 동시성: local SQLite write lock·revision CAS·command fingerprint. INTENT와 RESULT 사이 CANCEL 선점은
  ownership 상실로 실행을 차단한다. 실행 중 강제 취소는 아니며 실제 글로벌 DR lock/세션 fencing이 아니다.
- 수명: 합성 journal O_EXCL/overwrite 금지, transaction/connection/임시폴더 종료. 기존/공유 클라우드 자원 cleanup 없음.
  128events/2MB/16KB 상한이며 과도한 stop/resume는 상한에서 거부될 수 있다. 정상 왕복은89events다.
  immutable/objectlock·host 공격·전체 저널 재작성/rollback·전원 장애 내구성은 보장하지 않는다.
- 보안/민감정보: stdlib만 사용하고 SDK/HTTP/shell/live adapter 없음. 평문 합성 journal·합성 보고서만 기록.
  전체 diff credential 패턴 검사. 실제 raw provider error·비밀번호·Webhook·승인 token·State를 보관하지 않는다.
- 운영 설정: SFN/Lambda/SSM/IAM/TF/Argo/제품 API·DB schema 변경 없음. 원격 저장·슬랙·실 RTO/RPO는 별도 Gate다.

## 실행 기록과 독립 검토

최종 로그·소스 해시·실행 시간·count/skip/결과는 validation에 고정한다. 복구53개와 별도 기존322개는
서로 겹치지 않는 suite이며 합계375개 runtime을 로컬 실행했다. 공통 판정138개와 예제4쌍은 별도다.
추가 matrix는 작업22×5=110 및 사전점검22×4=88의198 subcase이며 unittest 메서드 수에 더해 별도 tests 수로 부풀리지 않는다.
복구 테스트·리허설은 Python3.12 stdlib `-S`; 기존 회귀는 pinned boto3/botocore Fake/Stubber·YAML/jsonschema fixture다.
이전 가격 시험 출력은 합성 fixture 계산이며 실제 AWS 과금 조회/가격 확인이 아니다.
Mock/Fake만 검증한 API/제품 동작과 실제 SQLite transaction·동시 요청·로컬 subprocess 종료를 구분한다.
외부 AWS/Slack·실제 Failover/Failback·Browser E2E는 미실행(사용자 금지). skip은 없다.
Terraform 코드 무변경이므로 새 Terraform/provider 실행은 해당 없음. 원격 Linux/Windows CI는 미실행이다.

독립 reviewer `/root/review_activation_impact`가 전체 PR·현재 diff·SSOT·producer/consumer 경계와 실패/수명주기를 검토했다.
중간49개를 독립 실행해 PASS/skip0, 최종 LF 소스의 추가4개를 별도 실행해 PASS/skip0을 확인했다.
최종53개 전부의 독립 재실행은 아니며, 나머지 정규화는 줄바꿈만 다르고 runtime 의미는 동일함을 확인한다.
최종 부모53·기존322·contract138/예제4 로그 및 패킷 metadata를 대조한다. 후속 closure 내용은 validation에 기록한다.

## 판정·잔여 범위

판정은 **전체 복구의 오프라인 제안 모형 구현·로컬 검증 범위**에 한정한다. 원격 push·PR 갱신·merge는 수행하지 않는다.
이번 diff는 기존 Draft PR #57 브랜치에 로컬 보관하며, Stage2 PR #56은 변경하지 않았다.
실제 업무 차단·Worker pause/epoch·Provider/Connector 정산·Fencing/DB 전환·DNS/Failback·재보호·실제 승인 신원·
전역 잠금·불명 결과 live 재조회/해소·실환경 시험과 PM/담당자 승인은 여전히 후속이다.
실제 코드 연결 전 이 조건들의 구현 계약과 실제 상태 판정 Evidence를 합의해야 한다.
기존 ReplicaLag FAIL·네 가지 NOT_VERIFIED·execution_gate=HOLD·recovery_authorized=false를 유지한다.
