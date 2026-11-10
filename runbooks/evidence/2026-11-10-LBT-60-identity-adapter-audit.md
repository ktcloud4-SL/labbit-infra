# LBT-60 · 인수 판정기 / TARGET_IDENTITY Adapter pre-merge audit

실행일: 2026-11-10. 범위는 기존 Draft PR #51의 누적 변경과 미커밋 후속 변경이다.
사용자 요청: 희철님 코드 적용, TARGET_IDENTITY Adapter 연결, 모든 PASS도 HOLD,
시험 후 같은 Draft PR 반영. 실제 AWS 조회·배포·DR 전환·merge는 수행하지 않았다.

## 기준과 전체 변경

- 저장소 `ktcloud4-SL/labbit-infra`, 브랜치 `codex/feat/LBT-60-dr-precheck-executor`.
- 최신 origin/main/base `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`.
- 시험 시작 HEAD `caa342008fdb2f1528c89c4b903a98672fc126a3` + 로컬 변경.
- 현재 실행 소스는 동명 `.validation.json`의 파일별 SHA256으로 식별한다.
  Audit/validation 자체는 자동 테스트 이후 작성한 검토 산출물이다.
- `PRE_MERGE_AUDIT.md` 전체 및 저장소 CONTRIBUTING을 확인했다.
  해당 경로 하위 AGENTS/TESTING은 없었다. 기존 브랜치/PR을 유지했다.
- 누적 원래 23파일에 신규 Adapter·인수 모듈·회귀 시험·CI·예시·이번 audit를 포함했다.
  정확한 전체 파일 목록/목적/해시는 validation의 `file_inventory`에 있다.
  로컬 main ref 대신 위 고정 origin/main을 대조 기준으로 사용했다.

| 파일 범위 | 변경 목적 / 검토 경계 |
| --- | --- |
| `.gitattributes` | 실행 소스·인수 파일 LF 고정, 기존 validation 바이트 보존 |
| `aws/lambda/dr_precheck/{__init__,contract,handlers,storage,target_identity,workflow}.py` | 기존 PR 전체: 입력·소유권·저장·조회·단계 결과·최종 HOLD, consumer 영향 재검토 |
| `aws/lambda/dr_precheck/identity_adapter.py` | 실제 수집기 결과를 희철님 판정 및 공통 Wire로 연결, 재판정 |
| `scripts/dr_preflight_contract/` | 인수한 8개 구현·8개 테스트·예제·README·인수 출처/manifest; 배포하는 모듈 2개와 오프라인 전용 구분 |
| `scripts/{dr_precheck_executor,package_dr_precheck}.py` | 합성 드라이버 및 9모듈 allowlist ZIP |
| `scripts/requirements-dr-precheck.txt`, `scripts/tests/test_{dr_precheck_executor,target_identity,identity_adapter}.py` | SDK/Stubber·Task·저장·ASL·Adapter·ZIP 회귀, 기존 consumer 포함 |
| `.github/workflows/dr-preflight-contract-offline.yml` | 비밀·AWS 인증 없이 전체 150 + 인수 138 및 예제 CI |
| `runbooks/automation/dr-precheck.asl.json` | READ_ONLY 연결, TARGET task180초, 실패 기록/HOLD, mutation 없음 |
| `runbooks/inputs/*precheck*.json`, `target-identity-request.example.json` | 합성 Wire·명시적 READ_ONLY 입력·독립 수집기 입력 구분 |
| `runbooks/operations/aws-dr-precheck-executor.md` | 모드·배포 전제·실조회 미검증·재시도·책임/제한 갱신 |
| `runbooks/evidence/2026-11-10-LBT-60-*` | 이전 7개 기록 보존, 이번 audit/validation 추가 |

