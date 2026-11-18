# 2A 최종 QA 준비 검토 기록

## 검토 기준과 범위

- 사용자 요청: 희철 최종 QA 전에 실제 전체 계획·관리자·보존/비용 자료를 갖춘다. 읽기 전용 AWS 허용, 다른 작업 영향 변경은 선행 고지. 이번 apply/삭제/전송 승인 없음.
- repo `ktcloud4-SL/labbit-infra`, branch `codex/docs/LBT-60-dr-stage2-preparation`, PR #56 Draft.
- base `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`, 시작/tested HEAD `a0d6b6628c0d8561cc4c113f463ef7a81010f6e8`. 시작 tracked clean, 원격 main/branch 일치 확인.
- 새 delta는 보존 Runbook·바이트 보존 속성·이 Evidence/오프라인 validator뿐이다. 실제 계획에서 사용한 Terraform 소스는 변경하지 않았다. 실행 소스 SHA는 raw/source와 plan-summary로 연결한다.
- 전체 PR 변경 inventory는 validation.json에 기록한다. 이전 230개 범위는 직전 reconciliation audit/검증을 상속하고 SHA 보존 대조한다. 누적 코드 전체를 이 증분에서 다시 실행/심층 리뷰한 것은 아니다.
- 전체 State/plan JSON/바이너리는 ignored 사용자 전용 폴더에만 보관한다. manifest는 공유 가능한 선택 응답/출력/직접 UI 관측 기록의 SHA이다.

## SSOT와 수정 전 상태

PRE_MERGE_AUDIT.md 전문·CONTRIBUTING, Jira LBT-60 최신11230/11231 및 Confluence62881813 **v10**을 직접 읽었다. 11/18 이번 최종 검토에서도 재조회했으며 원격 main 변화 없음.
Jira11231은 PM 운영 기준 진행 동의 USER_RELAYED이며 처분/권한/DR GO 승인이 아니다. 사용자 전달 진희 조건은 현재 코드의 Sender 분리·Secret30일/삭제방지 유지·태그 대신 리전/서비스 비용 확인으로 연결한다.
HTTP/Connector/Realtime/DB/runtime/Backend 계약 소스는 이번 delta가 자료 검증뿐이라 적용 변경 없음. 기존 Sender/Archive/SFN 구현·실 DR Gate는 변경하지 않는다.

검토 시작 때 **추가 코드 결함은 확인하지 못했다.** 기존 자료가 실제 plan·SlackOwner·실비용 미확인이라고 표시한 것은 당시 범위에 맞는 제한이었다. 사용자에게 새 관측과 서비스 비용 귀속 한계를 먼저 보고한 뒤 Runbook의 현재 상태만 갱신했다. 이전 실행 Evidence는 소급 수정하지 않았다.

독립 리뷰 F-2AF-01 / P3: 초안 `retention-decision.json:7`의 QA 성명이 `정희철`로 잘못 기재됐다. Jira11230/11231 author는 `박희철`이므로 담당자 추적이 불일치한다. 직접 Jira 재조회 과정에서 builder/JSON을 먼저 정정했고 독립 리뷰도 같은 오타를 지적했다. 성명 정합 검사를 추가하고 manifest/검증 자료를 재생성한다. 앱/권한/비용/실제 AWS 변경과 무관한 메타데이터 결함이며 해결 후 재검증 대상이다.

| 추적 요구사항 | 구현/자료 | 자동 검사 | 실제 관측/한계 |
| --- | --- | --- | --- |
| 삭제4 재생성 금지·8보존 / Jira11230·진희 | 변경 없는 a0d6b66 main.tf, raw/source·plan-summary | 정확8주소/no-op·Sender0·출력만 변경 | 실제 refresh 전체 plan, exit2. Apply 없음 |
| State 고정/민감 원문 비게시 | pinned-summary·전후/최종 HEAD | Version/ETag/크기/시각·lineage/serial6·주소 동일 | fixedVersion GET을 메모리에서 요약; no-lock 관측, 모든 동시성 배제는 불가 |
| 로그30일·Secret 보존 | 새 metadata | 정확그룹/30일·DeletedDate 없음 | 신규 읽기 전용 조회. 원본 이벤트/4객체 바이트 재수집 아님 |
| 실제 앱 관리 주체 | slack-app-observation | app/workspace/user/관측과 미실행 경계 | 인증된 UI Collaborators에 백서빈, edit/delete 설명. 개별 Webhook 폐기/URL대조 미검증 |
| PM 보존 UTC/담당·재사용 | retention-decision·Runbook | 날짜/4NV/HOLD/처분 없음 | 기존 PM 동의와 사용자 요청 범위. 11/20 재검토·폐기별도승인 |
| 비용 관리 / Jira11231·진희 | cost-usage/tags/summary | 원문 Decimal합계·페이지·Estimated·귀속한계 | 실제 CE 3서비스 조회, 2A 개별 실비용 NOT_VERIFIED. QA의 관리방식 수용 필요 |
| 안전경계·후속분리 | README·decision | BLOCKED/HOLD/4NV/false | 2B 독립 Reader와 실제 DR를 인수하지 않음 |

## 실패·보안·수명주기

