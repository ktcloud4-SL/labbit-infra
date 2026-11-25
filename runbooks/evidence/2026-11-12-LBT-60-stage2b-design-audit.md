# LBT-60 · 2B Plan·배포안 설계 반영 audit

2026-11-12. 사용자 PRE_MERGE_AUDIT.md 전체와 CONTRIBUTING을 확인했다.
범위는 추천 기준을 정적 Plan·배포안에 반영하고 기존 Draft PR56에 게시하는 것이다.
AWS 조회/생성/변경·IAM 배포·Slack 전송·독립 QA 대행·merge는 이번에 수행하지 않는다.

## 고정 기준과 전체 diff

- base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `4e0ec5ff952fbdebfb8e701af6d7603be877067a`.
  최종 HEAD는 이 기록이 포함된 Git commit/PR에서 식별한다. 자기 commit SHA를 내용에 순환 삽입하지 않는다.
- base부터 전체 누적 diff 및 staged/unstaged/untracked를 검토한다. 동반
  [validation](2026-11-12-LBT-60-stage2b-design.validation.json)에 파일별 목적·bytes·SHA256을 기록하고 자기 자신만 제외한다.
  parent의 과거 audit/validation은 당시 snapshot으로 유지하며 새 Plan에 맞춰 소급 수정하지 않는다.
- 이번 수정은 .gitattributes, 2B Plan, 시험 runbook, first-read 안내, 신규 배포안 및 이 audit/validation이다.
  누적 기존 2A raw/receipt/screenshot/index/종료 조회는 parent bytes와 비교한다.
- runtime·IAM/HCL·ASL·dependency·제품 코드 변경은 없다. HTTP/Connector/Realtime/DB schema 계약은 이 infra repo의
  해당 경로가 없고 이번 변경이 요청/응답·DB·업무 실행을 바꾸지 않아 적용 제외다.
  소비자 `storage.py:64~101`, `dr-precheck/main.tf:85~117`의 저장소·권한 경계는 직접 확인했다.
- 최신 Jira LBT-60 본문 및 댓글11215(11/12 독립 증분 QA), Confluence62881813 v2를 직접 조회했다.
  공식 G5/G6·RTO/RPO·2A 전체 인수는 완료로 바꾸지 않는다. 사용자 선택 설계가 PM/팀 수락을 대신하지 않는다.
- 공식 AWS 조건부 쓰기·SSE-S3·Budgets 문서를 직접 다시 확인했다. 가격 예시는 배포안에 연결한 Osaka 공식 가격표
  2026-11-09 발행 기준을 사용하며 실제 비용이나 이번에 읽은 Billing 결과로 표시하지 않는다.

## SSOT 추적성

| 요구사항·원문 | 구현·문서 경계 | 자동 검증·실제 근거 | 공백·판정 |
| --- | --- | --- | --- |
| 사용자: 추천 기준 Plan/배포안 및 Draft56 반영, AWS 변경 금지 | Plan.kind/decision_status/실행false, selected_design, 배포안 첫 문단 | JSON/링크/실행 게이트 정적 검사, runtime/HCL diff0 | 문서 준비 범위. 신규 storage IaC/실제 Plan/apply 미실행 |
| 전용 Osaka S3·SSE-S3·최소권한 | Plan.selected_design.storage/access·permission_model, 배포안 대상/암호화/권한 | 기존 Fake의 조건부 생성·권한 오류·충돌·bounded readback 테스트 | 후보 자원10개는 실제 Plan 수량 아님. 실제 Principal/정책/거부·독립 경로 미검증 |
| 원본30일·QAhold·로그7일·안전 정리 | Plan.retention, 배포안 보존/정리 | 만료 기산점·QA/승인 조건·全버전/claim-result 보호 cross-file 대조 | 자동 삭제/불변 보관 코드 미구현. 정확한 Owner수락/UTC기한/삭제 승인 대기 |
| 2A+2B 월5 USD·1/3/5 대응·비용 고려 | Plan.budget, 배포안 비용 | 금액·통화·scope·hard-cap=false·요금 산식 대조 | PM 예산 승인·실비용/태그 귀속 미확인. budget/태그 변경0 |
| Jira11215·Confluence v2: 독립QA/수신·비용보존·승인 분리 | Plan.PENDING_HEECHEOL/required_decisions, 배포안 gate | 신규 실행승인 null·기존4NV/HOLD 보존 | 희철 독립 인수 대기, 2A 전체 Acceptance 보류 유지 |
| 기존 Evidence 보존·실패 안전성 | 2A index/raw/closure 원본, storage/get/put·Slack 경계 | 누적 SHA/index 비교 + 기존 Fake25 PASS | 이번 실제 AWS/Slack 시험0. 과거 실측은 da2dfb9/d0cd965 당시 범위에 한함 |

## Findings 및 실패·보안·수명주기

이번 작성 패스에서 확인된 제품 코드 결함은 없다. 기존 암호화/보존/예산 미정은 새 사용자 선택에 따라
설계 값을 채운 것이며 과거 결함으로 재분류하지 않는다. 수정 전 설명한 범위대로 실제 실행 승인·담당 수락은 미정으로 남겼다.

- **호환성:** 기존 S3Store가 AES256 header를 보내지 않으므로 header 필수 Deny를 제안하지 않는다.
  기본 SSE-S3와 실제 객체 확인으로 범위를 정했다. SSE-S3 전용 강제 및 KMS 전환은 별도 producer/정책 변경이다.
- **권한/우회:** 조건부 header만으로 강제된다고 주장하지 않으며 향후 bucket Deny/정확한 trust/prefix 검증을 요구한다.
  admin3·account-root/wildcard trust를 기본값으로 사용하지 않는다. Secret 값/삭제 권한은 writer/reader에 주지 않는다.
