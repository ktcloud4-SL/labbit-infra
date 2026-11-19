# Stage 2B · Evidence 보관 시험 준비

**2026-11-19 현재 인수:** [최종 범위 한정 인수표](../evidence/2026-11-19-LBT-60-stage2-scoped-acceptance/README.md)와 Jira11241을 우선한다. 지정 원본 Reader2건과 기존 저장소·보존·권한·계보·운영 관리의 문서화된 한정 QA는 인수됐으며 completeStage2bAccepted=false는 유지한다. 아래 11/12의 미실행·QA 대기 설명은 당시 준비 도구와 계획의 이력이다. 이 문서 갱신은 신규 AWS 실행·전체 IAM 실효·로그 완전성 인수를 뜻하지 않는다.

2026-11-12. 사용자 선택 기준을 반영한 저장소 입력·권한·실패 조건을 정리한다.
**검토 자료이며 실제 저장소 생성·정책/키 변경·업로드·삭제·SFN 실행을 하지 않는다.**
2A 인수를 대행하지 않고 4개 NOT_VERIFIED, HOLD, recovery_authorized=false를 유지한다.

## 현재 근거와 구현 경계

후속 [보관 시험 도구](aws-dr-evidence-storage-tool.md)는 조건부 쓰기·버전/SHA 재확인을
주입 client 함수로 구현하고, CLI에서는 메모리 모의 시험만 수행한다. 신규 자동 테스트25개·모의 case12개이며
실제 AWS client/업로드 실행 경로는 제공하지 않는다. 아래 실제 시험 항목은 여전히 미실행이다.

[2A 종료 후 읽기 전용 조회](../evidence/2026-11-12-LBT-60-slack-closure-readonly/README.md)에서
시험 S3의 SSE-S3·버전관리·공개차단을 확인했다. Lifecycle과 Object Lock 설정은 없고 자동 정리도 없다.
이는 2A 버킷의 상태이며 **정식 2B 저장소 채택·불변 보관·서울 장애 중 독립 접근성 인수 근거가 아니다.**

기존 `aws/terraform/environments/osaka/dr-precheck/main.tf`는 **기존 버킷을 입력받는 consumer**다.
버킷/CMK 생성·bucket policy·보존/삭제 정책은 이 root가 만들지 않는다. `S3Store.put_once`는
IfNoneMatch="*"와 읽기 재확인을 사용하지만, runtime IAM의 PutObject Allow만으로 다른 호출의 무조건 쓰기를 막지는 않는다.
저장소 정책의 강제 수준과 writer/reader 최소권한을 별도로 검토해야 한다.

AWS는 [bucket policy로 조건부 쓰기 강제](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html)를
지원한다. [If-None-Match의 동작](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)은
현재 key 존재 여부와 경합의 영향을 받는다. 버전관리나 앱의 header만으로 WORM/삭제 방지까지 인수하지 않는다.
Object Lock이 필요하면 보존/삭제 제약과 비용·운영 영향을 별도 결정하고 이번에 자동 활성화하지 않는다.

## 준비한 입력과 결정할 부분

[시험 Plan](../inputs/dr-stage2b-storage.plan.json)은 새 실행 event가 아닌 정적 검토 자료다.
`provision_resources=false`, `execute_storage_writes=false`이고 실제 bucket/Principal/생성·쓰기 승인은 null이다.
`selected_design`에는 전용 S3·SSE-S3·원본 최소30일·월5 USD 관리 상한을 선택했다.
선택은 설계 문서에 한정되며 실제 배포·팀 담당 수락을 승인하지 않는다.
생성할 자원·권한·비용·정리 및 적용 순서는 [별도 배포안](aws-dr-evidence-storage-deployment.md)을 확인한다.
2A 버킷·admin3 권한을 정식 기본값으로 자동 채택하지 않는다.

| 항목 | 제안·준비 | 쓰기 전 확정 |
| --- | --- | --- |
| 대상 | Osaka 계정299311846289, 전용 새 S3·Trial/prefix | 후보 이름 가용성·정확한 소유자·prefix·새 trial_id·독립 state |
| 암호화 | SSE-S3/AES256 선택, 신규 CMK 없음 | 실제 버킷/객체 AES256 확인. KMS 시험은 선택 범위 밖이며 PASS가 아님 |
| 쓰기 보호 | 조건부 생성 bucket policy 강제·재조회·SHA·버전. Object Lock/자동 만료는 도입하지 않음 | 실제 정책·role 구현/검증·생성 승인. 관리자 변조 방지/WORM으로 해석 금지 |
| 권한 | writer/QA reader 분리, prefix 제한·QA 버전 고정 읽기 | 실제 역할 ARN·trust·서울 비의존 경로. admin 성공을 최소권한 인수로 쓰지 않음 |
| 보존 | 최신 버전 생성부터 최소30일·QA 완료/삭제 승인까지 전체 Trial 보존, 미완료시7일마다 검토 | 수락한 Owner·실제 UTC 기한·최종 정리 승인. claim/result 선삭제 금지 |
| 비용 | 2A+2B 전용 월5 USD 관리 상한, 1/3/5 USD 확인/검토/신규시험 중단 | PM 승인·실비용 후속 대조. hard cap 아님. budget/태그 설정은 이번에 변경하지 않음 |
| 독립 접근 | 서울 실행 경로와 분리된 수신/읽기 환경을 준비할 기준 | 희철 또는 지정 검증자의 실제 읽기 identity·시각·SHA 확인은 추후 |

