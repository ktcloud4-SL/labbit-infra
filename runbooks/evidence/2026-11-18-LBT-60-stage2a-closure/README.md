# 2026-11-18 · Stage 2A 종료·보존 인수 자료

## 현재 판정

### 코드 정합화·협의 상태 후속 갱신

기존 `raw/`·`historical/`·verification/validation은 아래 실제 조회 당시 원본으로 유지한다.
그 뒤 [Jira11230](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11230)에서 제출 자료 정합 PASS_SCOPED,
[Jira11231](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11231)·[Confluence62881813v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813)에서 **PM 운영안 진행 동의(사용자 전달)**가 기록됐다.
따라서 아래의 과거12/13 제안·PM문의 대기 설명은 당시 이력이며 현재 운영 기준은 [최신 보존·정리 절차](../../operations/aws-dr-slack-retention.md)를 우선한다.
S3 `2026-12-18T09:00:00Z`, 로그30일, Secret검토11/20T09Z·임시보존11/27T09Z, USD1 관리 목표를 구분해 기록했다.
진희의 사용자 전달 검토 조건을 반영해 Sender를 별도 기본false 옵션으로 분리하고 기존8개 주소·Secret30일 복구/삭제방지를 유지한다.
7일 Secret 삭제 예약은 미확정이며 실제 적용/폐기는 하지 않는다. 새 검증 범위는 [코드 정합화 audit](../2026-11-18-LBT-60-stage2a-reconciliation/audit.md)다.
기존 자료검사168개는 **갱신 전 문서/제출 Evidence 검증 이력**으로, 새 코드 테스트 결과로 재사용하지 않는다.
이번 수정은 실제 State/전체 계획을 재검증하지 않았으므로 적용 동결과 **2A-06 BLOCKED / 2B 독립 Reader 별도 / DR HOLD**를 유지한다.

### 아래는 11/18 오전 실제 조회·제출 당시 기록

**2A-03 PASS_SCOPED / 2A-06 BLOCKED / 전체 DR HOLD.** 실행자가 실제 AWS를 새로 읽어 확인한 자료다. 희철의 독립 QA 인수, PM 비용/보존 승인 또는 2B Reader 실측 결과를 대신하지 않는다.

**공유 준비 후 수신한 희철 회신(사용자 전달):** 11/12 PM 답변으로 역할 분담·필요한 Evidence30일·CloudWatch30일 권고·Infra/DR/진희 협의 지시를 재확인했다. 자원별 보존 종료 UTC와 구체적 비용 기준은 별도 확정되지 않았다고 명시했고, 이번 Evidence/처리표를 받으면 독립 QA를 진행하겠다고 답했다. 따라서 기존 PM 답변을 다시 기다리는 상태가 아니라 **확인된 방향 아래 세부 보존/비용 결정 및 이번 증분 QA 인수 대기**다. 회신의 메신저 원본을 이번에 직접 조회한 것은 아니다.

- 기준 소스: Infra PR #56 HEAD `649b7efe2ca315de6228638a5e3cf5e2866f785d` / main `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`.
- 신원: Windows 작업 PC, AWS CLI `labbit-admin3`, 계정 `299311846289`, IAM `admin3`. 인증 성공 후 읽기 전용 조회만 수행했다.
- 실제 조회: **2026-11-18 01:08:59~01:10:13 UTC (10:08:59~10:10:13 KST)**. 정확한 개별 시작/종료는 `raw/*.json`을 우선한다.
- CLI 읽기 호출 28건: 성공22, 명시적 미존재/미설정6. CLI 자동 페이지 조회가 있으므로 실제 AWS HTTP 요청 수와 동일하다고 주장하지 않는다.
- Lambda Invoke·Slack 전송·Secret 값 조회·AWS 리소스/권한/보존 설정 변경·S3 업로드·삭제 **0회**. AWS 조회에는 통상 API/로그 조회 과금이 발생할 수 있다.

## 실제 조회 결과