실행에 필요한 ignored `.local/test-dependencies`는 requirements로 재구성 가능하다.
ZIP·원본 실행 로그는 ignored `.local/identity-adapter-validation`에도 있지만, 로그 원문·샘플·해시를
validation에 포함했다. 첨부 ZIP·개인 repo 접근은 이후 테스트 재현의 필수 의존성이 아니다.
제품 HTTP/Connector/Realtime/DB migration/Runtime 계약은 해당 인프라 저장소에 없고
관련 제품 코드·DB·설정·Mutation을 변경하지 않았다. 따라서 이 계약의 제품 통합 검증은 해당 없음이다.
SSOT를 전체 DR 완료로 확대 해석하지 않았다.

## 최신 SSOT와 추적성

- [계약 초안 60850179](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179)
  v9, 2026-11-10T05:46:27.622Z, §8.2/10.2/11~15. 초안은 운영 승인으로 취급하지 않는다.
- [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60), updated
  2026-11-10T15:39:38.801+0900, 최신 댓글
  [11177](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11177).
  개인 후속142 테스트 보고와 이번 인수138 테스트를 구분했다.
- [D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749) v13,
  2026-10-29T00:34:57.955Z: 운영자 판단·Reconciliation 전 mutation 금지,
  Warm Standby 방향 및 미확정 자원/운영 수치 경계 확인.

| 요구사항 / AC | 원문 | 구현 / 호출 경계 | 실제 자동 시험 | 실환경 / 판정 |
| --- | --- | --- | --- | --- |
| TARGET 조회→명시적 응답 매핑→희철님 판정 | 계약§8.2, Jira11177 | `target_identity.py:117`, `identity_adapter.py:33,75,106`, `workflow.py:94` | Adapter `test_collector_to_imported_predicate_canonical_evidence_and_final_hold`, SDK Stubber 16, ASL handler 연계 | Fake/Stubber만. 구현 충족, 실제 AWS NOT RUN |
| 같은 RUN/Plan/Target7필드, SourceARN계정 | 계약§10.2/11, Jira11175 | `contract.py:50`, Adapter request/normalize, manifest | cross-account source 거절·다른 RUN/Plan/Target 거절·소유권 충돌 | Mock충족, Plan 승인/신원 인증은 별도 |
| EKS underscore/100자 입력 호환 | Jira11177 | 인수 `read_only_verdict.py:14,44`, `preflight_contract.py:21,68` | `test_valid_eks_underscore_and_100_character_plan_is_supported`: 판정과 공통 오프라인 reviewer 모두 시험 | 합성 충족; 개인142 suite를 실행했다고 주장하지 않음 |
| FAIL 보존, 오류·누락은 NV, 비밀 비노출 | 계약§8.2/12/15 | Adapter normalize/verdict, `workflow.py:94`, handlers | partial mismatch+다른 query 실패·STS mismatch·secret 제거·timestamp 오류 테스트 | Fake충족. 실제IAM/네트워크 미검증 |
| UTC·명시 TTL·이전 PASS 금지 | 계약§11~13 | oldest query time + Finalize 재판정 `identity_adapter.py:75,113` | oldest290초 → Finalize301초 NV, future/invalid 관측, retry cached→final 검증 | 비원자 snapshot/clock신뢰는 잔여 위험 |
| 원본 ref/hash/바이트·RUN 귀속 및 최종 재판정 | 계약§14/15 | workflow Finalize, `storage.py:55`, Adapter review_bytes | falsePASS claim 재판정·hash손상/삭제·S3조건부쓰기/readback·부분쓰기 충돌 | Fake/로컬 바이트만. 실제S3/Seal/서울장애접근 NOT VERIFIED |
| PASS도 HOLD, 성공 exit≠복구 승인 | 사용자/계약§15 | contract.review/ASL/hold, 미구현LiveProbe명시NV | allPASS simulation gateHOLD + recoveryfalse, 실제ASL limited interpreter Held | 구현 충족. AWS ASL runtime미검증 |
| Lambda 독립 패키지 | 사용자/실행기 구조 | package allowlist7+2, handlers | 실제ZIP를 별도 Python `-I` 프로세스에서 읽어 READ_ONLY task 실행 | 로컬PASS. Lambda Linux/SDK version실증 NOT RUN |
| 전체 DR AC: Fencing/Writer/Promote/Health/DNS/Connector/Failback/RTO/RPO | LBT60본문/D24 | 변경 없음 | 이번 범위 미실행 | 후속. LBT60 전체완료아님 |

