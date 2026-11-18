# Stage 2A 보존·비용·정리 절차

## 상태와 승인 근거

**2A-03 PASS_SCOPED / 2A-06 최종 QA 인수 PASS_SCOPED / 전체 DR HOLD.** 제출 Evidence와 보존·비용·정리 관리 방식의 범위 한정 인수다.
실제 AWS 변경·State 조작·Webhook 폐기·Secret 삭제 예약·Slack 전송 승인이 아니다.

- [Jira11234](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11234), [Confluence62881813 v11](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813): 희철이 정확 HEAD `208a11436afdc7b1f826a582537c39e3e3e8c7a9`의 제출 자료·소스·CI를 대조해 인수했다. 이전 `BLOCKED_PENDING_FINAL_QA`는 해소됐으며 독립 AWS 재실행·2B/2C·DR 승인은 포함하지 않는다. [인수 기록](../evidence/2026-11-18-LBT-60-stage2a-accepted/README.md).

- [Jira 11230](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11230): HEAD `20ba5a9`의 현재 자원/기존 원본 메타데이터 정합 PASS_SCOPED. 독립 S3 바이트 조회와 전체 인수는 별도.
- [Jira 11231](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11231), [Confluence 62881813 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813): 광근 PM 운영안 진행 동의가 **사용자 전달 근거**로 기록됨. PM 동의 자체를 미확정으로 되돌리지 않는다. 실제 처분 포괄 승인은 아님.
- 사용자 전달 희철 회신: 보존일·USD 1 관리 목표에 이견 없음, QA/다른 사용처 확인 후 정리, 최종 협의 결과 전 제안 유지 요청.
- 사용자 전달 진희 검토: 코드 정합화 전 apply 동결, Secret 7일안과 기존 30일/삭제방지 충돌 해결 및 State 절차 필요, 비용 태그 Inactive이므로 리전+서비스/자원 기준 조회. 사적 메시지 원문 링크는 직접 조회하지 않았다.

역할은 서빈이 보존·비용 확인·정리 실행/Evidence, 희철이 독립 QA/인수, 진희가 인프라 영향 검토·대체 지원이다.
11/18 Slack 앱 `A0CGY10UD7G`의 Collaborators 화면에서 **백서빈**이 등록되고 앱 수정·삭제 가능 역할임을 확인했다.
이는 앱 관리 권한 근거이며 Webhook 폐기 실행/승인이 아니다. AWS Secret 보존·비용·재사용 검토 담당은 서빈, 실제 폐기는 별도 승인 후 처리한다.
[최종 QA 준비 자료](../evidence/2026-11-18-LBT-60-stage2a-final-readiness/README.md)에 읽기 전용 계획·비용·관리 권한 관측을 연결했다.

## 12개 자원 처리와 기한

[11/18 실제 읽기 전용 관측](../evidence/2026-11-18-LBT-60-stage2a-closure/README.md)의 State 8개와 삭제 4개를 기준으로 한다.
후속 읽기 전용 확인에서 실제 State 8개와 전체 refresh 계획의 8개 no-op을 확인했다. 새 보존 설정을 적용한 것은 아니다.

| Terraform 주소 | 관리/처리 | 보존 또는 검토 시각 |
| --- | --- | --- |
| `aws_s3_bucket.trial[0]` | KEEP, 필요한 원본 지정 VersionId 유지 | `2026-12-18T09:00:00Z` = 12/18 18:00 KST |
| `aws_s3_bucket_ownership_controls.trial[0]` | KEEP, BucketOwnerEnforced | 같은 버킷 보존 기간 |
| `aws_s3_bucket_policy.trial[0]` | KEEP, TLS 강제 | 같은 버킷 보존 기간 |
| `aws_s3_bucket_public_access_block.trial[0]` | KEEP, 공개차단 4종 | 같은 버킷 보존 기간 |
| `aws_s3_bucket_server_side_encryption_configuration.trial[0]` | KEEP, AES256 | 같은 버킷 보존 기간 |
| `aws_s3_bucket_versioning.trial[0]` | KEEP, Enabled | 같은 버킷 보존 기간 |
| `aws_cloudwatch_log_group.trial[0]` | KEEP, `retention_in_days=30` 유지 | 그룹 정리 시점은 QA/사용처 확인 후 별도 결정 |
| `aws_secretsmanager_secret.trial[0]` | HOLD_FOR_QA, 현재 삭제 예약 없음 | 재사용·관리자 검토 `2026-11-20T09:00:00Z`; 임시 보존 검토 경계 `2026-11-27T09:00:00Z` |
| `aws_lambda_function.sender[0]` | DELETED, 기본 생성 0개 | 재생성하지 않음. 별도 시험 승인 전 false |
| `aws_lambda_function_event_invoke_config.sender[0]` | DELETED, 기본 생성 0개 | 동일 |
| `aws_iam_role.sender[0]` | DELETED, 기본 생성 0개 | 동일 |
| `aws_iam_role_policy.sender[0]` | DELETED, 기본 생성 0개 | 동일 |