KMS는 선택한 SSE-S3 범위에서 제외하며 성공으로 집계하지 않는다. 향후 KMS 전환은 별도 설계/승인/검증이다.
배포/보관·비용/정리 서빈, 독립QA 희철, 예산연장·삭제승인 광근 PM은 역할 제안이며 수락 참조는 미정이다.
새 IAM/bucket 또는 billing tag 활성화는 설정 변경이므로 배포안 검토 후 실제 실행 승인이 필요하다.

## 실행 순서·실패 조건

Plan의 2B-01~12를 순서대로 사용한다. 이번에는 기대값·원본 필드·기존 오프라인 근거만 준비한다.

1. 계정·소유자·리전·실제 Principal·Plan SHA를 고정한다. 2A의 RUN/notice/claim/result를 시험 쓰기 대상으로 재사용하지 않는다.
2. 승인된 새 prefix의 합성 JSON 1개를 생성 전용으로 올린다. key·VersionId·원본/재조회 SHA를 비교한다.
3. 같은 bytes 재호출과 다른 bytes 충돌을 구분하고 최초 원본과 버전이 보존되는지 확인한다.
4. 조건 없는 쓰기·타 prefix 접근·reader 쓰기 거부는 승인된 전용 합성 대상/Principal로만 시험한다.
   관리자나 실제 원본을 대상으로 광범위 권한을 제거하거나 장애를 주입하지 않는다.
5. 누락·변조·부분 쓰기·응답 유실은 우선 오프라인 copy/Fake로 검증한다. 불명확한 결과는 실제 상태 재조회 후 판단한다.
6. 독립 verifier가 정확한 버전/해시를 대조한다. 이어서 잔여 자원·원본 보존·비용 귀속·정리 Owner/기한을 기록한다.

조회/증거가 없으면 NOT_VERIFIED, 명확한 조건 불일치면 FAIL이다. 둘 다 HOLD이며 원본을 지워 재시도하지 않는다.
스토리지 API 성공도 해당 저장 조건의 근거일 뿐 2C Finalize/DR 승인으로 승격하지 않는다.

## 이미 있는 오프라인 근거와 남은 실환경 범위

| 준비 시나리오 | 기존 자동 테스트 | 실환경 공백 |
| --- | --- | --- |
| 조건부 쓰기·AccessDenied·경합·크기 제한 | test_dr_precheck_executor.LambdaAndStorageTests.test_s3_no_overwrite_access_denied_conflict_and_size_bound | 실제 storage policy와 최소권한 역할의 거부 결과 |
| 원본 삭제·변조 | TasksTests.test_evidence_deleted_or_corrupted_before_review | 실제 보관소에서의 독립 버전/SHA 조회. 원본 훼손 시험은 제외 |
| 부분 Evidence 쓰기 | TasksTests.test_partial_evidence_write_then_retry_is_hold_not_overwrite | 승인된 합성 대상의 장애 시나리오는 후속 |
| 보고서 저장 실패 | TasksTests.test_report_write_failure_does_not_return_success | 실제 실패 주입 미실행 |
| 저장소 미설정/오류·로컬 fallback 금지 | LambdaAndStorageTests.test_missing_storage_or_provider_error_has_no_local_fallback_or_error_leak | 실제 role·네트워크·로그 민감정보 경계 |
| handler 저장 연결 | LambdaAndStorageTests.test_four_real_handlers_with_fresh_store_instances_and_s3_fake | 실제 SFN/Lambda 전체 경로는 2C |

위 테스트는 Fake/로컬이다. 저장소 policy 강제·Object Lock·KMS·독립 Principal 실측을 이미 구현/검증했다고 주장하지 않는다.
현재 consumer가 런타임에서 버전 ID로 읽기를 고정하는 기능을 제공한다고도 가정하지 않는다.
버전 pinning/장기 불변 보관이 필수로 확정되면 별도 구현·회귀 테스트 범위를 정한다.

## 오늘 남기는 상태

현재 비활성 설정·원본4개·보관 설정·비용 조회의 시각 있는 기록은 완료했다.
정식 2B 실행은 선택한 설계의 실제 bucket·policy·권한·Owner/기한·PM 비용 승인 및 생성/쓰기 승인 확정 후다.
별도 storage IaC와 Mock22개는 [전용 root](../../aws/terraform/environments/osaka/dr-evidence-storage/README.md)에 구현했다.
정적 Plan은 여전히 실행 event/승인서가 아니며 실제 저장소 적용·시험 결과는 없다.
희철 독립 QA와 수신 확인은 대기 상태를 유지하며, 이를 대신해 PASS를 기록하지 않는다.