| 항목 | 오늘 확인한 사실 | 판정 범위 |
| --- | --- | --- |
| 삭제4개 | 정확한 이름의 Lambda/EventInvokeConfig는 ResourceNotFoundException, Role/Inline Policy는 NoSuchEntity. 11/13 `apply`: 0추가/0변경/4삭제와 일치 | **현재 부재** 확인. 승인자가 누구였는지/팀 최종 처분 승인 여부는 API 부재 응답으로 증명하지 않음 |
| 원격 State | `labbit-tfstate-ktcloud4-sl / osaka/dr-slack-trial/terraform.tfstate`, 서울 S3. 관리8개, serial6, 마지막 갱신11/13 08:52:04Z | 2A State에 한정. 2C `osaka/dr-precheck/` State 이관/잠금 검증 아님 |
| S3 보호 | 오사카, BucketOwnerEnforced, 공개차단4종 true, TLS강제 Deny, IsPublic=false, 버전관리 Enabled, AES256 | 관리자 삭제 방지/WORM·모든 Principal의 유효권한 증명 아님 |
| S3 원본 | manifest/notice/claim/result 4버전, 총1,672bytes, DeleteMarker0. 각 고정 VersionId GET의 SHA256가 기존11/12 원본과 4/4 일치 | admin3 실행자의 재조회. 별도 admin5 QA Reader 검증으로 합산하지 않음 |
| Secret | 동일 ARN, AWSCURRENT1개, DeletedDate없음 | 메타데이터만 조회. 값·Webhook 유효성/폐기 상태 미검증 |
| CloudWatch | 정확한 LogGroup의 retentionInDays30, storedBytes1848, 스트림3개 | 30일은 이벤트별 보존 설정. 지금부터 모든 로그가 새로30일 연장된 것이 아님 |
| 11/12 이벤트 잔존 | 02:00~02:30Z 조회 이벤트15개·스트림3개, START/END/REPORT 각4개, CLI 결과에 잔여 nextToken없음 | 조회된 창의 잔존만 입증. 지연 유입·유실까지 포함한 절대 완전성/원격 Archive 독립 인수 아님 |
| Lifecycle/Object Lock | 명시적 NoSuchLifecycleConfiguration / ObjectLockConfigurationNotFoundError | AccessDenied를 미설정으로 취급하지 않음. 자동삭제/강제보존 없음 |
| 비용 | Purpose/Jira 배분 태그 모두 Inactive. 11/12~11/17 Osaka+Purpose 필터 CE는 모두0USD/Estimated=true | **실제 2A 비용 NOT_VERIFIED**. 0달러·예산 준수 확정 금지 |

원본 본문은 재게시하지 않고 GET 메타데이터와 바이트 크기·SHA만 기록한다. 로그 메시지도 재게시하지 않는다. CLI 응답은 SDK의 HTTP wire 원본이 아니며 AWS RequestId가 수집되지 않았다. State 원문에는 민감정보가 있을 수 있어 메모리에서 관리 주소·serial·lineage·SHA만 추출했고 원문 파일을 이 묶음에 보관하지 않았다. State HEAD와 최신 GET은 근접한 별도 조회이며 GET을 HEAD의 VersionId에 고정하지 않았으므로 둘의 원자적 동일 버전을 별도로 보증하지 않는다.

## 12개 자원 처리표

아래의 실행/보관 실무 담당은 Jira11218의 PM 역할 분담 수락에 따라 **서빈**, 독립 QA는 **희철**이다. 최종 비용·보존 기한·자원별 처분 승인은 API 조회와 별도로 **광근 PM/관련 담당자 근거 확인 필요**다. 임의로 승인을 채우지 않았다.