위 날짜는 PM이 진행 동의한 관리 기준이며, 만료 즉시 삭제하는 예약이 아니다. 추가 원본은 최소 30일 기준과 별도 종료 UTC를 기록한다.
QA 미완료/다른 사용처가 있으면 삭제하지 않고, 연장 필요성을 7일 단위로 검토해 사유·담당·새 UTC를 기록한다. 자동 연장은 없다.
CloudWatch 30일은 이벤트 생성 시점 기준이다. 11/12 이벤트가 12/18까지 남는다는 뜻이 아니며 필요한 Archive 원본·독립 Reader는 별도 2B 인수다.
2B의 기존 고정 VersionId·보존 종료 UTC·권한 범위는 이 2A 표로 변경하지 않는다.

## Terraform 정합화와 적용 동결 해제 조건

1. 이 PR을 검토한다. 기존 8개 주소는 유지하고 Sender 4개만 `provision_trial && provision_sender`로 분리했다. `provision_sender=false` 기본값이며 `enable_delivery=true`에는 두 provisioning 옵션이 모두 필요하다.
2. 보존 입력은 기존의 **정확한 계정·deployment_name·버킷·prefix·Secret 이름**과 `provision_trial=true`, `provision_sender=false`, `enable_delivery=false`, `log_retention_days=30`이다. ZIP은 null/생략 가능하다. example의 합성 계정으로 실제 실행하지 않는다.
3. 별도 승인 작업창에서 backend `labbit-tfstate-ktcloud4-sl / osaka/dr-slack-trial/terraform.tfstate / ap-northeast-2`와 리소스 리전 `ap-northeast-3`, STS 계정 `299311846289`, 최신 commit·입력 SHA·작업 담당을 확인한다. State 원문에는 민감정보가 있으므로 Git/채팅에 게시하지 않는다.
4. State 고정 버전·lineage·serial 및 최신 AWS 상태가 **관리8/삭제4**인지 읽기 전용으로 확인한다. State나 자원이 바뀌었으면 기존 관측을 재사용하지 않는다. 동시 실행을 피하고 기존 잠금을 강제 해제하지 않는다.
5. **전체 실제 plan**의 리소스가 0추가/0변경/0삭제인지 검토한다. 출력 `lambda_name=null`, `sender_provisioned=false` 갱신은 별도 기록한다. Sender 생성·기존8개 교체/삭제·로그 30일 단축·IAM 변경이 나오면 HOLD한다. `-target` 부분 계획이나 `-refresh=false`만으로 실제 정합성을 인수하지 않는다.
6. 11/18 HEAD `a0d6b66` 실제 전체 계획에서 **8개 no-op / 0추가·0변경·0삭제 / Sender 재생성0**을 확인했다. exit 2는 출력 `lambda_name=null`, `sender_provisioned=false` 갱신 때문이다. State VersionId·lineage·serial은 고정 버전 조회로 확인했으며 전후 버전 동일, apply/원격 State 쓰기 없음. 이 관측은 계획 시점에 한정되며 향후 실행 권한이나 동결 해제 승인이 아니다. 저장한 계획은 적용하지 않는다.

주소·count index가 같으므로 **이번 코드 정합화에 import/state mv/state rm은 필요하지 않다.** 실제 8개 보존 구성에서 0자원변경이 확인되기 전에는 apply 동결을 유지한다.
현재는 이미 부재인 4개지만, Sender가 남아 있는 다른 State에 새 기본값을 적용하면 삭제 계획이 생길 수 있다. 범위를 확대 적용하지 않는다.
`provision_trial=false`는 보존 후 정리 버튼이 아니다. 이 입력은 기존 자원 제거 계획을 만들며 버킷·Secret의 prevent_destroy가 이를 차단한다.

## Secret/Webhook 별도 처분 절차

- 현재 구현은 **30일 복구 기간 + prevent_destroy=true** 그대로다. 7일안은 미확정이며 이 PR은 7일로 변경하거나 삭제방지를 해제하지 않는다. 30일 복구 기간은 사용 가능한 상태로 30일 더 보존한다는 뜻이 아니다.
- 폐기 전에 실제 관리자·다른 소비자/데모/재사용 계획·대상 ARN·승인 근거·실행자·작업창을 확인한다. 불명확하면 유지/HOLD한다.
- 미사용과 개별 폐기 승인이 확정되면 **Slack Webhook 폐기 및 결과 확인 → AWS Secret 삭제 예약** 순서를 따른다. Secret만 삭제해도 Slack Webhook이 폐기되는 것은 아니다. 값 자체는 Evidence/Git/로그에 저장하지 않는다.
- Terraform 관리로 삭제할 경우 정확한 Secret에 한정해 삭제방지 해제와 선언 제거를 별도 검토한다. 전체 계획의 다른7개 보존/0 Sender 재생성을 확인하고 승인 후 실행한다. 복구 기간을 7일로 바꾸려면 별도의 명시적 결정과 정확한 삭제 계획이 필요하다. 리소스를 선언에서 없앤 상태에서 기본 복구 기간이 원하는 값으로 유지될 것이라고 추정하지 않는다.
- 콘솔/CLI에서 별도로 삭제 예약한 경우에는 AWS readback의 ARN·DeletedDate·복구 기간/종료 시각과 승인 Receipt를 먼저 확보한다. 다음 apply가 Secret을 복원/재생성하거나 기존 이름과 충돌하지 않도록 코드와 State 처분을 함께 검토한다. **State를 먼저 지우지 않는다.** `state rm`은 실제 자원 삭제나 Webhook 폐기가 아니다.
- 삭제 결과/State 변경은 최신 serial·lineage·변경 전후 주소 목록·지정 Secret만의 처분을 기록하고 검토한다. 강제 삭제/자동 재시도/자동 복원은 하지 않는다. State 원문은 제한된 저장소만 사용한다.

