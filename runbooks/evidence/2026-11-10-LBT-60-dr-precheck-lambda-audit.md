# DR 사전점검 Lambda 구조·문서 Wire 정합화 — Audit

2026-11-10 KST, 사용자 `PRE_MERGE_AUDIT.md`에 따른 전체 변경 검토.
판정 범위는 **문서 v8 형식 반영, 실제 Lambda Handler/ZIP, Step Functions 연결 골격**이다.
실제 AWS 조회·개인 판정 모듈 통합·Cloud 배포·DR 완료 판정은 이 범위에 포함하지 않는다.

## A. 기준과 전체 diff

- 저장소 `ktcloud4-SL/labbit-infra`, 브랜치 `codex/feat/LBT-60-dr-precheck-executor`.
- 최종 base = HEAD = `641d41e5b74ee7435e8690586df3f59a4effc155`.
- 기존 base `ddb849a...` 이후 origin/main의 Osaka Access Entries 추가 1파일을 fast-forward로 인수했다.
  이번 코드와 호출·데이터 경계가 없는 Terraform 선언이며 직접 수정하지 않았다.
- staged/unstaged tracked diff 없음. **아래 신규 15파일 전체**가 최종 검토 대상이다.
  이전 골격의 untracked 파일도 변경 전체에 포함한다. 커밋/push/PR/배포/외부 메시지 전송은 하지 않았다.
- 실행 소스 미커밋 상태는 [실제 검증 JSON](2026-11-10-LBT-60-dr-precheck-lambda.validation.json)의
  **11개 source_sha256**, ZIP SHA256/member_sha256으로 고정했다. Audit/실행 기록 4파일은 실행 코드와 구분한다.

| 파일 | 변경 목적·영향 |
| --- | --- |
| `aws/lambda/dr_precheck/__init__.py` | ZIP import 가능한 패키지 |
| `contract.py` | 문서 §11~14의 실행기 측 Wire 검사. 희철님 실제 업무 판정 코드 아님 |
| `handlers.py` | 시작/단일 점검/최종 집계/HOLD Lambda 진입점, 예외·입력 경계 |
| `storage.py` | 지정 prefix의 S3 조건부 생성/재조회, 로컬 시험용 FileStore |
| `workflow.py` | 실행 소유권/Plan 결속·합성 Probe·원본 기록·최종 재검증 |
| `scripts/dr_precheck_executor.py` | 전체 로직 복제 대신 Lambda와 같은 작업 함수를 호출하는 로컬 드라이버 |
| `scripts/package_dr_precheck.py` | 허용된 Python 파일만 ZIP 구성, 배포 없음 |
| `scripts/tests/test_dr_precheck_executor.py` | 실제 Handler·ASL 입력/출력·ZIP·계약 실패 분기 |
| `runbooks/automation/dr-precheck.asl.json` | Step Functions가 네 Handler를 호출하도록 Parameters/ResultPath/Catch 정합화 |
| `runbooks/inputs/dr-precheck-wire.example.json` | Confluence v8 §11 JSON 그대로 추출한 비민감 fixture |
| `runbooks/operations/aws-dr-precheck-executor.md` | 현재 구조·Handler 매핑·실행/패키징·설정·제한 |
| 본 Audit 및 `...dr-precheck-lambda.validation.json` | 현재 검토·실제 실행 원본 |
| 이전 `...dr-precheck-executor-audit.md` 및 `.validation.json` | 이전 ddb849a 기반 로컬 골격의 역사 기록. 현재 코드의 검증 근거로 재사용하지 않음 |

저장소 CONTRIBUTING과 사용자 AGENTS/PRE_MERGE_AUDIT를 읽었다.
관련 aws/scripts/runbooks 하위 AGENTS/TESTING은 검색에서 없었다.
ignored `.local`의 ZIP·합성 RUN 결과·테스트 의존성은 역할을 확인했다. 운영 인증정보는 사용하지 않았다.

## B. 최신 SSOT와 추적성

