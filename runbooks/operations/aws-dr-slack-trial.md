# Slack 단독 시험 배포안

2026-11-11 작성. **검토·오프라인 시험 단계이며 아직 배포하지 않았다.** 사용자 요청에 따라 실제 자원 생성,
IAM/공용 설정 변경, Webhook 값 조회/등록, S3 업로드, Lambda 호출, Slack 전송은 하지 않는다.
이 문서의 후속 실행 절차는 승인 전 실행 명령이 아니다. 기존 DR/서울 Alertmanager 설정과 별도로 관리한다.

## 목적·실행 흐름

독립 `aws/terraform/environments/osaka/dr-slack-trial` root를 사용한다.
나중에 시험 운영자가 새 SIMULATION RUN의 manifest/notice를 전용 S3 prefix에 생성 전용으로 올리고,
`notice_key` 하나로 sender Lambda를 명시적으로 호출한다. Lambda는 RUN/owner/계정·오사카·HOLD와
notice semantic SHA/바이트를 확인하고 claim을 선점한 뒤 Secret을 읽어 Slack에1회 POST한다.
결과는 같은 notification 경로의 result.json으로 남긴다.

자동 S3 trigger/EventBridge/schedule/Step Functions/사전점검4Lambda/DB·DNS·Argo·SSM 변경은 포함하지 않는다.
기존 sender 코드를 그대로 재사용하며 희철님 QA 대상인 Trial/Phase·판정 계약을 바꾸지 않는다.
첫 메시지는 합성 RUN의 `SIMULATION`/`HOLD`임이 드러나야 한다. 실제 장애·DR 완료·RTO/RPO 근거가 아니다.

## 생성 제안 — 총12개 Terraform 리소스

| 범위 | 제안 | 보호·영향 |
| --- | --- | --- |
| S3 6개 | 새 버킷, public access block, ownership, versioning, SSE-S3 암호화, TLS강제 bucket policy | 오사카 전용. BucketOwnerEnforced, 공개차단4종, 버전관리, force_destroy=false, prevent_destroy. 자동 만료/삭제 없음 |
| Secret1개 | `labbit/osaka/dr-precheck/slack-trial` 메타데이터 | prevent_destroy·30일 복구기간, AWS관리 키. Secret version/값을 Terraform이 생성·조회하지 않음 |
| Lambda1개 | `labbit-dr-slack-trial-sender` | Python3.12/256MB/120초/reserved concurrency1, 기본 전송 비활성. 기존 SDK ZIP 재사용 |
| IAM2개 | Lambda 전용 role + inline policy | 아래 허용 경로만 사용. 기존 서울 Pod Identity role과 분리 |
| Logs1개 | 전용 CloudWatch LogGroup | 후보 보존기간7일, 실제 정책 확정 필요 |
| 비동기 설정1개 | 해당 Lambda의 event invoke config | 함수 오류 자동 재시도0·event age60초. 자동 trigger나 exactly-once 보장이 아님 |

새 CMK·NAT/VPC·상시 서버·EKS/관측 스택은 추가하지 않는다. 비용 항목은 Secret 보관, S3/버전·로그 보관,
Lambda 호출·요청 사용량이다. 이번에는 생성/사용하지 않아 신규 자원 비용을 발생시키지 않았다.
금액 견적·budget 승인이나 보존정책 확정은 아니다.

## 실행 역할 권한

`<bucket>/<prefix>/<RUN>/`의 아래 경로에만 권한을 준다. prefix는 `slack-trial/<시험ID>`로 제한한다.

| 동작 | 허용 대상 |
| --- | --- |
| s3:GetObject | manifest.json, notifications/*/notice.json·claim.json·result.json |
| s3:PutObject | notifications/*/claim.json·result.json |
| secretsmanager:GetSecretValue | 이 root에서 새로 생성할 Secret의 정확한 ARN1개, Osaka RequestedRegion 제한 |
| logs:CreateLogStream / PutLogEvents | 전용 LogGroup |

