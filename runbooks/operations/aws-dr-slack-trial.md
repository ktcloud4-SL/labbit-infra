# Slack 단독 시험 배포안

**2026-11-19 현재 인수:** [Stage 2 최종 인수표](../evidence/2026-11-19-LBT-60-stage2-scoped-acceptance/README.md)를 우선한다. Jira11234에서 2A-06 제출 Evidence·보존·비용·정리 관리 기준을 PASS_SCOPED로 인수했다. 아래 11/18의 BLOCKED·최종 QA 대기 표기는 해당 시점의 이력이다. Secret 재사용·보존/비용 재검토와 실제 폐기·Webhook 해제는 별도 관리·승인 대상이며, 신규 apply·전송 승인이 아니다. DR HOLD와 네 가지 NOT_VERIFIED는 유지한다.

**2026-11-18 코드 정합화 후 우선 절차:** [Stage 2A 보존·정리](aws-dr-slack-retention.md).
보존 모드는 `provision_trial=true / provision_sender=false / enable_delivery=false / log_retention_days=30`으로 기존8개 주소를 유지하고 Sender4개는 생성하지 않는다.
PM의 운영 기준 진행 동의는 Jira11231·Confluence62881813v10에 기록됐지만, 실제 State/전체 무변경 계획·Secret 관리자·비용 배부/최종 QA는 별도다.
이번 코드/문서 수정에서는 AWS 조회·State 변경·실제 plan/apply·Slack 전송을 하지 않았다. 아래 기존 재생성 경고는 **정합화 전 코드와 당시 생성 절차에 대한 이력**이다.
최신 코드도 실제0자원변경 계획 확인 전에는 apply하지 않는다. Secret30일 복구/삭제방지는 유지하고7일 변경은 미확정이다.

**2026-11-18 최신 상태:** [2A 종료·보존 인수 자료](../evidence/2026-11-18-LBT-60-stage2a-closure/README.md)를 우선한다.
Sender Lambda·Event Invoke Config·IAM Role·Inline Policy는 11/13 삭제 기록과 오늘의 명시적 부재 응답이 일치한다.
전용 원격 State의 관리 자원은 보존 8개(S3 6개·로그 그룹·Secret)다. 지정 S3 원본 4개 버전의 SHA256 일치와 로그 retention30/시험 창 이벤트15개를 읽기 전용으로 확인했다.
Slack 독립 수신은 Jira11217의 PASS_SCOPED이며, 2A-06 담당·기한·비용의 최종 승인/인수는 여전히 BLOCKED다.
이 문서 아래의 생성12개·로그7일·배포 절차는 **당시 사전 계획/역사**다. 기존 Terraform을 그대로 다시 apply하면 삭제한 Sender를 재생성할 수 있으므로 현재 상태의 실행안으로 재사용하지 않는다.
오늘 Lambda Invoke·Slack 전송·Secret 값 조회·AWS 설정/권한 변경·업로드·삭제는 하지 않았다. 4개 NOT_VERIFIED/DR HOLD/recovery_authorized=false를 유지한다.

**2026-11-12 이력:** 후속 사용자 승인으로 독립 sender를 배포해 SIMULATION 알림 1건과 동일 키 중복 호출을 시험했다.
종료 후 전송 비활성화와 후속 DISABLED 응답을 확인했다. [실행 결과·원본 SHA·QA 요청](../evidence/2026-11-12-LBT-60-slack-live-trial/README.md)을 우선한다.
독립 QA와 보존·비용 인수는 대기 중이며 2A 전체 완료를 선언하지 않는다. 4개 NOT_VERIFIED와 DR HOLD는 유지한다.

아래는 **2026-11-11 배포 전 검토 기록**이다. 당시에는 검토·오프라인 시험 단계이며 아직 배포하지 않았다. 당시 사용자 요청에 따라 실제 자원 생성,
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

## 2단계 첫 시험 준비 — 승인 검토용 입력과 수신 확인

