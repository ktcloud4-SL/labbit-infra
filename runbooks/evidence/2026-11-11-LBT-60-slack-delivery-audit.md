# LBT-60 · Slack 전송 함수 Audit

2026-11-11 / Windows / 사용자 요청: 기존 알림 구성에 Slack 전송 기능부터 구현.
실제 채널 메시지 전송·AWS 조회/배포·권한 적용·Secret 생성·공용 설정 변경은 실행하지 않았다.
이번 새 변경은 로컬 상태이며 원격 push/PR 갱신/merge도 실행하지 않았다.

## 기준과 전체 검토

Repo ktcloud4-SL/labbit-infra, branch codex/feat/LBT-60-dr-precheck-executor.
PR base f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd, HEAD/test baseline003d50198b44f1993da72da8f8579b287869a6c0.
원격 branch HEAD는003d501, main f28d8565f8e5b58a45a4a3889241f6c1d66258b3로 확인했으며 변경하지 않았다.
누적 base→HEAD114개와 로컬 staged/unstaged/untracked 증분을 포함한다. 전체 파일별 목적·consumer 경계·SHA는
옆의 slack-delivery.validation.json에 기록하며 해당 JSON 자신의 해시는 순환을 피하려고 제외한다.

HEAD003d501의 [누적 audit](2026-11-11-LBT-60-publication-audit.md)는 역사 baseline이다.
그 당시 전체 독립 검토와 파일별 해시를 재사용할 수 있는 동일 바이트인지 대조하고, 변경된 runtime/배포/문서는 새로 검토했다.
독립 runtime reviewer는 누적 production/Adapter/인수 판정 모듈·ASL·phase 연결과 새 sender를 재검토했으며
과거 test/fixture 전 파일을 이번에 다시 줄 단위 검토했다고 주장하지 않는다. 해당 동일 바이트 baseline 검토는 기존 audit를 참조한다.
deployment reviewer는 누적 TF/CI/attrs/packaging/readiness/입력/문서와 신규 권한을 검토했다.