ListBucket/DeleteObject·Secret 변경·Lambda Invoke/SSM/RDS/EKS/Route53/DR 실행 권한은 sender에 없다.
SSE-S3와 기본 Secrets Manager 키를 사용해 sender의 별도 CMK 권한을 추가하지 않는 안이다.
배포자에게 필요한 리소스 생성·IAM/PassRole·독립 backend 접근 권한과 시험 운영자의 manifest/notice 생성 전용 업로드·
정확한 함수 Invoke 권한은 별도 검토 대상이며 이 root가 기존 사용자에게 부여하지 않는다.
관리자 권한을 배포/실행 권한의 최종 설계로 채택하지 않는다.

## 확인한 입력과 후보

아래 실제 계정/리소스는 앞선 읽기 전용 확인 결과다. 이번 구성 작성에서는 추가 AWS 조회를 하지 않았다.
DB/EKS는 이 단독 root의 입력이나 생성 대상에 포함하지 않는다.

| 항목 | 확인/후보 |
| --- | --- |
| 계정·리전 | 확인:299311846289 / ap-northeast-3 |
| 배포 이름 | 후보:labbit-dr-slack-trial |
| 버킷 | 후보:labbit-osaka-dr-slack-299311846289-trial01 — 글로벌 이름 가용성/소유권 미검증 |
| prefix | 후보:slack-trial/trial01 |
| Secret | 후보:labbit/osaka/dr-precheck/slack-trial — ARN suffix는 생성 후 결정 |
| route | info/warning/critical 모두 같은 시험 채널 Secret1개 사용 |
| SDK ZIP | 로컬 .local/trial-phase-sdk-final.zip, SHA a021dd7e0aea64ee7e3bb7e4f72e910f406e157676cae65f5d08e3563857987a. 현 런타임과 일치하는 과거 검증 패키지이며 실제 Lambda 실행은 미검증 |
| 로그 보존 | 후보:7일 |
| backend | 기존 labbit-tfstate-ktcloud4-sl, Seoul, 새 키 osaka/dr-slack-trial/terraform.tfstate 제안. 접근/잠금/기존 키 충돌은 실제 계획 전 재확인 |
| 기본 스위치 | provision_trial=false / enable_delivery=false |

실제 계정 후보 tfvars/backend는 ignored `.local/slack-trial-proposal/`에 따로 준비한다.
커밋되는 terraform.tfvars.example은 account000000000000의 합성 예시다. 후보 파일을 자동 apply하지 않는다.
backend는 기존 EKS/RDS/DR root와 별도 키다. Seoul backend의 장애 중 접근성도 아직 입증하지 않았다.
sender의 실제 메시지 전송은 오사카 S3/Secret을 사용하며 Terraform state를 읽지 않는다.

## 기존 인증과 연결 결정

기존 서울 `labbit/seoul/alertmanager-slack`은 보존용00-observability-secrets state와
Alertmanager 전용 Pod Identity로 관리되며 JSON키는 critical-url/warning-url이다.
새 sender는 오사카의 정확한 ARN 및 JSON키 **webhook_url 하나**를 요구한다.
서울 Secret 변경/복제나 값 자동 복사를 수행하지 않는다. 기존 채널 재사용 또는 시험 채널의 Webhook 신규 발급은
관련 담당자와 별도 확정한 뒤 안전한 입력 경로로 등록한다. URL은 Git/tfvars/명령 인자/환경 변수/로그에 넣지 않는다.
실 Slack 앱·Webhook·채널 수신·설치 권한은 아직 확인하지 않았다.

## 이후 승인받아 수행할 시험 순서