기준은 팀 HEAD `5e1adf5`와 [LBT-60 댓글11209](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11209)의
1단계 **오프라인 범위 한정 인수 PASS**다. 개인 신규234개 CI는 당시 미실행이며 이 보고의 팀 CI/독립 JSON·해시 검토와 구분한다.
이 문서의 2단계 준비가 실환경 실행/DR 전환 승인이나 개인 QA 재실행을 의미하지 않는다.

[2단계 준비 Plan](../inputs/dr-stage2-preparation.plan.json)은 검토 항목·실시험 기대값을 담는 문서용 JSON이다.
배포 도구나 Lambda가 읽는 운영 계약이 아니며, 미확정값은 null로 두었다. 실제 자원명 후보는 위 입력 표와
ignored 로컬 tfvars를 따른다. 이미 만든 배포안을 재구현하거나 현재 Lambda/판정 코드를 바꾸지 않는다.

### 지금 준비한 것과 실제 실행 전 확정할 것

| 구분 | 준비 내용 | 상태·확정 조건 |
| --- | --- | --- |
| 배포 입력 | Osaka 전용 root·12개 생성안·별도 backend 키·기존 SDK ZIP, 양쪽 스위치 false | 로컬 후보. 계정/세션·이름 가용성·state 충돌·현재 quota/접근은 새 실조회 필요 |
| 채널·인증 | 시험 전용 채널·같은 새 Osaka Secret 1개를 3등급 route가 공유하는 안 | 채널 ID와 Webhook 관리자의 확인 필요. URL을 요청/채팅/Plan/Git에 넣지 않음 |
| 권한 | 아래 주체별 필요 작업·제한을 구분 | 실제 Principal ARN·permission boundary/SCP·PassRole·backend 접근 미검증. 정책 적용 안 함 |
| 작업창·비용 | 비활성 확인1+첫 전송1+중복1+중지 후 비활성 확인1=총4회 이내 후보, 작업창30분·로그7일 후보 | 승인된 시작/종료 시각·통화/상한·보존/정리 Owner는 미확정. 30분은 RTO가 아님 |
| 입력 리허설 | 새 로컬 SIMULATION RUN으로 manifest·STARTED notice·메시지 미리보기·Invoke event 후보를 생성 가능 | FileStore/Fake transport만. cloud receipt 아님. 실시험 때 새 RUN/owner·시각으로 재생성 |

LBT-200의 현재 Assignee는 경훈이며 Alertmanager→Slack 연동 업무다. 이는 이 단독 시험 Webhook의 소유자 확정이나
신규 역할 배정이 아니다. 기존 채널 사용 가능 여부와 Webhook 관리 주체를 그 업무와 대조해 확인해야 한다.
기존 서울 Alertmanager Secret의 값·Pod Identity·route는 변경하지 않는다.

### 권한 검토 표 — 정책 적용 또는 신규 역할 생성 안 함

| 주체 | 필요한 작업 | 제한·분리 |
| --- | --- | --- |
| 배포자 | 전용 state/lock 접근, 이 root12개 생성·조회/후속 설정 변경, 정확한 sender role PassRole | 실제 IAM/SCP/Boundary 검토 필요. 기존 root import/delete나 관리자 권한 부여를 전제하지 않음 |
| 입력 업로더 | 정확한 시험 prefix/RUN의 manifest.json·선택 notice.json 생성, 검증용 읽기 | IfNoneMatch="*" 사용. IAM PutObject Allow만으로 조건부 생성이 강제되는 것은 아님. claim/result 선생성·삭제 금지 |
| 함수 호출자 | 정확한 sender 함수의 동기 Invoke 및 응답·필요 로그 확인 | URL/Secret 값을 읽을 필요 없음. DB·DNS·EKS·SSM 권한 불필요 |
| Secret 등록자 | 생성 후 확인된 정확한 새 Osaka Secret에 AWSCURRENT 값 등록 | 별도 승인·안전한 입력 경로. 실제 URL을 명령 인자·환경 변수·평문 tfvars/state에 넣지 않음 |
| sender runtime | 기존 main.tf의 scoped S3 GET/claim-result PUT·정확한 Secret GET·전용 로그 | 배포자·업로더·호출자 권한을 runtime role에 합치지 않음 |
| 수신 확인자 | 승인된 Slack 시험 채널에서 메시지 및 시각 확인 | 메시지/채널 식별만 별도 제한된 수신 기록에 보관. Webhook URL과 원문 Secret 기록 금지 |