| Terraform 주소 | 현재 확인 | 처리 기록·제안 | 담당/기한/승인 |
| --- | --- | --- | --- |
| aws_s3_bucket.trial[0] | 존재 | KEEP: 원본4개 버전 유지 | 서빈; 최종 UTC기한·비용 승인 미확정 |
| aws_s3_bucket_ownership_controls.trial[0] | BucketOwnerEnforced | KEEP: 소유권 보호 | 같은 버킷 보존 범위, 동일 미확정 |
| aws_s3_bucket_policy.trial[0] | RequireTLS | KEEP: TLS강제 | 같은 버킷 보존 범위, 동일 미확정 |
| aws_s3_bucket_public_access_block.trial[0] | 4종 true | KEEP: 공개차단 | 같은 버킷 보존 범위, 동일 미확정 |
| aws_s3_bucket_server_side_encryption_configuration.trial[0] | AES256 | KEEP: 암호화 | 같은 버킷 보존 범위, 동일 미확정 |
| aws_s3_bucket_versioning.trial[0] | Enabled | KEEP: 버전 유지 | 같은 버킷 보존 범위, 동일 미확정 |
| aws_cloudwatch_log_group.trial[0] | retention30·15이벤트 | KEEP: 30일 설정 유지 | 서빈; 그룹 정리 기한은 별도. 11/12 이벤트는 이 설정상12/12 전후부터 만료 가능 |
| aws_secretsmanager_secret.trial[0] | AWSCURRENT, 삭제예약없음 | HOLD_FOR_QA: 재사용/폐기 결정 전 유지 | 서빈 보관; 실제 Webhook 관리자·폐기 주체·기한 확인 필요 |
| aws_lambda_function.sender[0] | 명시적 미존재 | DELETED: 11/13 apply 기록 | 당시 사용자 서비스 종료·필요 외 삭제 지시; 조직 최종 승인 원문은 미인수 |
| aws_lambda_function_event_invoke_config.sender[0] | 명시적 미존재 | DELETED: 동일4삭제 | 동일 |
| aws_iam_role.sender[0] | NoSuchEntity | DELETED: 동일4삭제 | 동일 |
| aws_iam_role_policy.sender[0] | 부모Role NoSuchEntity | DELETED: 동일4삭제 | 동일. 현재 부모Role 부재와 과거 삭제 로그를 함께 사용 |

따라서 과거 **KEEP7 / HOLD1 / DELETE_PROPOSAL4**는 오늘 **보존7 / HOLD1 / 삭제 실측4**로 구분한다. 삭제 기록의 `-target` 경고와 당시 output에 남은 lambda_name은 보존했다. 과거 output 문자열이 현재 함수의 존재를 뜻하지 않으며, 전체 Terraform no-change plan을 새로 수행한 것은 아니다.

## 비용·보존 최종 결정용 안건

이미 정해진 방향은 다시 승인 요청하지 않는다. Confluence62881813v8의 **「2026-11-12 · 광근 PM 후속 결정」**에는 역할 분담 수락, **필요한 Evidence에 한한30일 보존 방향**, CloudWatch30일 권고와 Infra·DR팀·진희님의 자원별 처리 협의 지시가 기록돼 있다. 현재30일 로그 설정도 오늘 확인했다. 아래에서 미확정으로 두는 것은 구체적인 최종 자원 목록/UTC/금액·비용 근거 및 협의 결과다. [댓글64782338](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813?focusedCommentId=64782338)과 최신 Jira11229에는 그 인수가 아직 BLOCKED다.

**결정 문의 담당:** 사용자가 앞서 전달한 희철의 회신에 “담당·비용·보존 기한에 대해서는 광근님께 결정 요청드리겠습니다”라고 명시돼 있다. 따라서 PM 결정 문의는 **희철의 기존 진행 건**으로 두며 서빈에게 같은 결정을 다시 요청하거나 PM에 중복 문의하지 않는다. 서빈은 아래 처리표/실제 원본을 준비하고, 희철이 취합한 답변의 정확한 범위·UTC·금액·근거를 연결한다. 해당 사적 회신은 사용자 제공 근거이며 이번에 메신저 원문을 직접 재조회한 것은 아니다.