사용자 PRE_MERGE_AUDIT.md·CONTRIBUTING.md, 최신 원문
[공통 검증 계약60850179](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179)과
[LBT-60 본문/AC·최신11192](https://samsunglions.atlassian.net/browse/LBT-60)을 이번 작업에서 다시 읽었다.
원문 캐시는 ignored .local/slack-delivery-ssot-20261111.json에 보관한다. 원문 초안을 운영 승인으로 보지 않는다.
이전 D-24 v13·첫 인수61276178 v9·고도화 제안 v3의 1차/2차 경계는 baseline 기록과 대조했다.
개인 PR24의181개는 팀 인수138개와 별개다. 이번에 판정기 최신 개인 증분을 채택하지 않았다.

HTTP/OpenAPI·Connector/Realtime·DB migration·Application Runtime 계약은 전체 변경 경로와 대조했다.
새 변경은 운영 알림 경로이며 해당 제품 API/VM/DB/Terminal 기능이나 runtime 설정을 바꾸지 않는다.
기존 Argo/GitOps·AWS 시험 Evidence는 당시 관측 범위로만 유지하고 새 Slack 수신 증거로 재사용하지 않는다.

## 추적성

| 요구사항·SSOT | 구현·라인 | 자동 검증·분기 | 실제 Evidence·공백 |
| --- | --- | --- | --- |
| 사용자: Slack 전송 기능, 기존 outbox 사용 | slack_delivery.py:116/144, handlers.py:57 | FakeS3+handler→SecretFake→HTTPFake→result; 기존 notification 회귀 | 단일 notice_key 명시 호출까지. 실제 채널·자동 consumer/trigger 미연결 |
| 기본 비활성·실제 전송 안 함 | configured_delivery:146, slack-delivery.tf:2 | env 없으면 S3/Secret/HTTP 초기화0; TF 기본 resource0 | 실제 AWS/Slack 호출0. 실제 설정/권한 적용0 |
| RUN/owner/Target·단계 결과와 실행 상태 분리, 공통 계약§2·4 | deliver:116, notifications._dispatch:109, workflow.manifest_for | semantic SHA/key·같은 owner/mode/account/region·HOLD·FAIL/NV 메시지, 변경 전후 바이트 비교 | 로컬/Fake만. 서명/원격 발행자 진위는 미검증 |
| 민감값 비노출·제한된 Secret 접근, CONTRIBUTING/계약§3 | settings:17, webhook_path:39, WebhookTransport:90, safe_task | full ARN same account/Osaka, AWSCURRENT·응답ARN·duplicate JSON·큰Secret·고정AWS endpoint·safe error | 실제 Secret IAM/SCP/CMK/정책 미검증. 기존 비밀을 읽지 않음 |
| 안전한 실제 HTTP 코드, Slack 공식 Webhooks/rate limits | post:52·WebhookTransport:90 | TLS CA/hostname·HTTPS/host/path allowlist·POSTJSON·redirect안따름·boundedbody·RetryAfter·timeout·간격 | Fake HTTPS만; 실제 socket/TLS/Slack 응답/채널 수신 미검증 |
| 중복·부분 실패·응답 유실, 공통계약§4 | shared dispatcher UUIDclaim/result | 중복/동시성 기존회귀·재시작·KeyboardInterrupt·result저장실패·429/4xx/5xx/UNKNOWN·NOT_SENT | exactly-once/보장된 전달 아님. UNKNOWN/429는 운영자 검토 전 자동재전송 없음 |
| Slack 접수와 검증/복구 승인 구분 | SLACK_ACCEPTED + delivery_verified=false, payload HOLD | HTTP200/정확ok만 접수 표기; SIMULATION은그대로표시; 기존전점검PASS도HOLD | 실제 수신 검증·DR GO·cloud_verified 변경 없음 |
| 최소 권한·추가 자원 opt-in | slack-delivery.tf:39/62 | TFmock6: 기본/opt-in role·claim/result PUT·SecretGet·CMK조건/foreignARN거부/기존negative | 실제apply없음. Lambda120초·reserved1·async함수오류retry0, 자동S3/SFN/schedule없음 |
| Lambda 패키징·재현 | package_dr_precheck.FILES, package/readiness tests | SDK ZIP 생성·source/member/hash·격리import/defaultDISABLED, offline prepare→verify | Windows 오프라인. Lambda Linux·실행역할·S3/KMS 실환경 미검증 |
| LBT-60 AC1~5(전환·기능·RTO/RPO·Failback·정리) | 이번 변경은 알림 기반만 확장 | 기존 전체 회귀 포함, 실제전환시험 없음 | 전체 AC 미완료. DR 자동화 수준/복구 연결·운영인수는 별도 |

## 수정 전 findings·권고

SLACK-F1/P2 — 초기 신규 slack_delivery.py:138 → notifications.py:117.
전송 전 source/manifest 검증 후 공유 dispatcher가 notice를 다시 읽지만 두 바이트를 대조하지 않아,
그 사이 trusted 저장 경로 내용이 바뀌면 검증하지 않은 메시지를 전송할 수 있는 TOCTOU 경계였다.
코드 분석으로 확인해 사용자에게 수정 전에 보고했다. expected_raw를 전달해 재독출이 다르면 claim/Secret/POST 전에 거부한다.
회귀 `test_changed_notice_between_verification_and_claim_is_rejected`에서 두 번째 응답만 바꿔 transport0·claim없음을 확인했다.

독립 리뷰의 추가 권고 두 가지도 반영했다. Secrets Manager endpoint는 기존 AWS collector와 같이
Osaka 공식 endpoint 고정+ignore_configured_endpoint_urls로 맞췄고 생성 인자 회귀로 확인했다.
이는 Lambda 설정이 공격자 입력이라는 입증된 취약점으로 분류하지 않았다.
HTTP socket timeout/단계별 deadline 검사와 엄밀한 전체 wall-clock 상한을 구분해 문서화했다.
OS DNS/HTTP 헤더 파싱까지 엄밀한 deadline은 제공하지 않으며 Lambda120초가 최종 상한이다.
독립 reviewer가 수정 후 sender18·패키지4를 새로 실행하고 확인된 차단 finding없음을 보고했다.

## 실패·보안·수명주기

- 입력/보안: event에는 key1개만, bucket/Secret/본문/URL을 선택하지 못한다. env/context 계정/region→manifest owner/mode→semantic/바이트→claim 순서다. 임의 mention/raw error/query는 payload allowlist에서 제외한다. SecretBinary/다른 호스트/redirect/GovSlack/추가JSON필드는 거부한다.
- 실패: Secret조회/형식 실패는 POST 전 NOT_SENT, 429는 유효한 RetryAfter만 기록, 4xx는REJECTED, 5xx/timeout/예상 밖 응답은UNKNOWN. 응답 본문·URL·provider예외는 보관/출력하지 않는다. HTTP접수와 사람이 수신했는지는 구분한다.
- 재시도/동시성/재시작: 생성 전용 UUIDclaim은 같은 알림의 자동 재전송을 막는다. 단독sender reserved1·POST후1.05초간격이며 다른publisher전역rate는아님. 기존MOCKclaim도공유하므로 새 시험RUN필요. 함수오류retry0도 AWS비동기 중복/전달 보장을 뜻하지 않는다.
- 부분성공: POST성공후 result저장실패·process종료는 claim만남아 다음호출UNKNOWN. 보수적으로 전달누락이 가능하다. queue/DLQ/재처리/retention·Slack수신관측은후속. Secret이 바뀌어도 기존claim을자동해제하지않는다.
- 자원/cleanup: 이번에는 파일/ZIP/로컬Fake만 생성했다. 신규클라우드자원·Secret/권한·알림전송0이므로 실제cleanup대상없음. 별도Lambda/role/log는plan선언일뿐이며 기존EKS/RDS/Argo/네트워크/인증을변경하지않는다.
- 계약/consumer: 기존MOCK_ONLY config/CLI는 실제송신불가. 새schema/별도handler만SLACK_WEBHOOK. StepFunctions는outbox생성경로그대로이며 자동연결 없음. payload SIMULATION문구만 mock수신과혼동되지않게조정했다. 원본 보고서/판정/Evidence를 Slack 결과로 덮어쓰지 않는다.
- 해당없음: VM/DB 쓰기·Connector claim/PTY채널/worker수명주기 변경은없음. SingleWriter·Fencing·DB승격·DNS·RTO/RPO를알림시험으로증명하지않는다.

## 실행·실패 기록·재현

최종 결과는 validation JSON의 로그 SHA와 실제 종료 결과에 연결한다. 전체 scripts/tests282(새Slack18포함),
인수계약138, 예제4, TFmock6 PASS·skip0. 별도 runtime reviewer가282/138/예제4를 독립 실행했다.
마지막 endpoint 설정 변경 후 sender18/ZIP4를 reviewer가 재실행했으며, 부모도 최종전체282를 새로 실행했다.
deployment reviewer는 package4/readiness21을 독립 실행했고 sharedTF충돌방지를위해 부모TF로그를검토한다.
모두 Fake/Mock/Stubber·로컬 저장소이며 실제 AWS/Slack/실환경 Integration/E2E는 실행하지 않았다.

Terraform 첫 실행은 기존 .local/deployment-sdk.zip가새Slack모듈을포함하지않아 precondition에서거부했다(1PASS/1FAIL/4skip).
그대로 초기실패로그를보존했다. 이후 새 SDK ZIP을생성하고, 테스트디렉터리flag가상위/숨김경로를허용하지않은 invocation실패도보존했다.
마지막에는 모듈내임시 nonhidden 테스트디렉터리에서6개가모두PASS했다.
임시fixture는 커밋할fixture에서 global lambda_zip_path 한곳만 새ZIP경로로치환했고 나머지바이트는동일하다.
이전SDK/manifest원본은덮어쓰지않았다. 임시TF디렉터리는 시험후단일파일과빈디렉터리만삭제했고 원본파생fixture는ignored .local에보존했다.
CI에서는 표준명령이 새소스로deployment-sdk.zip을새로만들어이치환이필요없다.

SDK ZIP/manifest와 readiness10파일은ignored .local 아래생성전용으로보존한다. 새로운모듈도ZIP의source hash에포함된다.
인증·웹훅·실제Secret이없어도 문서의설치/테스트/패키징/모의TF명령으로재현할수있다.
실제실행에는 승인된채널·ARN/권한·bucket/key정책·네트워크·배포/전송범위를별도준비해야한다.

## 판정·한계

로컬 구현/모의 검증 범위는 반영 검토 가능한 상태이며 미해결 확인 결함은 없다. 실제 연결 완료·1차 인수·LBT-60 완료·배포 가능/DR GO 판정은 아니다.
실제Slack수신·Secret/KMS/S3접근·LambdaLinux·자동outboxconsumer·미전송감시/DLQ·운영재처리는미검증이다.
이번요청으로외부메시지를전송하거나원격PR을수정하지않았다. 기존DraftPR51은HEAD003d501상태이며새변경은로컬이다.

참고: [Slack Webhooks](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/),
[Slack rate limits](https://docs.slack.dev/apis/web-api/rate-limits/),
[Secrets Manager encryption/KMS](https://docs.aws.amazon.com/secretsmanager/latest/userguide/security-encryption.html),
[Lambda asynchronous duplicate/retry](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html).
