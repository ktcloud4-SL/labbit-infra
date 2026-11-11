# DR Slack 전송 함수 — 구현 / 미배포·실전송 미검증

기존 실행기는 RUN별 outbox를 남긴다. 새 `slack_notification_handler`는 명시적으로 지정한 outbox 1개를
검증하고, 생성 전용 claim 이후 오사카 Secrets Manager의 Incoming Webhook으로 한 번 POST한다.
실제 장애 감지·자동 시작·S3 trigger·Step Functions 연결·Slack 채널 수신까지 완료한 구성은 아니다.
사전점검/복구 상태는 계속 HOLD이며 Slack 응답이 DR 승인이나 cloud_verified를 바꾸지 않는다.

사전점검4Lambda/Step Functions와 분리한 첫 수신 시험은 [Slack 단독 시험 배포안](aws-dr-slack-trial.md)을 따른다.
별도 root의 후보이며 실제 리소스 생성·권한 적용·Secret 등록·전송은 아직 수행하지 않았다.

## 실행·설정 경계

- 기본 `DR_SLACK_DELIVERY_ENABLED=false`(미설정 포함). 이 상태는 S3/Secret/HTTP를 호출하지 않는다.
- 활성화한 별도 Lambda는 자신의 ARN 계정·Osaka와 설정 계정을 비교한다. 호출자는 Lambda Invoke 권한으로 제어한다.
- 입력은 `{"notice_key":"<RUN>/notifications/<64자리 notice ID>/notice.json"}` 하나뿐이다.
  URL·channel·임의 본문·Secret ARN을 이벤트로 전달할 수 없다.
- `DR_NOTIFY_ACCOUNT_ID`: 검토한 실제 계정. `DR_SLACK_SETTINGS_JSON`: 아래 형식의 설정(Secret ARN만, URL 아님).
- `DR_EVIDENCE_BUCKET`/`DR_EVIDENCE_PREFIX`: 기존 outbox 저장소. 임의 bucket/key를 이벤트로 선택하지 않는다.

```json
{
  "schema_version": "labbit.dr.slack-delivery.v1-proposal",
  "transport": "SLACK_WEBHOOK",
  "timeout_seconds": 5,
  "routes": {
    "info": "arn:aws:secretsmanager:ap-northeast-3:000000000000:secret:labbit/osaka/dr-precheck/info-Ab1234",
    "warning": "arn:aws:secretsmanager:ap-northeast-3:000000000000:secret:labbit/osaka/dr-precheck/warning-Ab1234",
    "critical": "arn:aws:secretsmanager:ap-northeast-3:000000000000:secret:labbit/osaka/dr-precheck/critical-Ab1234"
  }
}
```

위 ARN은 합성 예시다. 각 Secret의 현재 버전은 `webhook_url` 문자열 하나를 가진 JSON 객체여야 한다.
실제 URL은 Git/tfvars/Lambda 환경 변수/실행 입력/로그/보고서에 넣지 않는다. Secret 값은 관리자가 안전한 관리 경로로 등록한다.
이 코드는 Secret을 생성/수정하지 않는다. 기존 서울 Alertmanager 인증도 변경하지 않는다.
Secrets Manager `AWSCURRENT`·응답 ARN을 확인하고 `hooks.slack.com`의 HTTPS canonical webhook 경로만 허용한다.
다른 호스트·userinfo·port·query/fragment·redirect·proxy 설정을 통한 우회는 제공하지 않는다. GovSlack은 현재 지원하지 않는다.

## 전송과 실패 처리

RUN manifest owner·계정/리전·mode·notice semantic SHA·key·HOLD를 확인한 뒤, 전송 직전 재독출 바이트도 비교한다.
이는 신뢰한 S3 경로의 일관성 검사이며 서명/발행자 진위·버킷 불변성 보증은 아니다.
메시지는 기존 allowlist/plain_text만 사용하고 Secret/원본 응답/예외/임의 링크/mention을 담지 않는다.

| 결과 | 의미·처리 |
| --- | --- |
| DISABLED | S3/Secret/전송 없이 종료 |
| SLACK_ACCEPTED | HTTP200·정확한 `ok` 응답 확인. `delivery_verified=false`: 사람의 채널 수신 확인과 다름 |
| NOT_SENT | Secret 조회·형식·결속 검증 실패. POST 안 함. provider 원문 비노출 |
| RATE_LIMITED | 429, 유효한 Retry-After만 기록. 자동 재시도 없음 |
| REJECTED | 4xx 거부. 자동 재시도 없음 |
| UNKNOWN | timeout/5xx/3xx/예상 밖 응답/claim 이후 결과 없음. 전송 여부 불명, 자동 재전송 금지 |

