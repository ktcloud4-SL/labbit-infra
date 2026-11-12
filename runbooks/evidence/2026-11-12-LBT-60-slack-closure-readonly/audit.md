# LBT-60 · 독립 QA 대기 중 실행자 후속 작업 audit

2026-11-12 KST. 사용자는 희철 확인 범위를 제외한 작업 진행을 요청했다.
이번 범위는 **현재 상태 읽기·보존/비용 공백 확인·2B 정적 시험 준비**다. 이전 송신 시험을 재실행하거나 독립 인수를 대행하지 않는다.
사용자 PRE_MERGE_AUDIT.md 전체·repo CONTRIBUTING을 다시 읽었다.

## 기준·전체 변경과 자료

- base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `d0cd965ac4f8a0c857c4721bcdfc89064675ac65`, 기존 Draft PR56.
- base→parent 전체49파일과 이번 staged/unstaged/untracked 후속 변경을 검토한다. 동반 validation은 파일별 목적·SHA를 기록한다.
  validation 자기 자신만 self-hash에서 제외하며 최종 PR HEAD는 Git으로 식별한다. ignored 수집/검증 helper 역할·해시도 기록한다.
- 기존 trial/index/receipt·11/11 및 11/12 게시 audit/validation은 과거 상태를 고정한 원본이다.
  그 inventory의 해시를 새 상태로 재작성하지 않고 이번 inventory를 새 기준으로 추가한다.
- runtime12파일·TF HCL/IAM/ASL/기존 test/dependency 변경0. 제품 HTTP/Connector/Realtime/DB/schema/runtime 계약 변경은 적용 대상 아님.
  새 runbook/Plan은 consumer가 읽는 event/승인서가 아니다. S3Store/IAM/bucket 경계를 확인하고 문서화했다.
- 최신 Jira LBT-60 본문·댓글11212까지, Confluence62881813 v2를 직접 재조회했다. PM G5/G6/공식RTO/RPO·독립QA 범위를 인수하지 않는다.
  공식 AWS 조건부 쓰기/강제·Billing 태그 문서를 직접 조회해 runbook에 연결했다. 조직 승인을 새로 추정하지 않았다.

## 추적성

| 요구사항·근거 | 구현/게시 경계 | 이번 검증·실환경 근거 | 공백·판정 |
| --- | --- | --- | --- |
| 희철 독립 판정 제외, 사용자 후속 요청 | Plan.independent_qa_acceptance/PENDING·snapshot.independent_qa·README | 기존 4NV/HOLD 보존, 새 Invoke/Slack0 | 지정 수신자·독립QA·2A 전체 인수 대기 |
| 2A-05 현재 전송 비활성·수집 UTC | snapshot.calls lambda:GetFunctionConfiguration | 실제 02:28:59Z 조회 구간, delivery_enabled=false, 코드SHA 불변 | 과거 stop readback UTC를 소급 보완한 것 아님, 외부 무접근 추적도 아님 |
| 2A-06 보존·원본 무결성 | version inventory + GetObjectVersion4·Secret metadata·Logs | 4버전/1672bytes·delete marker0·원본SHA일치, 로그7일, SecretAWSCURRENT | 현재 지정 prefix만 확인. 보존/폐기 Owner·기한은 미정 |
| 2A-06 비용 확인 상태 | snapshot CE tag/query + README | actual20 reads 내 ListCostAllocationTags/GetCostAndUsage 성공 | tag Inactive + Estimated0USD는 실비용0 근거 아님. 비용/상한 NOT_VERIFIED |
| 2B 사전 준비, 기존 first-read/Plan 후속 | dr-stage2b-storage.plan.json·storage trial runbook |12case·필수 입력·권한/실패·Evidence 필드/승인null·실행false 정적 검증 | 실제 bucket/Principal/암호화/보호수준·정책/생성/쓰기 미정·미실행 |
| 조건부 쓰기·원본 손상·부분 실패 | 기존 storage.py put_once/get·executor tests·25선별 테스트 | Fake S3 deny/conflict/size·변조·부분쓰기·보고서실패·fallback금지·Slack18 PASS | 실제 policy 강제/KMS/독립 접근은 미검증, 모의 결과를 실측으로 합산하지 않음 |
| 안전한 Evidence 공유 | snapshot field allowlist·원본 trial 불변·.gitattributes | privatepath/webhook/credential/permalink scan·해시·timestamp·링크 검증 | hash는 공급자 서명 아님. snapshot은 전체 raw SDK 응답이 아닌 추출본 |

## Findings·최초 실패·잔여 공백

확인된 제품 코드 결함은 없다. 다음은 구현 결함으로 승격하지 않고 사용자에게 보고한 준비/관측 공백이다.