- [공통 계약 60850179 v8](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
  `2026-11-10T05:32:05.967Z`, §11~14 및 나머지 기준을 직접 조회.
  **협의 초안**으로 취급하며 운영 정책·업무 역할 공식 확정으로 승격하지 않는다.
- [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60), updated `2026-11-10T14:33:03.851+0900`,
  최신 댓글 #11172 포함. 희철님 개인 테스트와 실제 Infra 실행기 통합은 별개다.
- [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749), 최신 재조회 확인.
  운영자 판단, 실제 Provider 상태·Mutation 재실행 통제, RTO/RPO 후보와 실측 구분 유지.
- 사용자 최신 요청: 문서 형식에 맞춰 수정하고 Lambda에서 실행할 수 있도록 구조 정리.
- 개인 [Draft PR #24](https://github.com/wkfkeha784-pixel/KT-cloud-study/pull/24)는 연결에서 404 반환.
  실제 판정 코드 미확인·미연결을 사용자에게 알리고, 함수 주입 경계를 구현했다.

모든 아래 테스트는 현재 SHA256 소스로 실제 실행했다. Source/로그/ZIP 식별은 validation JSON을 따른다.

| 요구사항/AC | 원문·버전 | 구현 파일·라인 | 자동 테스트·실행 Evidence | 실환경·공백 판정 |
| --- | --- | --- | --- | --- |
| 공통 Target 7필드·세 Check·중첩 Evidence | §11 v8 | contract:50,114; workflow:35,93; fixture | `test_exact_document_section_11_sample...`, nested wire test PASS | 문서 형식 충족. 희철님 모듈과 상호 시험 미실행 |
| Lambda 실행 진입점·순서 책임 분리 | 사용자 요청 | handlers:23/28/33/38; ASL; CLI:28 | 네 Handler Fake S3 통합, ASL Parameters/ResultPath 연결, ZIP 격리 import/호출 PASS | 코드/패키징 충족. AWS Linux/runtime/ASL 서비스 미실행 |
| Probe 사유와 계약 검사 사유 구분 | §12 v8 | contract:42,70; workflow:93,151 | reason redaction, 예외 비노출 PASS | 합성 코드만. 실제 provider 오류 매핑 후속 |
| 확인된 FAIL 보존 | §8.2·§13 v8 | contract:70,104; workflow:151 | `test_confirmed_fail_preserved...`, wrong RUN FAIL 유지 PASS | 코드 경계 충족. 실제 불일치 관측 아님 |
| RUN/Plan/실행 소유권·중복 처리 | §13 v8 | workflow:25,35,93; storage:55 | begin 동일 실행 재전달/별도 실행·Plan 변경·foreign handle·부분 기록 실패 PASS | 저장 내용 결속만. IAM/승인 Plan 진위·분산 부하 미검증 |
| UTC·TTL·만료 시 Evidence HOLD | §11~14 v8 | contract:36,66,70; workflow:187 | 만료/미래/비UTC/TTL미정/RUN·메타 오류 PASS | R2 해결. 운영 TTL 합의 및 신뢰 시계 후속 |
| 원본 바이트 SHA256 대조·누락/변조 구분 | §14 v8 | storage:55; workflow:151 | 원본 변조 FAIL/삭제 NV/보고서 쓰기 실패/원본만 남은 재시도 PASS | Fake/로컬 바이트만. 원본 진위·서명/Seal·서울 장애 접근성 미검증 |
| 원문·비밀정보 저장/로그 배제 | §12·§14 v8 | contract:42; workflow:116; handlers:9 | raw exception, invalid timestamp secret marker regression PASS | F1 해결. 실제 응답 마스킹 Adapter는 미구현 |
| 모든 결과의 실행 gate HOLD | §13 v8, D-24 | contract:114; workflow:151,206; ASL | PASS/FAIL/NV/timeout/권한 오류 전부 HOLD·복구 승인 false | 충족. mutation 권한/기능 없음 |
| 실제 조회·판정 모듈·Cloud 통합 | Jira·§14 v8 | probe 주입 경계만 | 실제 코드 가져오기 404, 실제 API 시험 없음 | 후속/NOT VERIFIED. 이번 완료에 포함하지 않음 |
| Fencing/FO/FB/재보호/RTO·RPO | LBT-60 본문 | 제외 | 없음 | LBT-60 전체 미완료 |

HTTP/Connector/Realtime/runtime/DB migrations는 적용성 검토 결과 이번 diff에서 변경·호출하지 않는다.
제품 API나 OpenStack 작업을 실행하는 경로가 없으므로 해당 owning SSOT의 제품 회귀는 이번 범위에 적용 없음.
실제 Probe/Delivery 연결 때 각 계약을 새로 확인해야 한다.
AWS 공식 Handler/ZIP/직접 Lambda ARN 호출/S3 조건부 쓰기 문서는 운영 Runbook에 링크했다.

## C. 실패·보안·수명주기 분석

| 경계 | 검토·검증·한계 |
| --- | --- |
| 입력/타입/크기 | RUN/Target/scenario/Plan/TTL 검증. Handler 64KiB 제한, 원본도 제한. malformed list/object/null → HOLD 또는 안전한 Task 오류. 수치는 골격 보호값이며 운영 정책 아님 |
| 상태·실패 | manifest는 HOLD로 시작. 기록 실패를 성공으로 반환하지 않음. 유효한 FAIL은 다른 미검증으로 덮어쓰지 않음 |
| 중복·동시성 | 생성 전용 manifest와 owner hash, S3 IfNoneMatch. 같은 실행의 begin/Check 재전달은 기존 결과 이용 후 최종 신선도 재검증. 동일 Check 동시 호출의 완전한 idempotent 성공은 보장하지 않으며 충돌은 실패/HOLD |
| 부분 성공·재시작 | 원본 저장 후 Check 기록 실패를 재현. 다른 시각 재시도가 기존 원본을 덮어쓰지 않고 충돌. 자동 resume/reconcile는 없고 새 RUN 수동 재실행 |
| 보존/수명주기 | Lambda /tmp/프로세스 메모리에 영속 상태 없음. S3 prefix에만 생성. 보고서는 호출마다 새 경로. 삭제 API·자동 Cleanup/TTL 없음, 운영 보존 정책 후속 |
| 응답 유실·SDK | SDK 자동 재시도 없음. 부분 성공/409/접근 실패는 안전하게 Task 실패. 실제 S3/SDK/네트워크 timeout·늦은 응답은 미검증 |
| Evidence 신뢰 | 정확한 RUN별 key/ref만 재조회·해시 비교. 문자열·바이트 일치는 업로드 주체/실제 RUN 귀속·서명·변경 불변성 증명이 아님. IAM·승인 Plan 인증은 미구현 |
| 민감정보 | 합성 전용 원본 비교, 안전한 코드·UTC만 저장, raw exception chain 억제, event print 없음. 실제 응답 저장 허용목록/마스킹/인증 Adapter 후속 |
| 로컬 위협 | CLI FileStore는 신뢰한 로컬 디렉터리 전제. symlink 공격·OS 전원 장애 내구성은 보장하지 않음. Lambda로 FileStore를 자동 선택하지 않음 |
| 외부 부작용 | 테스트는 Fake S3/FileStore만 사용. 실제 Cloud 쓰기/읽기 없음. 코드상 운영 시 S3 기록만 가능, DB/DNS/SSM/VM mutation 없음 |
| ASL | 실제 Handler와 입출력/분기 연결은 제한된 테스트 해석기로 검증. Succeed는 DR 성공 아님. Begin 실패는 다른 RUN을 건드리지 않고 Fail. 상위 timeout/Runtime/payload 한도 별도 관측 후속 |
| 계약 버전·SDK | 제안 schema/plan/policy extensions 보존, 수집 시각 기록. SDK 런타임 의존성과 IfNoneMatch 지원·IAM/KMS·bucket 정책을 실제 배포 전 검증 필요 |

## D. 실제 실행·Evidence

[validation JSON](2026-11-10-LBT-60-dr-precheck-lambda.validation.json)에 실행 UTC, Windows/Python 버전,
11개 source hash, 테스트 stdout/stderr 원본, CLI 5종의 실제 artifact UTF8 바이트, ZIP hash를 보존했다.

- 최종 **27/27 관련 테스트 PASS**, skip0. 독립 리뷰어도 최종 27개를 직접 재실행했다.
- 최종 전체 Python **114/114 PASS**, skip0. 별도 리뷰어는 전체 시험 로그를 대조하는 방식으로 확인한다.
- ASL 파일의 실제 Parameters/ResultPath/Catch를 읽어 네 Handler와 연결한 제한된 로컬 통합 PASS.
  AWS ValidateStateMachineDefinition/TestState/서비스 실행으로 확대 해석하지 않는다.
- ZIP에 패키지 5파일만 포함됨을 확인. 별도 `python -I` 프로세스가 ZIP 자체에서 import하고 실제 begin Handler 호출 PASS.
- CLI 실제 실행: all-pass만 READY_FOR_HUMAN_REVIEW/exit0. 기본 NV/fail/timeout/permission은 HOLD/exit1.
  전부 execution_gate HOLD·복구 승인 false. 같은 RUN 새 실행은 exit2.
- 초기 새 Lambda draft 25개 PASS 후 F1 발견·수정 → 26개 PASS → R2 발견·수정 → 27개/전체114 PASS.
  초기 PASS만으로 안전하다고 처리하지 않았다. 이 이력도 JSON에 기록했다.
- Fake/Mock: 모든 리소스 관측·업무 판정, S3 SDK, timeout/권한 오류. 실제 외부 시스템/VM/네트워크 검증 없음.
- 미실행: AWS 배포/Lambda Linux 런타임/S3/권한/KMS/Argo/CloudWatch/DB/Connector/E2E/실제 DR.
- 기존 PowerShell/Terraform/제품 E2E는 파일·호출 경계 변경이 없어 재실행하지 않았다.

추가 개발 패키지는 실행기에 필요 없다. 기존 전체 시험만 ignored `.local/test-dependencies`에 설치된
`scripts/requirements-capacity.txt`를 PYTHONPATH로 사용했다. ZIP에는 로컬 시험 의존성이 들어가지 않는다.
ZIP은 Boto3/Botocore를 vendoring하지 않아 AWS 런타임 버전 검증·고정은 후속이다.
실제 자원/credential 없이 Runbook 명령으로 합성 시험과 ZIP 재생성이 가능하다.

## E. 수정 전 findings 및 해결

| ID·심각도 | 수정 전 파일·라인 | 재현·영향·기준 | 해결·회귀 |
| --- | --- | --- | --- |
| F1 / P2 | workflow.py:130 (초기 Lambda draft) | Probe의 관측 시각 필드에 `token=...` 같은 비시각 문자열을 넣으면 Check 기록에 저장 가능. 코드 분석 및 회귀 재현, §12 원문 비노출 위반 | 사용자에게 수정 전 보고. UTC parse/정규화 후 저장, invalid는 null. `test_invalid_observation_never_persists_raw_string`으로 디스크 전체 마커 미포함 확인 |
| R2 / P2 | workflow.py:189~192 (초기 Lambda draft) | 세 바이트가 같아도 관측값 만료/TTL미정이면 §14상 evidence_review HOLD여야 하나 일치 상태 출력. 독립 리뷰어 재현. 복구 gate 우회는 없지만 Evidence 소비자 오해 위험 | 사용자에게 수정 전 보고. contract_complete와 bytes_complete 모두 요구. 만료/noTTL/RUN/source/시각누락 회귀 및 독립 재실행 PASS |

검토 범위에서 미해결 confirmed finding 없음. 개인 PR 접근 제한·운영 미검증은 결함과 구분해 남긴다.
이전 로컬 골격 Audit의 R1(합성 FAIL 원본을 PASS로 재표기)은 이번에도 회귀 검증을 유지했다.

## F. 독립 검토와 최종 판단

구현하지 않은 reviewer sub-agent가 사용자 Audit 지침, 동일 base/HEAD와 전체 구현,
최신 Confluence v8·운영 Runbook을 직접 읽고 독립 실패 재현과 테스트를 수행했다.
F1 수정도 확인하고 R2를 별도로 발견했으며, 수정 후 **27개 PASS/skip0**와 추가 confirmed defect 없음을 보고했다.
현재 실행 원본·ZIP·소스 해시는 작성자와 독립 리뷰어가 모두 대조했다.
독립 리뷰어는 전체 15파일/HEAD, 11개 소스 해시, ZIP 및 5개 member 해시,
27/114개 원본 테스트 로그, CLI 5종의 실제 합성 artifact 38개 바이트·보고서 ref/hash 일치를 확인했다.
직접 독립 재실행한 범위는 27개이며 전체 114개는 원본 로그 대조다. 추가 confirmed finding 없음.

**요청된 형식 변경·Lambda 실행 구조 범위는 PR 가능.**
다만 희철님 실제 판정 소스 미인수, 실제 AWS 조회/SDK/S3/권한/서비스 배포 시험 미실행이 남아 있다.
따라서 실환경 1차 자동화, 실제 판정 모듈 호환, DR 안전 PASS·LBT-60 완료로 판정하지 않는다.
Audit 통과는 별도 원격 작업·배포 승인이 아니다.