기존 UUID claim/result를 그대로 공유하므로 중복 호출·재시작·응답 유실에도 POST를 자동 반복하지 않는다.
반대로 전달 누락 가능성이 있다. claim을 삭제하거나 같은 알림을 새 RUN으로 무조건 재발행하는 자동 복구 기능은 없다.
MOCK_ONLY로 이미 처리한 notice 역시 재사용하지 않는다. 운영자 검토 후 별도 신규 시험 RUN을 사용한다.
결과 저장 실패는 handler가 정제된 오류를 내고 claim을 남긴다. 다음 호출은 결과가 없으면 UNKNOWN이며 재전송하지 않는다.
수신 확인·429 이후 재처리·미전송 감시/DLQ·보존/삭제 정책은 운영 인수 때 별도로 정해야 한다.

Secret SDK는 연결2초/읽기3초·SDK 총1시도, HTTP는1~10초 socket timeout과 단계별 남은 시간 검사,
응답 본문 최대1025바이트 읽기만 사용한다. HTTP 헤더 파싱/OS DNS까지 포함한 엄밀한 wall-clock 상한은 아니다.
Lambda120초가 최종 실행 상한이다. 재시도는 하지 않으며 결과 불명 후 claim으로 재전송을 막는다.
POST 이후1.05초 간격을 두고 Lambda 동시성을1로 제한해 이 sender의 전송 간격을 유지한다.
같은 Slack 채널로 전송하는 다른 앱과의 전역 rate limit은 보장하지 않는다.

## 배포 구성 — 실제 apply 없음

`aws/terraform/environments/osaka/dr-precheck/slack-delivery.tf`의 `slack_delivery_enabled=false`가 기본이다.
true로 계획할 때만 별도 Lambda·IAM role/policy·로그·async retry0 설정을 만든다.
`slack_secret_arns`는 세 경로의 정확한 같은 계정/Osaka ARN이 필요하며, 선택적 Secret CMK도 같은 계정/Osaka로 제한한다.

권한은 해당 notice/manifest/claim/result GET, claim/result PUT, 정확한 Secret GetSecretValue, 전용 로그다.
SSE-KMS를 쓰면 기존 Evidence key의 S3 서비스 경유 권한과 선택적 Secret key의 Secrets Manager 경유/SecretARN 제한 Decrypt를 사용한다.
실제 key/bucket policy·SCP·인증·네트워크·서울 장애 독립 접근성은 미검증이다.
DB/DNS/Argo/SSM 변경·DeleteObject·ListBucket·Secret 변경 권한은 없다.

이 Terraform은 S3 bucket notification·자동 invoke 권한·schedule·ASL을 변경하지 않는다.
따라서 배포 후에도 outbox가 자동 전송되지는 않는다. 승인된 호출자가 별도 Lambda를 명시적으로 호출하는 첫 전송 기능이다.
자동 consumer 연결이 필요하면 기존 bucket 알림 소유자와 prefix/notice.json suffix·재귀 호출 방지·전달 실패 감시를 검토한 후 적용한다.

기존 SDK ZIP을 재사용하며 Slack SDK·상시 서버·새 NAT는 추가하지 않는다. Lambda는 VPC에 넣지 않아 public Slack으로 나간다.
비용은 활성화 후 호출·S3/Secret/KMS·로그 보관 사용량에 따라 발생한다. 이 작업에서는 배포/Secret 생성/실전송이 없어 새 AWS 자원은 없다.

## 검증·후속

```sh
python -m unittest discover -s scripts/tests -p test_slack_delivery.py -v
python -m unittest discover -s scripts/tests -p test_dr_notifications.py -v
```

시험은 Fake SDK/HTTPS/S3·로컬 저장소만 사용한다. TLS 설정·POST JSON·상태코드/응답 제한·Secret binding·재시작/중복·예외 비노출·notice 변경 차단을 확인한다.
ZIP 격리 import와 Terraform mock도 별도 수행하며 실제 Slack 수신 증거는 아니다.
다음 실제 시험에는 채널/Webhook/Osaka Secret·접근 권한·승인된 배포 및 시험 메시지 전송 범위를 먼저 준비한다.

공식 참고: [Slack Incoming Webhooks](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/),
[Slack rate limits](https://docs.slack.dev/apis/web-api/rate-limits/),
[S3 event notifications와 재귀 호출 주의](https://docs.aws.amazon.com/lambda/latest/dg/with-s3.html).