- 전체 계획에 target/refresh=false를 사용하지 않았다. 별도 TF_DATA_DIR·정확 입력·AWS신원 확인 후 실행, 8no-op을 검토하고 output change를 숨기지 않는다. 이전 state에는 stale Lambda명 출력이 남아 있으나 이를 실제 Lambda 존재로 해석하지 않는다.
- 계획은 -lock=false이므로 원격 lock 쓰기 없음. 잠금 전후404/State버전stable은 관측 범위이며 동시 작업을 절대 배제하지 않는다. savedplan은 향후 apply 금지, 실제 변경에는 새 계획/작업창 필요.
- 전체 State 원문은 GET body 메모리에서만 파싱·게시금지. Terraform 자체의 제한된 로컬 plan에는 민감값 가능성이 있어 공유하지 않는다. Secret value/GetSecretValue·웹훅 URL 추출·송신 없음.
- 앱 Collaborator는 직접 UI에서 확인했다. UI 추가 접근 차단을 숨기지 않고 개별 Webhook revoke 미검증을 명시한다. 현재 보존/재사용 검토 책임과 향후 실제 폐기 승인은 구분한다.
- 비용은 3서비스 전체 합계이므로 다른 로그/Secret/버킷 사용을 2A로 귀속시키지 않는다. 현재 11/18 당일 및 Estimated 데이터는 확정 정산이 아니다. 페이지 없음 확인, 단가참고와 완전한30일견적은 구분. USD1을 하드캡이나 삭제조건으로 사용하지 않는다.
- 현재보존 유지·기한은 검토시점이며 자동삭제없음. Secret30일 복구·prevent_destroy/로그30/S3보호를 변경하지 않는다. 삭제4조직 인수는 기존 PM기준/처리Evidence를 최종QA가대조하고 과거 승인원문을 새로 만들어내지 않는다.
- 읽기전용조회도 소액API비용은 가능하다. IAM/공용설정/DB/DNS/서비스가동상태 변경 없음.

## 검증 구분

- **실환경**: AWS STS, 원격 State/lock HEAD, init(S3 read)/전체 refresh plan/show, 고정 State Version GET 요약, Secret/로그 metadata, CE서비스목록/비용/태그. 계획은8no-op/출력update이며 apply0/외부send0이다.
- **오프라인**: validate.py로 게시 artifact SHA/크기·정확주소/상태/계획출력·비용합계·페이지·관측한계/안전값 확인. 검사 수는 verification.json 기록이며 런타임 테스트 수가 아니다.
- **기존 source CI**: a0d6b66 [44243635036](https://github.com/ktcloud4-SL/labbit-infra/actions/runs/44243635036) Linux/Windows 성공. Linux506 total 중 Windows전용4skip, contract138, TF10+15+42. 이번 문서/자료 delta에서 이를 새 동작시험이라고 합산하지 않는다. 새 HEAD CI는 게시 후 별도 확인.
- **미실행**: Apply/원격State쓰기/Secret값/권한변경/삭제/Slack송신/개별Webhook폐기/2B독립S3Reader/DR전환/RTO/RPO. 기존원본바이트/채널수신을 이번에 재검증한 것으로 기록하지 않는다.
- **재현 한계**: 자격증명과 전체State/plan은 공개되지 않는다. README에 비민감 입력/명령/버전/도구 및 경로 대체 절차를 제공한다. UI관측은 실행자 기록이지 희철 독립접근 증명이 아니다.

## 독립 검토와 최종 경계

reviewer `/root/review_stage2a_reconciliation`가 AWS를 새로 호출하지 않고 별도 검토했다. 게시 raw18 JSON+plan.log가 제한 로컬 원본과 바이트 동일하고 실제 show JSON의 actions/output 및 plan 바이너리 SHA가 게시 요약과 같음을 확인했다. 고정 GET 요약/3개 State HEAD/비용 합계·혼합 귀속 한계도 대조했다. UI는 부모가 읽은 관측 receipt를 검토했으며 reviewer가 Slack에 직접 접근한 것은 아니다. 담당자 성명 finding을 수정하고 validator/누적 inventory/링크를 다시 확인한다. 독립 최종 인수 담당은 희철이며 이 reviewer가 대신하지 않는다.

독립 최종 결과 **PASS_SCOPED / 추가 차단 finding 없음**. reviewer가 validator **74 PASS**, 누적257개(자기파일포함258개) SHA/크기 불일치0·관련 링크오류0·Terraform tested source4개 불변을 확인했다. 성명 finding 해결/회귀도 확인했다. 부모의 누적 자료 검사267개는 런타임 시험이 아니며 독립74개와 합산하지 않는다.

로컬 전체 inventory 검사 helper 최초 실행에서 Windows 기본 cp949로 UTF-8 메타데이터를 읽어 실패했다. UTF-8을 명시한 뒤 재실행했다. 제품/AWS 조회·계획 실패가 아니며 실패를 성공 숫자에 포함하지 않는다.

최종 QA에 넘길 준비 자료 범위이며 **2A-06 BLOCKED_PENDING_FINAL_QA / 2B 별도 / 4NOT_VERIFIED / HOLD / recovery_authorized=false** 유지. 비용 귀속 불가 및 개별 Webhook 미실행을 포함한 관리방식 수용 여부는 최종 QA가 판단한다. 성공/완료로 미리 승격하지 않는다.
