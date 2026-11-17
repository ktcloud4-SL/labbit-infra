# LBT-60 사전점검 알림 구성·모의 검증 Audit

## 기준과 전체 범위

사용자는 실제 AWS 조회·Slack 전송을 제외한 구성 구현·모의 테스트와 기존 Draft #51 반영을 요청했다.
검토일 2026-11-10, Windows/Python3.12.14/Terraform1.15.8/provider5.100.0.
저장소 ktcloud4-SL/labbit-infra, branch codex/feat/LBT-60-dr-precheck-executor.
base f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd, 시작 HEAD c04425567f0eed33cb98dc3eaebd4e7d84d5c95e.
최신 main40f37253f449b8ec728793d37aae1ad9d1df1c44의 Seoul 관측 Secret5개는 비중첩이며 rebase/merge하지 않았다.
base→HEAD 전체와 index/worktree/untracked를 검토했다. 각 파일 목적·바이트 해시는 validation inventory에 기록한다.
기존 누적85개와 새 runtime/TF/config/운영문서/CLI/test6개, 새 audit/validation2개가 범위다.
누적 계약·판정기·collector/Adapter·FileStore/S3·ASL·readiness·CI·package·권한·fixture·역사 Evidence를 포함하며 제외 파일은 없다.

사용자 PRE_MERGE_AUDIT와 CONTRIBUTING을 직접 읽었다. scoped AGENTS/TESTING은 없다.
Confluence60850179 **v10(2026-11-10T08:25:50.857Z)**, D-24/6815749v13, Jira LBT-60 본문/AC/댓글11179
(updated2026-11-10T16:02:28.530+0900)을 직접 확인했다. v10은 기존 c044 오프라인 통합 인계를 갱신했고 운영 GO는 여전히 금지한다.
이 저장소에 HTTP/Connector/Realtime·DB migrations·runtime·backend owning SSOT 경로는 없다.
이번 변경은 사전점검 메타데이터·알림·선택적 종료 이벤트만 다루므로 그 앱 계약/DB schema에는 영향이 없다.
기존 main의 Seoul Alertmanager/Secret/Pod Identity는 별도 경로다. 현재 변경이 그 장애 탐지·Slack 실수신을 검증했다고 주장하지 않는다.

## 요구사항 추적성

| 요구사항/AC | 원문·버전 | 구현·위치 | 실제 실행·자동 검증 | 실환경 Evidence·판정 |
| --- | --- | --- | --- | --- |
| 실제 AWS/Slack 없이 구성·mock | 사용자 요청 | notifications.py:17,99; configexample; dr_notifications_mock.py:13 | 알림16: DISABLED/no claim, MOCK_ONLY 필수, 실제 transport/URL 거부, CLI subprocess | 코드/모의 범위 충족. 실제 송신 consumer/Secret/HTTP는 후속 |
| 시작/완료/실패/미검증/실행오류 구분 | 사용자 요청/계약v10 §1,15 | workflow.py:89,274; notifications.py:30,79 | scenario별 STARTED/REVIEW_READY/FAIL/NOT_VERIFIED/EXECUTION_ERROR·route·보고서 ref/hash | 인프라 장애 감지·알림 승인 연계는 미구현/미검증 |
| PASS도 HOLD, 정상 Process와 DR GO 구분 | 계약v10 §15/D24v13 | 결과·notice·plain_text 메시지 HOLD/false/false | 기존 all-pass 제한ASL와 새 알림 모든분기, SIMULATION표시 | 실제 전환 없음. LBT60 전체 완료 아님 |
| Evidence·비밀 비노출/보존 | 계약v10 §3,12–14 | record_report 저장 후 try_enqueue; allowlist payload | raw ref/오류/멘션 비노출, ENQUEUE_FAILED여도 reporthash 보존 | S3 보존/서명/접근성·서울 장애 독립성 미검증 |
| 중복·응답 유실·재시작 | 계약v10 §4/사용자 구현 범위 | semantic notice ID·create-only UUID claim·result | duplicate finalize 첫 포인터, 결과변화 새ID, FileStore 동시2consumer, FakeS3 IfNoneMatch, crash/결과저장실패 no resend | MOCK만 검증. exactly-once/at-least-once 보장 없음 |
| 429/timeout/거부/불명 처리 | Slack 공식 webhook/rate 문서 | dispatch:99 | 200ok MOCK_ACCEPTED/429 RATE_LIMITED/4xx REJECTED/5xx·timeout UNKNOWN, 비밀 비노출, 자동재시도0 | 실제 Slack 오류·속도제한 수신 미검증 |
| Catch 밖 종료 관측 구성 | AWS StepFunctions EventBridge 문서 | terminal_event:146, handler:51, notifications.tf | 3종 terminal·실제 시작입력·owner/account/region/ARN mismatch 거부; TF4 중 opt-in과default-off | 선택적 계획만. EventBridge best-effort/input누락/Begin이전 실패 보장 없음 |
| 기존 Target/Replica/Delivery/RUN/TTL 유지 | 계약v10 §2,11–15 | 기존 collector/Adapter/contract/finalize 전체 | 전체 repository236·판정138·예제4·readiness21 포함. collector/Adapter/contract의 기존 바이트 불변은 inventory로 확인; 변경된 workflow/handler/package는 현소스로 재검증 | 실 AWS/Argo/K8s·ACTIVE Pod/digest/mount 검증은 후속 |
| LBT60 Freeze/Fencing/작업Reconciliation/SingleWriter | LBT60 본문/D24 | 실제 mutation 연결 없음 | no-mutation 기존 회귀 유지 | 실제 격리·기수락작업 통제 미구현/미검증 |
| LBT60 DB→Compute→Health→Traffic·API/WSS/Connector | LBT60 AC1/2 | 복구 단계 제외 | 실제 DR 시험 없음 | 미충족·후속 |
| LBT60 RTO/RPO·Failback/재보호·비용/정리 | LBT60 AC3/4/5 | 실제 AWS 자원 생성 없음 | TF mock teardown만, 알림 보관/요청 비용 추후측정 명시 | 공식RTO NOT MEASURED, 시간형RPO NOT VERIFIED. 비용실측/운영cleanup 미검증 |