- **수명주기:** 30일은 선택한 시험의 보존 설계 기준이며 Object Lock에 의한 강제 보장이 아니다. 관리자 변조 위험을 명시했다.
  QA/승인 전 자동 만료를 두지 않고 전체 Trial 정리·claim/result 선삭제 금지·로그 내보내기·잔여 비용을 기록한다.
- **부분 실패/재시도/동시성:** 기존 Fake로 동일 key 멱등·다른 bytes 충돌·부분 쓰기·증거 손상·보고서 실패·재발송 방지를 확인한다.
  실제 조건부 정책/409경합/네트워크 장애는 이번 실환경 검증이 아니다. 권한 확대·로컬 fallback·blind retry를 제안하지 않는다.
- **상태/외부 정합성:** JSON은 실행 event나 판정 계약이 아닌 REVIEW_PACKET이다. 설계 선택을 deploy/QA PASS로 승격하지 않는다.
  trial/RUN 실제 입력은 null이며 12개 실환경 시험 상태도 미실행/독립QA 대기를 유지한다.
- **비용/종료:** 5 USD는 신규 시험 중단의 관리 기준이며 지연 Billing 또는 Budgets로 실시간 hard cap을 보장하지 않는다.
  미인수 원본 삭제/운영 자원 중단/공용 billing 자동 변경을 연결하지 않는다.
- 제품 VM/PTY/socket/channel lifecycle·schema migration 변경은 없으므로 해당 테스트는 적용 제외다.
  로컬 의존성은 기존 pinned SDK/test packages/Python3.12이며 신규 설치/자격증명 의존성은 없다.

## 실제 실행한 검증과 재현

Python3.12.14에서 아래 **기존 25개 테스트 PASS, 실패0/skip0**를 이번 로컬 변경 상태로 실행했다.
모두 Fake/Stub/in-process 경계이며 실제 S3/IAM/Lambda/Slack 접근이 아니다.

```powershell
# Python3.12와 저장소 requirements에 맞춘 SDK/test dependency를 준비한 환경
$env:PYTHONPATH = 'scripts/tests;.local/test-dependencies;.local/lambda-sdk'
python -m unittest test_dr_precheck_executor.LambdaAndStorageTests test_dr_precheck_executor.TasksTests.test_evidence_deleted_or_corrupted_before_review test_dr_precheck_executor.TasksTests.test_partial_evidence_write_then_retry_is_hold_not_overwrite test_dr_precheck_executor.TasksTests.test_report_write_failure_does_not_return_success test_slack_delivery -v
git diff --check
```

정적 검사에서는 Plan JSON 파싱·실행금지·선택 값/승인 경계·12case·4NV/HOLD, 상대링크,
원본 index SHA·누적 변경 credential scan·parent 비변경 원본을 확인했다.
최초 helper가 PR 밖 과거 파일까지 raw 비교해 기존 CRLF checkout 차이로 중단됐다.
비교 대상을 이번 누적 PR의 기존 봉인 Evidence로 한정해 다시 검증했으며 원본 파일은 변경하지 않았다.
validation의 inventory는 Git checkout 원본 bytes와 SHA256으로 다시 대조할 수 있다.
아래 검사는 validation 자기 hash를 제외한 전체 누적 파일과 기존 시험 원본을 독립적으로 재확인한다.

```python
from pathlib import Path
import hashlib, json
root = Path.cwd()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
v = json.loads((root / 'runbooks/evidence/2026-11-12-LBT-60-stage2b-design.validation.json').read_bytes())
for row in v['inventory']:
    path = root / row['path']
    assert path.stat().st_size == row['bytes'] and sha(path) == row['sha256']
folder = root / 'runbooks/evidence/2026-11-12-LBT-60-slack-live-trial'
for row in json.loads((folder / 'artifact-index.json').read_bytes())['artifacts']:
    assert sha(folder / row['path']) == row['sha256']
```

parent CI43142464354의 runtime322/contract138/예제4/TF mock6+8은 과거 근거이며 이번 신규 실행과 합산하지 않는다.
새 HEAD CI는 push 후 별도로 확인한다. Terraform 코드 변경이 없어 로컬 TF Mock은 재실행하지 않았다.
실제 AWS 실행·storage policy 강제·버전 고정 독립 읽기·SSE-S3 실측·보관/비용/삭제는 미실행이다.

## 독립 리뷰와 판정

분리된 reviewer `/root/review_slack_evidence_publication`에 동일 base·parent·전체 누적 diff와 최신 SSOT,
선택 기준·기존 consumer 경계·로컬25개 결과를 전달했다. reviewer가 누적58파일=inventory57+self제외1,
모든 SHA/크기·230개 점검·공개 재현 코드·링크·비밀정보/diff 검사와 기존 원본 불변을 독립 대조했다.
저장소 Fake6개도 별도 실행해 PASS/skip0였다. 공식 공개 가격표를 독립 조회하여 요금/산식도 확인했다.
표현상 한국어 혼용과 시험 보존 설계 문구를 정리했으며 새 차단 finding은 확인되지 않았다.
최종 리뷰 결론 갱신 후 audit SHA를 inventory에 다시 반영했다. 최신 main도 fetch하여 base 불변을 확인했다.

판정은 **2B 선택 설계 Plan·배포안의 기존 Draft PR 게시 범위에 적합**이다. 실제 storage IaC·배포·권한/정책
실측·독립 접근·원본 보관/정리·비용 인수는 후속이다. 희철 독립 QA 및 PM/담당 수락을 대체하지 않으며,
2A 전체 인수·2B 전체 완료·2C/DR GO로 표시하지 않는다. 이 audit는 실제 배포 또는 삭제 승인이 아니다.