## 수정 전 findings와 처리

사용자에게 수정 전 보고한 confirmed findings:

| ID / 심각도 | 당시 파일·라인 / 재현 | 영향 / 회귀 / 처리 |
| --- | --- | --- |
| A1 / P2 | 인수 `read_only_verdict.py:44`, `preflight_contract.py:68`: `valid_cluster` 또는100자 EKS를 기존 판정기에 넣으면 INVALID_PLAN/NV | 실행기 허용 입력이 정상 판정되지 않음. 별도 CLUSTER 규칙 적용, Adapter+공통review 회귀PASS. Jira11177의 별도수정과 동등 방향 |
| A2 / P2 | 기존 HEAD `contract.py:50`: target000 계정에 sourceARN111 계정을 넣어도 valid_target true | 최신7필드 계획의 계정 일관성 미강제. 입력 단계에서 같은 계정 강제, 호출전거절 회귀PASS |
| A3 / P2 | Windows git apply 후 인수28파일 전부 CRLF라 원본SHA와달라짐; 정확바이트manifest 대조에서 재현 | 인수변경추적성 및 Windows/LinuxZIP 해시 불일치. LF정규화/attributes고정, 현재25원본동일+의도변경3개만다름 검증PASS |

확인된 Lambda 경로 미해결 결함은 없다. 오프라인 imported `preflight_contract.review`는
FAIL인 항목의 메타데이터가 불완전하면 NV로 표시하는 기존 동작을 유지한다. 배포 실행기에서는
이 함수를 사용하지 않으며 `dr_precheck.contract`와 Adapter의 FAIL 보존을 시험했다.
이 차이는 HANDOFF에 명시했고 오프라인 도구를 DR 승인 경로로 연결하지 않았다.

초기 실패도 보존:

- 원래20개 신규 통합 시험 중19PASS/1FAIL: allPASS fixture에 TTL을 누락해
  기존 계약대로 NV가 된 테스트 작성 오류. 명시TTL 추가 후20/20 및 전체150 PASS.
- 원본 manifest 현재대조 첫 실행은 CRLF28개 차이를 잡아 의도적으로 실패했다(A3).
- 별도 scratch 첫 import는 `scripts` path 누락으로 실패, 수정한 harness에서 A1/A2 재현.
- `rg`에 Windows wildcard를 넘긴 일부 읽기 명령 실패는 디렉터리 + `-g`로 대체했다.
  코드/자동 시험 실패와 혼동하지 않는다.

## 실패·보안·수명주기 검토

입력은 허용 키·7필드Target·RUN·명시TTL/Plan·payload64KiB로 제한한다. READ_ONLY에는
scenario/custom probe를 허용하지 않고 임의 endpoint/자격증명을 이벤트로 받지 않는다.
판정 성공을 만들기 위해 실패 조회에 합성 값을 채우지 않는다. 실패 상태의 오래된 data도 제거한다.
실제 관측된 부분 필드의 불일치는 다른 조회/시간 오류로 숨기지 않는다.

manifest는 Execution.Id hash와 계획에 결속해 다른 실행/계획의 RUN 재사용을 거절한다.
S3의 create-only/readback과 byte equality로 재전달을 처리한다. Lambda warm 상태나 /tmp에 의존하지 않는다.
기존 Check 재전달은 같은 결과를 반환하지만 Finalize는 해시·원본 판정·TTL을 다시 확인한다.
원본 저장 후 Claim저장 실패는 원본을 지우거나 덮어쓰지 않는다. 다음 관측값이 다르면 충돌로 종료하며
운영자가 새 RUN으로 다시 조회해야 한다. 별도 보고서 경로를 사용해 과거 보고서를 최신으로 대체하지 않는다.
동시 read-only 호출은 중복 조회 가능하나 mutation은 없고 승자 이외의 다른 원본 쓰기는 거절한다.