| ID | 위치·조건·영향 | 대응·검증 |
| --- | --- | --- |
| GAP-2B | parent aws/terraform/environments/osaka/dr-precheck/main.tf:95의 existing bucket data source와 storage.py:83의 IfNoneMatch 사용 | consumer가 버킷/정책을 생성하지 않고 IAM Allow가 무조건 쓰기를 막지 않는 경계를 수정 전 사용자 보고. 실제 정책을 임의 변경하지 않고 정적 준비 Plan12case에 포함 |
| GAP-COST | snapshot CE2행, 비용0 반환/태그Inactive | 수정 전 사용자 보고. 실비용 NOT_VERIFIED 및 별도 billing 활성화/예산 결정 필요 표시. billing 설정 변경0 |
| OBS-02 | snapshot.calls의 lifecycle/ObjectLock 미설정2행 | reviewer가 request ID 누락 확인. 수정 전 보고 후 README에 code·시각만 있음 표시. 원본 보정/과거ID 추정/재조회0 |

조회 helper의 최초 SDK profile 인증은 MissingDependencyException으로 STS guard에서 중단됐다.
CLI 로그인은 유효했다. AWS CLI가 처리한 profile credential을 **subprocess captured bytes→메모리 내 Session**으로만 사용한 후 조회했다.
키/토큰을 인자·env·파일·출력·Git에 넣지 않았다. 새 dependency 설치나 credential 설정 변경은 하지 않았다.
초기 파일 탐색에서 별도 variables.tf/deployment.tftest.hcl이 없었고 PowerShell literal glob 검색이 실패했다.
main.tf/실제 offline.tftest.hcl과 rg -g 검색으로 바로잡았다. 이를 코드/자동 테스트 실패로 집계하지 않는다.

## 보안·수명주기·실패 분석

- 실제 AWS20개는 읽기만 허용된 API다. Secret 값 조회·Lambda Invoke·Slack POST·S3쓰기/삭제·IAM/billing/키/로그 설정 변경0.
  safe code만 저장하고 provider 원문 예외·환경 변수·Secret 값은 보존하지 않는다. 성공 응답 request ID와 시각을 보존한다.
- 정확한 account guard 후 전용 리소스를 조회했다. S3 ExpectedBucketOwner를 넣고 지정 prefix 목록의 IsTruncated=false를 확인했다.
  VersionId를 지정한4개 읽기의 바이트 수/해시를 비교하며, 최대1MiB까지만 읽고 Body를 닫는다.
- Lifecycle/Object Lock은 명시적 미설정 code다. 일반 AccessDenied/timeout을 미설정으로 취급하지 않는다.
  2B에서 보관수준을 선택하기 전 버전관리=불변성, KMS선택미정=N/A/PASS로 치환하지 않는다.
- 비용 태그 비활성/당일Estimated·scope 한계를 남긴다. 비용 API 조회 자체를 포함한 총 청구액을 0원으로 보증하지 않는다.
- 원본4개는 유지하고 claim/result 삭제나 재전송은 하지 않는다. 잔여12개 리소스는 앞선 TF관리 목록 기준이며
  이번20조회가 IAM 등12개 모두에 대한 새 drift 검사라고 주장하지 않는다. 비용/보존 Owner·기한·조직 승인 인수는 별도다.
- 실제 S3/Secretmetadata/Lambda config/CE read를 수행했으나 새로운 쓰기/독립identity/KMS/장애주입/서울장애 실험은 안 했다.
  네트워크·VM/session·소켓 lifecycle/동시성 코드 변경은 없음. 기존 storage 실패/부분쓰기 안전 경계는 선별 Fake 테스트로 확인했다.

## 검증·독립 리뷰·판정

기존 LambdaAndStorageTests4개 + TasksTests(변조·부분쓰기·보고서실패)3개 + Slack18개 = **25/25 PASS, skip0**.
기존 runtime322/contract138/TF6+8은 parent d0cd965의 CI43141207788 과거 근거다. 이번 문서/Evidence/Plan 변화에
로컬 전체 테스트를 다시 실행하지 않았으며 원격 새 CI는 별도로 확인한다. 실환경 쓰기/QA 인수는 미실행이다.

독립 reviewer `/root/review_slack_evidence_publication`에게 누적 전체 diff·최신 QA/Jira·consumer 경계·snapshot·Plan과
audit/validation을 재검토했다. OBS-02를 반영하고 누적55파일=inventory54+self제외1, 54개SHA/크기·173점검·
25개테스트로그·README재현·상대링크·credential 검사를 독립 대조했다. reviewer는 저장소 Fake6개도 별도 실행해 PASS/skip0였다.
새 차단 finding은 확인하지 못했다. 마지막 audit/review 문구 갱신 후 inventory 해시를 다시 계산했다.
이 reviewer 검토는 희철 독립 인수를 대체하지 않는다.

판정은 **실행자 읽기 조회 및 2B 준비 자료의 Draft PR 게시 범위에 적합**이다. 아직 미확정인 저장소/정책/예산/보존을 적용하거나
2A·2B 전체 완료·2C배포·DR GO로 처리하지 않는다. 관련 담당자 메시지 전송/merge도 하지 않는다.
