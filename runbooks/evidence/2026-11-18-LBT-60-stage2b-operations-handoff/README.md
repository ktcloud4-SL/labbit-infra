# Stage 2B 운영 인수용 기존 Evidence 인계

2026-11-18. [최신 희철 QA #11237](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11237)의 후속 요청에 따라 기존 원본 링크를 묶었다. **Reader 지정 원본2건은 최종 PASS_SCOPED**, 전체 운영 인수는 `completeStage2bAccepted=false`다. 이번 작업에서 AWS 조회·변경·업로드·삭제·Slack 전송·담당자 메시지 전송은 하지 않았다.

## 저장소와 실제 관측 자료

대상은 계정299311846289의 Osaka `labbit-osaka-dr-evidence-299311846289-trial01`이다. 2A Slack 버킷과 별개다. 아래 설정은 **11/13 당시 운영자 조회**이며 현재 상태의 새 readback이나 희철의 독립 설정 재조회가 아니다.

| 확인 항목 | 기존 원본 링크 | 범위·한계 |
| --- | --- | --- |
| 위치·소유 계정 검사 | [location](raw/get-bucket-location.json), 각 get 응답의 ExpectedBucketOwner | Osaka, 계정299311846289; 당시 CLI 성공 기록 |
| 버전 관리·암호화 | [versioning](raw/get-bucket-versioning.json), [encryption](raw/get-bucket-encryption.json) | Enabled·기본 AES256. 원본 객체 실제 AES256는 Reader 결과로 별도 대조 |
| 공개 차단·객체 소유 | [public block](raw/get-public-access-block.json), [ownership](raw/get-bucket-ownership-controls.json) | 차단4개 true·BucketOwnerEnforced |
| TLS·조건부 생성 | [bucket policy](raw/get-bucket-policy.json) | 합성/Archive prefix 각각 조건부 생성 Deny. 정책 존재와 실제 모든 거부 동작을 구분 |
| 격리 배포·정합 | [saved plan 요약](raw/plan-review.json), [apply](raw/apply.receipt.json), [후속 plan](raw/after-plan.receipt.json), [16주소](raw/state-addresses.txt) | 16create/0update/0destroy 계획과 apply 성공·당시 후속 exit0. 새 refresh/state 조회 아님 |
| 역할·최소권한 | [Archive trust3](raw/archive-roles.json), [IAM saved-plan 추출5](iam-saved-plan-extract.json), [negative3](raw/readonly-permission-probes.json), [사후 command 연결](raw/readonly-permission-probes.provenance.json) | Collector/Writer admin3, QA admin5. Inline 정책은 계획 추출이며 실제 GetRolePolicy readback이 아님. negative3은 운영자 관측·RequestId/assumed-role 신원 부족 한계 유지 |
| 수집 계보 | [Collector receipt](raw/archive-collector-receipt.json), [collection metadata](raw/archive-collection-metadata.json), [독립 로컬 감사](raw/independent-review.json) | 3stream/10page/15event·Invocation4 관측. 페이지 종료는 지연 유입/기존 만료/전체 로그 완전성 보장이 아님. Collector canonical 표현 해시와 최종 Archive package 해시는 서로 다른 대상 |
| 원본 VersionId·무결성 | [기존 Reader 원본](../2026-11-18-LBT-60-stage2b-reader/raw/LBT60_Stage2B_QA_Result.json), [Archive manifest](../2026-11-18-LBT-60-stage2b-reader/historical/archive-manifest.json), [Synthetic summary](raw/synthetic-summary.json) | 11/18 admin5의 지정2건 2/2. 전체 저장소/운영 인수는 별도 |

정확한 원본별 byte/SHA·출처는 [sources](sources.json), 전체 묶음은 [manifest](manifest.json)를 따른다. 전체 State·plan·로그 원문·credential은 게시하지 않았다. 과거 raw의 `independent_qa_verified=false`·당시 대기 문구는 그대로 두고 현재 판정만 별도 연결한다. Terraform source의 prevent_destroy/force_destroy=false는 코드 보호이며 AWS 관리자 삭제/WORM을 보장하지 않는다.

## 보존·담당·비용 대조

| 항목 | 기존 근거 | 인수 시 확인할 사항 |
| --- | --- | --- |
| Archive 원본 보존 하한 | [manifest](../2026-11-18-LBT-60-stage2b-reader/historical/archive-manifest.json), [11/13 인계](historical/SHUTDOWN-HANDOFF-20261113.md) | 2026-12-13 07:45:20 UTC까지 최소 보존 |
| Synthetic 원본 보존 하한 | [당시 summary](raw/synthetic-summary.json) | 2026-12-13 08:02:44.869184 UTC까지 최소 보존 |
| 수동 보존 관리 | [당시 audit](historical/AUDIT-AND-HANDOFF-20261113.md), [2B 선언 출력](raw/outputs.json) | 최소30일+QA미완료 보존,7일 재검토. 날짜 도래 자동 삭제 아님. 새 버전·연장 사유는 별도 기록 |
| 관리 역할 | [PM 역할 방향 #11216](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11216) | 실행·보관·비용·정리 서빈, 독립QA 희철, Infra영향 진희와 협의, 예산연장·최종처분 PM. per-run 승인·최종예산 수락과 구분 |
| 기존 합산 시험 비용 설계 | [기존 2B Plan](../../inputs/dr-stage2b-storage.plan.json), [배포 출력](raw/outputs.json) | 월 USD5는 원문상 **2A·2B 전용 시험 합산** 설계 관리기준(하드캡 아님). 2B 전용 배분·한도는 미확정. PM에게 범위/배분 최종 확인 요청 |
| 2A 별도 USD1 기준 | [2A 비용 요약](../2026-11-18-LBT-60-stage2a-final-readiness/cost-summary.json), [QA11234](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11234) | 잔여8개 향후30일 관리 목표로 기간/범위가 다름. 합산USD5와 더해 USD6으로 확정하거나 2B 전용예산으로 옮기지 않음. 계정/리전 서비스 합계는 2B 귀속비용 아님 |

원격 State 접근 참조는 기존 `labbit-tfstate-ktcloud4-sl` / `osaka/dr-evidence-storage/terraform.tfstate`, backend region Seoul이다. 2B 원본과 Reader의 Osaka 직접 접근이 확인된 것과 서울 backend 의존성을 분리한다. 이번 인계는 state init/plan/apply 지시가 아니다. 보존 중 enable_archive 해제·trial/collection ID·trust 변경으로 Reader 접근을 없애지 않는다.

## 결정과 최종 인수에 남은 항목

1. **Reader RequestId 2건:** 운영자 확인으로 `NOT_RETAINED`. 희철 QA상 공개된 비차단 추적성 한계로 종결 가능하다. 새 조회로 과거 ID를 복원하지 않는다.
2. **PM 승인 원문·정확 UTC 작업창:** 미확보·사용자 보고만 보존. PM이 이 공백을 인지하고 기존 지정2건 읽기 결과에 대한 사후 범위 한정 예외 수용 여부를 결정해야 한다. 실행 UTC를 승인 창으로 대체하지 않으며 사후 수용을 당시 승인 입증으로 기록하지 않는다.
3. **운영 인수:** 희철이 위 기존 설정·수집 계보·수동보존·담당·비용 근거를 대조해 충분한지 판정한다. 추가 미충족 조건이 있으면 구체적인 Evidence 항목으로 기록한다. PM에게는 기존 2A·2B 합산 월USD5 설계기준과 2A 잔여8개 향후30일 USD1 목표의 적용 관계, 2B 전용 관리금액 배분·보존/담당 기준의 최종 수락도 함께 요청할 준비를 한다.

PM 예외 요청과 희철 인수 요청은 초안 준비만 했고 전송하지 않았다. 승인/예외는 아직 PENDING이다. Reader PASS를 취소하지 않으며, 전체2B false·기존 ReplicaLag FAIL·네 필수 NOT_VERIFIED·HOLD·복구 미승인을 유지한다. Worker 포함 복구 B안의 범위/일정 협의는 별도다.