## 수정 전 finding과 회귀

| ID·심각도 | 수정 전 revision/위치·재현 | 영향·근거 | 수정·검증 |
| --- | --- | --- | --- |
| N1/P2 | c044+초기 uncommitted notifications.py:161–163. EventBridge detail.input=json.dumps(실제state machine 시작request)를 사용하면 INVALID_RUN_HANDLE | Lambda의 request wrapper는 ASL BeginRun Parameters에서만 생김. 실제 FAILED/TIMED_OUT/ABORTED의 RUN을 못 찾음. 독립 reviewer 직접 재현 | 사용자에게 수정 전 보고. 최상위 run_id 추출로 수정. 실제 시작 입력을 사용하는 세 종료상태/owner mismatch 회귀 PASS |

초기 알림13/전체233 PASS는 잘못된 wrapper fixture를 포함해 N1을 놓쳤다. 최종 검증으로 사용하지 않는다.
N1 수정 후 알림13 PASS, 결과 저장 실패·FakeS3·mock CLI3건 추가 후 알림16 및 전체236 PASS.
추가 confirmed finding은 검토한 범위에서 없다. 확정 결함과 운영 미검증·후속 범위를 구분했다.

## 실패·보안·수명주기

- 요청 대상/실행 owner는 기존 manifest 검증을 유지한다. terminal은 Osaka 계정·machine/execution ARN·RUN owner를 대조한다.
  source 문자열만으로 실제 AWS 관측이나 이벤트 진위를 입증하지 않는다. Invoke IAM과 정확한 EventBridge 권한은 선언·mock 범위다.
- Slack 텍스트는 고정 문구와 검증된 RUN/enum만 포함한다. 원본 query/event/output/Cause/URL·보고서 URI를 message에 복사하지 않는다.
  JSON 설정은 DISABLED/MOCK_ONLY와 제한된 Osaka secret 이름만 허용하며 실제 webhook/Secret 조회/송신 함수는 없다.
- outbox는 보고서와 별도 immutable 객체다. enqueue 실패는 ENQUEUE_FAILED로 노출하며 기존 Evidence 판정을 바꾸지 않는다.
  SUCCEEDED+ENQUEUE_FAILED를 terminal fallback이 복구하지 않는다. 현재 독립 consumer·DLQ·전송 누락 alarm은 후속이다.