1. **최종 보존 UTC/담당:** 필요한 원본30일 보존 방향과 서빈 담당을 바탕으로, 2A S3 원본은 적어도 기존2B 인계의 최장 보존 경계 `2026-12-13T08:02:44.869184Z`까지 유지하는 안을 제안한다. 이 **정확한2A 날짜는 신규 제안**이며 2B 정책을 자동 상속하거나 승인된 날짜로 취급하지 않는다. QA 미완료 시 7일마다 재검토하고 자동 삭제하지 않는다.
2. **CloudWatch:** 현재30일 설정은 변경하지 않는다. 11/12 원본의 장기 보관 근거는 별도2B Archive/독립 Reader 인수와 연결한다. 그룹 유지와 이벤트30일 보존은 다르므로 S3 보존 종료일까지 CloudWatch 이벤트가 남는다고 약속하지 않는다.
3. **Secret/Webhook:** 2C 재사용 여부와 실제 Webhook 관리자가 확정되기 전에는 보존한다. `2026-11-20T09:00:00Z`(금요일18시KST)에 재사용·회전·폐기 여부를 검토하는 안이다. 검토일은 삭제일/자동 폐기 승인이 아니다. AWS Secret 삭제와 Slack Webhook 폐기는 별도다.
4. **비용:** 위8개 보존 범위에 대해 향후 약30일 **1USD를 검토 상한 후보**로 제안하되, 청구액 검증/하드캡/PM승인이 아니다. AWS 공개 요금 예시의 Secret1개 월0.40USD 외에 S3·로그·요청·조회·세금/환율 등이 있으며, 추가 쓰기·호출·새 자원은 포함하지 않는다. 실제 합계 견적과 과거 사용 비용은 미확정이다. [$0.40 예시](https://aws.amazon.com/secrets-manager/pricing/).
5. **비용 배부:** 현재 비활성 태그 필터의0USD는 실비용 근거로 인수하지 않는다. Billing 담당이 기존 청구자료로 배부할지/비용 태그를 활성화할지 결정해야 한다. 활성화는 같은 TagKey 전체에 영향을 주는 계정 설정이므로 이번에 변경하지 않았다. [AWS 비용 태그 설명](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/activating-tags.html).
6. **2A-06 최종 인수:** 희철이 기존 문의에서 받은 PM·담당자 수락/UTC·금액·비용 확인 자료를 이 처리표와 연결한 뒤 최종 QA를 받는다. 현재 API/원본 확인을 통과했더라도 **2A 전체 완료로 바꾸지 않는다**.

## 후속 작업과 영향

- 현재 결과를 인수 자료로 정리하는 데 실제 AWS 변경은 필요하지 않았다. 서울 서비스·2C Step Functions·기존 Slack 연동 설정은 건드리지 않았다.
- 비용 태그 활성화, Secret 삭제/회전, 로그 retention 변경, 버킷 삭제/정책/IAM 변경 또는 Sender 재배포가 필요해지면 구체적인 변경·영향을 먼저 알리고 진행한다. 이 문서는 해당 실행 승인이 아니다.
- 기존 `aws/terraform/environments/osaka/dr-slack-trial/main.tf`는 생성12개를 선언한다. 현재8개 상태에 과거 tfvars로 apply하면 Sender4개를 재생성할 수 있어 **그대로 적용하지 않는다**. 이번에 Terraform 코드/State를 고치거나 plan/apply하지 않았다.
- 2B의 두 Reader Role에 의한 고정 VersionId 독립 검증은 희철 담당의 별도 후속 작업이다. 오늘 admin3의2A GET을 그 검증으로 대체하지 않는다.
- **REQUIRED_SETTINGS / RUNTIME_PROVENANCE / SERVICE_FUNCTIONS / SINGLE_WRITER = NOT_VERIFIED; execution_gate=HOLD; recovery_authorized=false** 유지. 2C실조회/복구·RTO/RPO 증거는 추가하지 않았다.

## 근거

- [Jira11217 Slack 독립 수신](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11217)
- [Jira11218 역할 분담·남은 승인](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11218)
- [Jira11229 최신 PR56 QA/2A-06 BLOCKED](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11229)
- [Confluence62881813 v8](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813): 11/18 현재 QA인수 기준. 당시12자원 최종 상태 미인수와 이번 제출을 구분한다.
- [11/12 종료 원본](../2026-11-12-LBT-60-slack-closure-readonly/README.md), [11/13 삭제4개 apply 로그](historical/delete4-apply.log), [오늘 비민감 조회 응답](raw/index.json), [검토·추적성](audit.md), [파일 무결성](validation.json).