인수 predicate는 순수 함수다. raw provider error·추가 필드·UserId·Endpoint·비밀은 저장하지 않는다.
필요한 계정/ARN/ID는 의도적으로 보존하므로 S3/실행 이력 읽기 권한 통제가 필요하다.
SDK client는 각 조회후닫고 S3 streaming body도 finally에서닫는다. provider chain·DNS·clock·AWS응답진위와
IAM/네트워크는 Mock으로 인증하지 못했다. manifest owner도 인증 토큰/서명이 아니다.
bucket삭제마커 이후 재사용, 관리자변조, WORM/Seal, 서울장애중접근, retention/cleanup은 별도설계다.
실제 클라우드 자원은 생성하지 않아 이번 변경의 클라우드 cleanup은 해당없음이다.

Task/전체 timeout, States.Runtime, Lambda 종료, 응답 유실로 부분 Evidence만 남을 수 있다.
자동 mutation/resume/강제 재시도는 없다. TARGET task180초/CheckLambda제안150초는 미배포 시험값이다.
상위timeout은 Catch를 우회할수있어 실행감시/사후조회가 후속이다. ReplicaLag/RPO/SingleWriter나
제품API·DB접속·사용자로그인/Terminal·Connector 복구를 TARGET 식별PASS로 추론하지 않는다.

## 실행 결과와 독립 리뷰

- Windows, Python3.12.14, Boto3/Botocore1.43.127, requirements-capacity의 YAML/schema 의존성.
- 최종 저장소 `scripts/tests/test_*.py`: **150 PASS, skip0**. 신규Adapter20 포함.
- 인수 디렉터리: **138 PASS, skip0**, 고정시각 입출력 예제 **4/4 일치**.
- CI YAML parse 및 contents:read 확인, 9개 ZIP member의 소스바이트 equality 확인.
- ASL Parameters/ResultPath/Catch는 제한된 in-process interpreter + 실제 handler + FakeS3/SDK응답으로만 시험했다.
- 독립 reviewer `/root/review_target_identity`가 구현에 참여하지 않고 누적 변경·최신SSOT·실패경계를 검토하고
  저장소150·인수138·예제4쌍을 직접 실행했다. confirmed runtime finding 없음.
  최종 artifacts의 해시/원ZIP/샘플/전체파일 대조 결과는 validation에 기록한다.
- 소스가 바뀌지 않은 기존7개 Audit/Evidence는 역사 기록이며 SHA를 유지했다.
  이번 evidence는 당시 `NOT_CONNECTED`를 소급 수정하지 않고 현재 연결상태를 별도 기록한다.

재현: Python3.12에서 `pip install -r scripts/requirements-dr-precheck.txt -r scripts/requirements-capacity.txt`,
저장소 루트 `python -m unittest discover -s scripts/tests -p 'test_*.py' -v`,
`scripts/dr_preflight_contract`에서 `python -m unittest discover -s . -p 'test_*.py' -v` 및 `python verify_examples.py`.
ZIP은 `python scripts/package_dr_precheck.py --output .local/<새파일>.zip`으로 만든다.

## 판정과 후속 경계

위 오프라인 Adapter 연결 범위의 검증 및 독립 코드 리뷰는 충족했다. 최종 artifact 대조 후 기존 Draft PR에
반영할 수 있다. 이는 LBT-60 완료·운영 DR 준비·실환경 통합 성공·배포 승인이 아니다.
미실행: 실제 AWS/S3/Argo/Kubernetes/DB/StepFunctions/Lambda Linux, Fencing/DR/Connector/Failback/RTO/RPO.
후속은 실제 읽기 역할/보관소/실행계획을 확정한 Cloud 통합 시험 및 Replica/Delivery 조회 연결이다.
사용자의 기존 Draft PR 업데이트 지시에 따라서만 commit/push/본문수정을 수행하고 Draft 상태를 유지한다.