Secret ARN suffix는 실제 생성 후 알 수 있으므로 지금 임의 ARN을 확정하지 않는다. 승인/Principal null을
채우는 것 자체도 실제 권한 검증이나 실행 허가가 아니다. reviewer가 실제 계획·승인 근거까지 별도로 확인한다.

### 승인 후 시험에서 남길 결과

1. **생성 단계:** 검토한 plan이12개 추가·기존 변경/삭제0인지 확인한 뒤 별도 승인된 apply만 수행한다.
   이때 enable_delivery=false를 유지한다. 실제 리소스 ARN/패키지SHA/소스HEAD·생성 결과를 기록한다.
2. **비활성 확인:** 함수 호출 시험 자체도 승인 후에만 한다. DISABLED이며 store/Secret/HTTP 접근이 없어야 한다.
   Lambda Task 성공/HTTP200을 메시지 전송 완료로 해석하지 않는다.
3. **첫 전송:** 별도 승인된 Secret 등록·전송 활성화 후, 실시험용 새 SIMULATION RUN의 원본2개를 생성 전용 업로드하고
   notice_key 단일 필드로 동기 Invoke한다. 시작/종료 UTC·AWS request ID·manifest/notice/claim/result 참조/SHA를 보관한다.
4. **수신 확인:** runtime SLACK_ACCEPTED도 delivery_verified=false를 유지한다. 채널에서 SIMULATION/HOLD 문구와
   수신 메시지1건·시각을 사람이 확인해 별도 receipt에 기록한다. 미리보기/로컬 fake 결과/과거 알림을 수신 근거로 사용하지 않는다.
5. **중복 확인:** 같은 notice_key 재호출의 기존 result 재사용 및 채널 메시지 추가 없음까지 확인한다.
   request/result만으로 모든 환경의 exactly-once를 입증하지 않는다. 수신이 불명확하면 성공으로 추정하지 않는다.
6. **중지·보존:** 전송 비활성 변경 승인 범위 내에서 enable_delivery=false 적용·readback 시각을 남긴다.
   이후 함수 호출 검증을 추가할지는 승인된 호출 상한에서 결정한다. provision_trial=false/destroy로 정리하지 않는다.
   잔여 리소스·버전/claim/result/Secret 보존 주체·Webhook 폐기·실비용 확인 상태를 따로 기록한다.

UNKNOWN/RATE_LIMITED/NOT_SENT/REJECTED면 해당 상태·관측 불충분을 보존하고 자동 재호출/claim 삭제를 하지 않는다.
실제429·네트워크 차단·Secret 권한 실패 주입은 이번 준비로 승인되지 않았다. 기존 모의 시험으로만 분류하며
실환경에서도 시험하려면 영향·정확한 대상·원복안을 포함해 별도 승인한다.

이 첫 시험은 **Slack 단독 sender의 SSE-S3 저장소**를 사용한다. KMS·정식 DR Evidence 저장소·Step Functions
실행·감지 연동을 검증하지 않는다. 채널 수신에 성공해도 네 NOT_VERIFIED·전체 HOLD 및 수동 복구는 유지한다.

로컬 FileStore 리허설은 Windows 경로 제한도 고려해 짧은 `.local/s2-<ID>`와 `s2-local-<ID>`를 사용한다.
긴 준비 폴더/RUN 경로에서 알림 저장이 실패하면 `ENQUEUE_FAILED`를 기록하고 입력2개가 완성됐다고 취급하지 않는다.
불완전한 폴더를 덮어쓰거나 실시험 입력으로 사용하지 않고 새 짧은 경로로 다시 준비한다.