- 같은 RUN/owner/kind/check status/terminal status는 첫 pointer를 유지한다. reason-only 변경은 새 알림이 아니며 모든 report가 상세 감사기록이다.
  create-only UUID claim 후 crash/응답유실/결과 저장 실패면 UNKNOWN/no auto resend. 전달 누락을 감수하며 exactly-once를 주장하지 않는다.
  429 Retry-After는 유효한 정수만 기록한다. 실제 rate limiter/자동재시도·운영 재처리는 아직 없다.
- EventBridge는 best effort/순서 역전 가능, manifest 전 실패·input 누락/축약은 검증 불가다. 과거 terminal은 현재 실행/DR 상태를 바꾸지 않는다.
  선택적 rule 재시도는 outbox event 재처리이며 Slack 재전송과 무관하다. default false로 배포하지 않았다.
- 선택적 monitor 역할은 Evidence prefix read/write·logs·필요시 기존 S3 KMS뿐이다. Slack/SecretsManager/DB mutation/StartExecution 권한을 추가하지 않았다.
- 기존 namespace Pod LIST 권한은 전체 Pod spec/status 접근임을 유지한다. 알림은 그 응답을 보관·전달하지 않는다.
- DB/VM/PTY/네트워크 자원을 만들지 않아 해당 cleanup은 해당 없음. 새 로컬 ZIP/bundle은 ignored 새 경로에 보존하고 과거 산출물을 덮어쓰지 않았다.
  실제 apply 시 monitor/log/rule의 삭제·보존 정책과 미전송 보관 기간/비용을 별도 승인·검증한다.

## 테스트와 source/Evidence 일치

validation에 12개 실행의 UTC·명령·exit·원본 stdout/stderr, 정확한 tested_source_sha256을 남긴다.
repository236(알림16포함)·인수138·예제4쌍·Terraform mock4, skip0.
TF fmt/init(-backend=false/-lockfile=readonly)/validate도 PASS. 실제 AWS plan/apply나 조회는 실행하지 않았다.
Lambda SDK ZIP2222/코드ZIP14 member와 소스·sidecar 바이트 SHA256을 비교했다. 실제 Linux Lambda/ASL 런타임 검증은 아니다.
신규 `.local/slack-validation-bundle`10파일을 현재 소스로 prepare/verify했다. 과거 readiness bundle은 역사물로 보존하며 현소스 일치 증거로 쓰지 않는다.
기존 LBT60 Evidence19개를 시작 HEAD와 byte-for-byte 비교하며 인수 manifest28개 중24동일/4의도변경도 유지한다.
파일 inventory는 새 validation 자체를 제외하고, validation은 최종 Git commit/index로 결속한다. 테스트 후 runtime/config/test 변경은 없다.
개인 ignored helper는 validation의 명령을 순서대로 실행·해시 수집한 도구일 뿐 재현의 필수 의존성이 아니다.
재현 문서는 aws-dr-notifications.md, aws-dr-first-read.md와 Terraform README이며 pin 의존성을 설치하고 새 출력 경로를 사용한다.

독립 reviewer `/root/review_target_identity`는 구현하지 않았다. 동일 누적diff·최신SSOT·producer/consumer/설정/실패 경계와 N1을 재검토했다.
최종 index/worktree/새 Windows checkout와 inventory·테스트 로그·SDK/코드ZIP·bundle·역사19를 publication 전에 대조한다.
실 AWS/Slack·Secret·S3·IAM/KMS·Argo/K8s·EventBridge·Lambda/ASL/DR E2E는 미실행이다.

## 판정 경계

오프라인 알림 구성·mock 시험 범위만 PR 반영 대상으로 판정한다. 실제 송신 consumer/HTTP/Secret·미전송 감시·운영 채널/보존/권한 합의가 후속이다.
1차 자동화 전체, Slack 운영 알림, 장애감지, LBT60 DR 전체 완료를 의미하지 않는다. Draft 유지, merge/배포/전송·자동 복구 없음.

원문: [계약v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179), [D24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749), [LBT60](https://samsunglions.atlassian.net/browse/LBT-60), [Slack webhook](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks), [Slack rate limits](https://docs.slack.dev/apis/web-api/rate-limits/), [AWS EventBridge](https://docs.aws.amazon.com/step-functions/latest/dg/eventbridge-integration.html).