1. 시험 채널/Webhook 관리 주체·신규 버킷/Secret·backend 키·보존기간·작업창·비용을 확정한다.
2. 실제 AWS plan을 별도로 검토한다. provision_trial=true/enable_delivery=false 생성안은 이 root의12개만 추가해야 한다.
   기존 서비스 변경/import/삭제가 나타나면 중단한다. 지금 수행한 것은 mock plan이다.
3. 생성 승인 후 해당 계획을 apply한다. Secret 메타데이터에는 아직 값이 없고 Lambda는 비활성 상태다.
4. 승인된 시험 Webhook을 `{"webhook_url":"승인된 값"}` 형태로 Secret AWSCURRENT에 안전하게 등록한다.
   실제 URL을 문서의 자리표시자로 잘못 입력하지 않는다. Terraform secret_version이나 plaintext 변수는 사용하지 않는다.
5. 새 RUN·owner로 기존 workflow.begin()을 **로컬 SIMULATION 모드**에서 실행해 manifest와 STARTED notice를 만든다.
   예: scripts/dr_precheck_executor.synthetic_request에서 새 RUN을 생성하고 mode=SIMULATION을 명시한다.
   target.account_id 및 source_db_arn 계정은 실제 시험 계정으로 맞추되 나머지 대상은 synthetic임을 유지한다.
   FileStore의 로컬 bytes만 생성하며 DB/EKS 조회·실제 검증 완료를 주장하지 않는다.
6. manifest와 선택한 notice 두 원본의 SHA·계정/RUN/owner·SIMULATION/HOLD를 확인한 뒤 전용 prefix의 정확한 키에
   S3 IfNoneMatch="*" 조건으로 생성 전용 업로드한다. claim/result를 미리 만들거나 과거 MOCK RUN을 재사용하지 않는다.
7. 별도 활성화 승인 후 enable_delivery=true의 변경만 plan/apply하고, 그 뒤 함수에 `{"notice_key":"RUN/notifications/64자리ID/notice.json"}`
   하나를 동기 Invoke한다. 활성화나 배포 자체는 메시지를 보내지 않는다. 최초1건의 결과/채널 수신 시각을 기록한다.
8. 같은 키를 한 번 더 호출했을 때 POST를 반복하지 않는지 확인한다. 이후 enable_delivery=false로 다시 비활성화한다.
   첫 결과가 UNKNOWN/429/NOT_SENT면 claim을 지우고 재전송하지 않는다. 별도 판단/새 시험 승인 없이 반복하지 않는다.

HTTP200/ok는 SLACK_ACCEPTED·delivery_verified=false다. 실제 채널에서 합성 메시지1건과 수신 시각을 확인해야 한다.
전송 결과와 판정/Evidence/DR 승인은 별개이며 기존 네 가지 미검증·HOLD/recovery_authorized=false를 바꾸지 않는다.

## 정리·후속 경계

provision_trial=false는 배포 후 정리 스위치가 아니다. 버킷/Secret prevent_destroy가 destroy를 거부한다.
중지는 enable_delivery=false로 한다. Lambda/IAM/log의 종료 및 버킷 버전·claim/result·Secret의 보존/폐기는
별도 정확한 대상과 승인된 변경으로 진행하며 terraform destroy/-target/force_destroy 우회 절차를 제공하지 않는다.
외부 Webhook 자체의 폐기는 Slack 관리자가 별도로 수행한다. Secret 삭제가 Webhook을 폐기하지 않는다.
오래된 claim을 삭제하면 중복 전송 방지가 사라질 수 있으므로 보존 중에는 정리하지 않는다.
이 시험용 state를 기존 dr-precheck state로 이중 인수하지 않는다. 정식 전환은 소유권·이관·trigger/미전송 감시를 별도 설계한다.

관련 원문: [LBT-200](https://samsunglions.atlassian.net/browse/LBT-200),
[공통 계약](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
[Slack sender 경계](aws-dr-slack-delivery.md), [단독 root](../../aws/terraform/environments/osaka/dr-slack-trial/README.md).