## 비용 확인

향후 약 30일 잔여8개의 **USD 1은 관리 목표**다. 하드캡·이미 확인된 청구액·계정 전체 예산이 아니다. 2B/2C/EKS/RDS는 별도다.

- Purpose/Jira는 Inactive이므로 해당 태그 필터의 0 USD를 근거로 쓰지 않는다. 이번에 비용 태그를 활성화하지 않는다.
- 승인된 읽기 전용 조회 시 리전 `ap-northeast-3` + 서비스별 비용을 먼저 확인하고, 해당 버킷·로그 그룹·Secret의 사용량/자원 목록과 대조한다. 서비스 비용에는 다른 프로젝트 자원이 섞일 수 있다.
- 리소스 단위 비용을 기존 청구자료에서 구분할 수 있을 때만 직접 배부한다. 구분 불가/공유 비용/집계 지연은 **NOT_VERIFIED 또는 배부 추정**으로 표시하며 서비스 전체 금액을 2A 실비용으로 단정하지 않는다.
- 확인 기간 UTC·통화·집계 방식·Estimated 여부·세금/환율 범위·배부 근거와 담당을 기록한다. USD 1 초과가 예상되면 원인·유지 필요성을 재협의하며 자동 삭제로 맞추지 않는다.

11/18 실제 Cost Explorer 조회는 `2026-11-12T00:00:00Z` 이상 `2026-11-18T00:00:00Z` 미만, 오사카 + Secrets Manager/S3/CloudWatch, 서비스·UsageType별 UnblendedCost이다. 모두 Estimated이며 서비스 전체에 다른 자원이 포함된다. 2A 8개 자원의 확정 청구액은 **NOT_VERIFIED**다.
서빈이 11/20 18:00 KST에 재사용/비용을 재확인하고, 11/27 및 이후 7일 단위로 12/18까지 검토한다. USD 1은 잔여 8개 향후 30일 관리 목표이며 이 서비스 합계에 직접 비교하지 않는다. 비용 배부 불가·집계 지연을 명시한 관리 방식은 Jira11234에서 수용됐으며 실제 비용 귀속은 계속 NOT_VERIFIED다.
현재 Secret 1개 보관 단가는 공식 가격 예시 기준 약 USD 0.40/월이며 API·S3·로그 저장/조회 및 세금은 별도다. 이는 소규모 보존의 참고 추정이고 USD 1 미만을 보장하지 않는다. [AWS 가격 원문](https://aws.amazon.com/secrets-manager/pricing/).

Secret은 현재 **추가 전송 없이 보존**하고 11/20 재사용 검토, 11/27 임시 보존 경계에서 QA·다른 사용처·관리자 처분 승인을 확인한다. 기한만으로 폐기/삭제하지 않는다. 앱 관리 권한은 확인했으나 개별 Webhook 폐기와 Secret 값의 URL 대조는 수행하지 않았다.

## 2A-06 최종 인수 체크

코드/Mock 성공은 아래 실제 인수를 대신하지 않는다.

- [x] Jira11231의 PM 진행 동의와 희철·진희 조건, 보존 UTC/비용 목표/별도 처분 경계를 연결
- [x] 실제 State/전체 계획의 관리8·Sender 재생성0 및 예상 외 자원 변경0 근거
- [x] 비용 조회·배부 불가 범위·담당·재확인 시점 정리 — Jira11234에서 관리 방식 수용
- [x] 백서빈 앱 Collaborator 권한과 현재 보존/재사용 검토 일정 정리; 폐기는 별도 승인
- [x] 현재 자원·원본 Evidence와 위 결정/처리 내역에 대한 희철 독립 최종 QA — 정확 HEAD208a114, 제출 자료 대조 범위 PASS_SCOPED

보존 기한이 남았다는 이유로 지금 보존 자원을 삭제할 필요는 없다. **2A-06 최종 QA 인수 완료(PASS_SCOPED)**이며 Secret 재사용·비용 재확인·보존·별도 처분 승인은 후속 관리로 유지한다.
2B 독립 Reader는 별도이며 `REQUIRED_SETTINGS / RUNTIME_PROVENANCE / SERVICE_FUNCTIONS / SINGLE_WRITER = NOT_VERIFIED`,
`execution_gate=HOLD`, `recovery_authorized=false`는 바꾸지 않는다. 실제 DR·RTO/RPO 완료로 표현하지 않는다.
