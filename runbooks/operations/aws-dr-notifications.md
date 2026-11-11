# DR 사전점검 알림 — outbox·모의 전송

후속으로 [실제 Slack 전송 함수](aws-dr-slack-delivery.md)를 추가했다. 별도 opt-in Lambda의 명시적 단일 notice 전송이며
아직 미배포·실전송 미검증이다. 아래 mock 설정/CLI와 자동 consumer·운영 검증 경계는 구분한다.

이 변경은 기존 Draft PR #51의 1차 사전점검에 알림 대기 기록과 모의 전송을 연결한다. 장애 자동 감지나 실제 Slack 전송을 완료한 변경이 아니다. 모든 결과는 `execution_gate=HOLD`, `recovery_authorized=false`, `cloud_verified=false`를 유지한다.

## 연결 구조

```text
기존 장애 감지·알림 (별도 구성)
  → 운영자 판단 / 사전점검 시작 (자동 StartExecution 연결 없음)
  → BeginRun: STARTED outbox
  → 세 점검 / Evidence / FinalizeRun 또는 RecordHold
  → 결과별 outbox
  → 현재: 로컬 FileStore + 명시적 MOCK_ONLY consumer
  → 추가 구현: 명시적 단일 notice Lambda → Osaka 비밀 조회 → 실제 Slack HTTP transport
  → 후속: 배포·자동 consumer 연결·실제 수신·운영 검증
```

Lambda에서는 기존 S3 Evidence 저장소의 `<RUN_ID>/notifications/<notice_id>/notice.json`에 대기 기록을 남긴다. 로컬 시험은 같은 인터페이스의 FileStore를 사용한다. 알림에는 RUN_ID·mode·결과·HOLD를 표시하고, 원본 보고서 위치와 SHA256은 outbox에서 참조한다. 메시지에 원본 응답·예외·비밀값·사용자 입력 URL을 넣지 않는다. Slack section은 `plain_text`이며 RUN_ID도 허용 문자만 사용한다.

| 사건 | 논리 경로 | 의미 |
| --- | --- | --- |
| STARTED | info | 사전점검 시작. DR 시작 승인 아님 |
| REVIEW_READY | info | 모든 사전점검 PASS. 사람 검토 대기 / HOLD |
| FAIL | critical | 확인된 점검 실패. 전환 중단 / HOLD |
| NOT_VERIFIED | warning | 조회 불가·증거 부족 등. HOLD |
| EXECUTION_ERROR | critical | 실행기 오류 또는 종료 이벤트. HOLD |

`SIMULATION` 표시를 실환경 결과로 바꾸지 않는다. `MOCK_ACCEPTED`는 가짜 transport의 HTTP 200/`ok` 응답을 확인했다는 뜻이며 실제 Slack 수신 증거가 아니다. Slack에서는 정상 precheck도 HOLD이므로 HOLD 자체를 장애로 분류하지 않는다.

## 설정과 재현

`runbooks/inputs/dr-notifications.example.json`은 기본 `DISABLED`이다. `routes` 값은 향후 Osaka Secrets Manager 연계를 위한 이름 제안이며 실제 Secret을 만들거나 조회하지 않는다. 기존 Seoul Alertmanager Secret/Pod Identity와 별도 경로다. Slack Incoming Webhook은 채널에 결속되므로 실제 채널 선택은 각 Secret의 webhook 설정으로 관리해야 한다. 런타임에서 channel을 덮어쓰지 않는다.

의존성·로컬 실행 준비는 `aws-dr-first-read.md`와 executor 문서를 따른다. 아래 명령은 저장소 루트에서 실행한다. 모든 출력은 새 디렉터리로 만들고 테스트가 생성한 notice key를 사용한다.

```powershell
python -m unittest discover -s scripts/tests -p test_dr_notifications.py -v
# 같은 RUN_ID를 재사용하지 말고 새 이름 사용
$summary = python scripts/dr_precheck_executor.py --run-id slack-example-001 --scenario all-pass | ConvertFrom-Json
python scripts/dr_notifications_mock.py --store .local/dr-executor --notice-key $summary.notification.notice_key --mock-response ok
# 다른 RUN에서 rate-limit / reject / timeout도 시험 가능
```

CLI의 `--mock-response`가 지정돼야 MOCK_ONLY로 동작한다. 이 CLI와 기존 config는 실제 HTTP/Secrets Manager를 호출하지 않는다.
새 실제 sender는 별도 schema·활성화 설정·handler를 사용하며 Lambda 이벤트에 임의 transport를 전달할 수 없다.
테스트는 모의 함수와 가짜 저장소/HTTPS만 사용한다.

## 중복·실패·재시작

같은 RUN owner·사건·점검별 상태·terminal status는 하나의 semantic notice ID를 사용한다. 재실행으로 report UUID/시간이 달라져도 첫 보고서 포인터를 유지한다. 점검 결과가 바뀌면 새 notice가 생성된다. 이유 코드만 바뀌고 상태가 같으면 같은 notice를 유지한다. 이는 모든 상태 전이를 전달하는 감사 로그가 아니며 각 report가 전체 기록이다.

전송 직전 UUID가 포함된 `claim.json`을 create-only로 저장한다. 이후 `result.json`을 저장하며 프로세스 재시작 후에도 claim이 있으면 자동 재전송하지 않는다. 동시에 호출돼도 한 consumer만 모의 transport를 호출한다.

| 상황 | 결과 | 후속 |
| --- | --- | --- |
| DISABLED | DISABLED | claim/전송 없음 |
| mock 200 + ok | MOCK_ACCEPTED | delivery_verified=false |
| mock 429 | RATE_LIMITED + 유효한 Retry-After 초 | 자동 재시도 없음 |
| mock 4xx | REJECTED | 설정/권한 확인 |
| timeout·5xx·불명 응답 | UNKNOWN | 자동 재전송 없음 |
| claim 후 crash / 결과 저장 실패 | claim만 남음; 다음 호출 UNKNOWN | 운영자 확인 필요 |
| outbox 저장 실패 | task output의 ENQUEUE_FAILED | 기존 report 보존, 별도 운영 감시 필요 |

Exactly-once 전달이나 최소 한 번 전달을 보장하지 않는다. 결과 불명 상태에서 중복을 피하기 위해 자동 재전송을 막으므로 전달 누락 가능성이 있다. claim 삭제를 통한 무조건 재전송은 제공하지 않는다. 전송 실패·미전송 outbox를 탐지하고 운영자가 재처리하는 실제 consumer/관측 경로는 후속 구현이다. 429 Retry-After는 기록만 하며 rate limiter는 아직 없다.

## Step Functions 종료 감시 구성

Terraform `notification_terminal_monitor=false`가 기본이다. `true` 계획에서는 전용 Lambda·역할·로그와 이 상태 머신만 대상으로 하는 EventBridge rule/invoke 권한을 구성한다. 실제 apply하지 않았다. rule은 FAILED/TIMED_OUT/ABORTED를 처리하며 실행기 Catch 바깥의 종료도 outbox로 남기려는 경로다. EventBridge 재시도는 1시간 안 최대 2회로 제한하며 Slack 재전송과 무관하다.

handler는 계정·Osaka 리전·machine ARN·execution ARN을 검사하고, 실제 Step Functions 시작 입력의 최상위 RUN_ID와 immutable manifest owner(SHA256 execution ARN)를 대조한다. event의 input/output/cause를 알림에 복사하지 않는다. 이벤트를 실시간 AWS 조회 증거로 취급하지 않으며 `cloud_verified=false`다.

EventBridge 전달은 best effort이고 순서가 바뀔 수 있다. 오래된 종료 이벤트는 해당 RUN의 별도 terminal 상태 기록일 뿐 새 실행을 시작하거나 복구 상태를 변경하지 않는다. 시작 전 실패로 manifest가 없거나 input이 생략된 이벤트는 owner를 검증할 수 없어 handler가 실패한다. 현재 별도 DLQ·이벤트 archive·alarm action·보장된 장애 알림은 없으며, 실제 운영 전 이 경로와 Lambda Errors/미전송 감시를 보완해야 한다. Step Functions가 Succeed로 끝난 업무 FAIL/NOT_VERIFIED는 Finalize outbox 경로가 담당한다.

## 실제 연결 전에 남은 항목

1. 담당자와 채널/심각도/알림 빈도, 알림 보존 기간, 승인 방식 확정. 알림과 DR 승인은 구분.
2. Osaka 비밀 저장소·접근 권한·서울 장애 시 접근 가능성 확인. URL은 Git/tfvars/로그/보고서에 저장하지 않음.
3. 새 opt-in sender의 배포와 S3 outbox 이벤트 consumer 연결·dead-letter/UNKNOWN 운영 절차 검토. 실제 HTTP는 구현했으며 자동 재시도는 금지하고 단일 sender 전송 간격을 제한한다. 현재 mock dispatch를 실제 전송으로 오해하지 않음.
4. 계정/권한/리전 실제 조회, Lambda/ASL 통합, EventBridge 입력 누락/종료/중복/지연 전달, Slack 채널 실제 수신을 별도 시험.
5. 비용은 구성만으로 확정하지 않음. 현재 미배포라 새 AWS 자원 없음. 배포하면 선택적 Lambda·EventBridge·S3 outbox·로그 요청/보관 비용이 추가되며, 기존 SDK ZIP을 재사용하고 별도 NAT/상시 서버/Slack SDK는 추가하지 않음.

공식 참조: [Slack Incoming Webhooks](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks), [Slack rate limits](https://docs.slack.dev/apis/web-api/rate-limits/), [Step Functions EventBridge](https://docs.aws.amazon.com/step-functions/latest/dg/eventbridge-integration.html).
