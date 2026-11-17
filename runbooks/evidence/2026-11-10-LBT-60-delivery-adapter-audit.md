# LBT-60 Delivery Adapter 누적 Pre-merge Audit

## 범위와 소스

실행일 2026-11-10, Windows/Python 3.12.14/Terraform 1.15.8/AWS provider 5.100.0.
사용자 요청은 Delivery 입력→희철님 판정→공통 결과/Evidence→HOLD 연결이며 실제 AWS 조회는 제외한다.
저장소 `ktcloud4-SL/labbit-infra`, 브랜치 `codex/feat/LBT-60-dr-precheck-executor`, 기존 Draft PR #51 유지.
검토 시작 HEAD `d98ac3499947c3d87737191a414db4009d44f080`, PR merge-base `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`.
최신 origin/main `40f37253f449b8ec728793d37aae1ad9d1df1c44`의 추가 5파일은 Seoul 관측 Secret 영역이며 이번 변경과 겹치지 않는다.
그 변경을 PR 삭제로 취급하지 않고 merge-base부터 HEAD+staged/unstaged/untracked 전체를 검토했다. main 병합/재배치는 하지 않았다.
검증 당시 파일 SHA256·전체 파일별 목적·원본 로그는 같은 이름의 `.validation.json`에 기록했다.
Audit/validation 두 파일만 테스트 후 작성했으며 실행 소스가 바뀌면 기존 PASS를 재사용하지 않는다.

지침은 사용자 `PRE_MERGE_AUDIT.md`와 저장소 CONTRIBUTING을 직접 읽었다. scoped AGENTS/TESTING은 없다.
Confluence 60850179 v9(2026-11-10T05:46:27.622Z), D-24/6815749 v13, Jira LBT-60 본문/AC/최신 댓글11179를 직접 조회했다.
계약 v9는 협의 초안이며 운영 승인으로 취급하지 않는다. Jira 댓글 당시 구 HEAD의 Replica/Delivery 미연결 상태는
이번 실제 코드·시험 결과로 구분한다. 개인 독립 QA156을 팀 테스트 수에 합산하지 않는다.
HTTP/Connector/Realtime/DB migration/Backend 애플리케이션 계약 변경은 없다. 이 infra 저장소에 해당 owning 계약 경로도 없으며,
이번 코드는 API 호출·DB 연결·작업 재개를 구현하지 않는다. D-24의 Reconciliation 전 Mutation 금지는 유지한다.

## 전체 diff와 소비자 검토

기계 판독 가능한 전체 누적 파일 목록/해시/목적은 validation의 `file_inventory`다. 제외한 변경 파일은 없다.
Lambda 공통 계약·4 Handler·S3/FileStore·RUN/Target/계획 소유권·Identity/Replica 수집기·Adapter·Finalize,
ASL 순서/timeout/Catch, 독립 CLI, 판정기·오프라인 도구·fixture·테스트·패키저·SDK pin,
Terraform/IAM/mock/lock·CI·운영 문서·이전 Evidence를 함께 대조했다.
입력 producer와 새 delivery_adapter, workflow 호출부·check/finalize 재판정·패키지 consumer를 집중 검토했다.
인수 manifest28개는 여전히 24개 동일/4개 의도적 변경이며 delivery_verdict는 원본과 동일하다.
기존 LBT-60 Evidence15개는 HEAD 바이트 그대로 보존했다. 이번 기록으로 과거 결과를 수정하지 않는다.
ignored 테스트 의존성·SDK·ZIP은 재현용이며 credential/profile/kubeconfig/state를 커밋하지 않는다.

## 수정 전 Findings와 해결

| ID/심각도 | 수정 전 위치·재현 | 영향/근거 | 수정·회귀 결과 |
| --- | --- | --- | --- |
| D1/P2 | workflow.py:154–178. 최초 입력 PASS 후 check 재검토 때 입력 해시 변경 | 새로 확인한 FAIL을 NOT_VERIFIED로 낮춤. 계약 v9의 확인된 FAIL 보존 위반 | READ_ONLY 재판정의 새 FAIL/status/reason 보존. `test_input_changes_between_collection_and_review_preserve_new_hash_fail`, 소실 NV 회귀 PASS |
| D2/P3 | scripts/dr_preflight_contract/__init__.py:3. 설명은 identity 판정기만 배포한다고 표시 | package FILES와 인수 설명 불일치, 런타임 영향 없음 | 순수 판정기3+package init으로 정정; 코드 ZIP13개 및 SDK ZIP member/해시 대조 PASS |
| D3/P2 | D1 첫 수정 workflow.py:163–165. SIMULATION custom probe가 raw FAIL을 PASS로 바꿈 | 기존 guard의 NV/HOLD가 FAIL로 바뀌어 전체198 중1실패. 운영 GO 결함은 아님 | 새 FAIL 승격을 `real`에 한정. 기존 `test_fail_claim_cannot_be_relabelled_pass`와 D1 회귀 모두 PASS |

세 finding은 사용자에게 수정 전에 보고했다. reviewer가 재현·코드 대조로 확인했고 직접 구현을 수정하지 않았다.
초기 Delivery19개 시험 중8개 실패는 fixture의 필수 Secret 참조 누락이었다. 실제 판정 FAIL은 올바른 동작이었다.
fixture에 기대 참조를 넣은 뒤21개 PASS, 최종 ZIP Handler 추가 후22개가 전체199에 포함됐다.
이 초기 결과와 D3 전체198의197PASS/1FAIL을 최종 성공으로 덮어쓰지 않고 validation에 따로 기록했다.

## SSOT 추적성

아래 구현 경로는 `aws/lambda/dr_precheck/`, 테스트는 `scripts/tests/` 기준이다.

| 요구사항/AC·원문 | 구현 위치 | 실제 실행한 검증 | 실환경 Evidence/공백·판정 |
| --- | --- | --- | --- |
| 공통 RUN/Target7필드/UTC/Evidence, 계약v9 §11–15 | contract.py, workflow.py:35/110/216, delivery_adapter.py:71 | executor/identity/replica/Delivery 회귀 및 Wire 예제; 최종199/138/4 PASS | Fake/로컬 검증 충족, 원본 진위·운영 승인 미검증 |
| 별도 기대 계획·실행 대상 고정, 계약v9/사용자 요청 | workflow.py:62–80, delivery_adapter.py:27/71 | invalid plan/ref/hash/context, 동일RUN 변경, schema/Git4file/query6 문맥 거부 | 초안 계약 내 오프라인 연결 충족, 승인 Plan 공급 경로 후속 |
| prepared replica0과 active 상태 구분, 계약v9 | delivery_adapter.py:71/127, delivery_verdict.py | prepared0 PASS, no-live NV, active bare digest/mount NV | 실제 Argo/K8s/RBAC·active Pod/Secret 결속 미검증; prepared PASS는 서비스 기동 증명 아님 |
| Revision/image/config 비교, 계약v9 | delivery_adapter.py:127, scripts/dr_delivery_inputs.py:52 | source/repository 오염 FAIL, Revision 불일치+조회 실패 FAIL, Secret 참조 fixture | 실제 Git fixture bytes만 읽음; runtime 상태 인증은 미검증 |
| 누락/조회 실패/권한/TTL NV, 확인된 불일치 FAIL | delivery_adapter.py:111/127/163, workflow.py:160 | failed query 데이터 제거, missing/stale/future time, TTL Finalize, 입력 변조/소실·경합, false PASS 재판정 | SDK/Fake/로컬 동작 충족. 실제 IAM/API 지연·Clock 신뢰 후속 |
| Evidence 보관/해시/시각 재확인 | storage.py, delivery_adapter.py:163, workflow.py:216 | source 재읽기·해시 mismatch FAIL, 입력 소실 NV, create-only/readback/partial failure 기존 회귀 | 실제 S3·KMS·WORM/Seal·서울 장애 접근성 미검증 |
| 모든 PASS에도 HOLD, 사용자/계약v9/D-24 | contract.py:117, workflow.py:216, ASL | 실제4 Handler+제한 ASL+FakeAWS/S3의 PASS/PASS/PASS→HumanReviewRequired, HOLD/false | 오프라인 통합 충족; AWS Step Functions runtime 미실행 |
| 순수 판정 코드 재사용, 사용자 ZIP | identity_adapter/replica_metadata/delivery_adapter, package_dr_precheck.py | 인수138 및 예제4, 전체199, isolated ZIP Delivery Handler/SDK import | Windows Python ZIP 검증. Linux Lambda 실제 실행 미실행 |
| 최소 권한/비민감 Evidence | delivery_adapter.py:61/71, handlers.py/storage.py, Terraform main.tf | extras/env/secret 값 제외, 경로/크기/오류 비노출 기존 회귀, Terraform mock3 | 권한 선언 검증. 등록 전 원본 민감값 검사는 운영 책임; 실 IAM 미검증 |
| LBT-60: 쓰기 Freeze/기수락 작업/Reconciliation/Writer 격리 | 복구 mutation 구현 없음, 모든 흐름 HOLD | no-mutation ASL/IAM 검사 | 미구현·이번 범위 제외. 사전점검 PASS를 Single Writer로 취급 안 함 |
| LBT-60: DB→Compute→Health→Traffic, API/WSS/Connector·정합성 | 실제 전환 없음 | 해당 실제 시험 미실행 | 미충족; 전체 Drill 완료 아님 |
| LBT-60: 공식 RTO/RPO·Failback/재보호·비용/Cleanup | 전환 자원 생성/삭제 없음 | Terraform mock teardown만 실행 | RTO NOT MEASURED, 시간형RPO NOT VERIFIED; 실제 회차별 승인 후 수행 |

## 실패·보안·수명주기

- 입력은 64KiB 제한의 RUN 고정 key만 읽고 임의 URI를 따라가지 않는다. schema0.1은 추측 변환하지 않고 NV 처리한다.
  새 expected Plan/ref/hash는 begin 전에 검증하며 기존 RUN의 plan/hash를 바꿀 수 없다. local store 루트는 신뢰 경계다.
- 원본 hash는 바이트 결속이며 발행자/관측 진위 인증이 아니다. source hash4개도 서명이나 원본 Git bytes 인증이 아니다.
  런타임은 등록 주체/IAM/Plan 승인·Clock을 신뢰하므로 실제 PASS를 DR GO로 확장하지 않는다.
- 각 조회의 안전한 필드만 Evidence에 저장한다. 실패 조회에서 오래된 성공 데이터를 가져오지 않는다.
  기존 raw input은 별도 등록자가 보관한 객체이므로 Adapter가 그 내용까지 삭제/세척했다고 주장하지 않는다.
- confirmed mismatch가 일부 조회 실패나 stale 메타데이터와 공존하면 FAIL을 보존한다.
  check와 Finalize 사이 입력 소실·변경은 재읽기로 NV/FAIL 처리하며 이전 PASS를 갱신하지 않는다.
- same-RUN 재전달은 기존 check를 반환하지만 Finalize에서 TTL/bytes/source를 재검토한다. 저장 부분 실패 시
  create-only 충돌/HOLD가 남을 수 있다. 자동 resume/덮어쓰기 대신 원인 확인·새 RUN을 사용한다.
- manifest/evidence/check/report는 S3에 보관하고 Lambda 메모리/tmp에 실행 상태를 의존하지 않는다.
  관리자 삭제·버전 변경까지 막는 불변 보관은 아니다. 자동 GC/보존 기간/삭제 권한·WORM은 별도 설계한다.
- direct Delivery network probe/DB 연결/OpenStack VM·PTY·채널 생성이 없어 해당 자원 lifecycle/cleanup은 해당 없음이다.
  기존 collector SDK clients와 S3 streaming body close는 코드·기존 회귀에서 확인했다.
- ASL 종료는 복구 성공이 아니다. 상위 timeout/States.Runtime/payload 등 Catch 외 실패는 여전히 실행 감시가 필요하다.
  Lambda 동시성1/IAM·timeout은 미배포 구성 검증이며 실제 가용성·SLA를 보증하지 않는다.

## 실행·Evidence와 독립 검토

현재 소스에서 repository199 PASS, handed138 PASS, 예제4쌍 PASS, skip0.
Terraform fmt/init(readonly)/validate와 mock3 PASS. SDK ZIP2221 members/코드 ZIP13 members를 생성해
ZIP/sidecar/member hashes를 대조했다. SDK test는 isolated Python `-I`에서 boto3/botocore와
새 Delivery Adapter를 import한다. 별도 code ZIP에서 실제 Delivery Handler PASS/HOLD도 실행했다.
실제 Handler/FakeS3/제한 ASL interpreter는 통합 시험이지만 AWS ASL validation/runtime·실서비스 E2E를 대체하지 않는다.
실제 외부 접근은 Jira/Confluence/GitHub 읽기와 Git 조회뿐이며 AWS/Argo/Kubernetes·인프라 배포는 수행하지 않았다.
이전 고정 GitOps4file 준비 기록은 역사 Evidence이며 이번 새로운 실환경 검증으로 합산하지 않는다.
실행 로그·portable command와 의존성 pin은 validation/운영 문서/Terraform README로 재현할 수 있다.

구현하지 않은 reviewer `/root/review_target_identity`가 전체 누적 diff와 최신 SSOT/consumer 경계를 독립 확인했다.
D1/D2/D3 발견·수정 재확인, repository199/handed138/예제4/Terraform3의 별도 PASS와 문서/패키징 경계를 검토했다.
검토 한계는 실제 AWS/S3/IAM/Argo/Kubernetes/SSM·Lambda Linux/Step Functions/DR 실환경 미실행이다.
reviewer가 audit/validation inventory78개와 validation 자체1개, 원본 로그·ZIP·역사 보존을 독립 대조했다.
누적79개 파일의 stage/worktree/새 Windows checkout 바이트 일치도 publication 전에 확인했다.

## 판정

**제안된 오프라인 Delivery Adapter 연결 범위는 PR 가능**이다. 위 수정 후 관련 회귀와 독립 리뷰를 통과했다.
Draft 유지하며 전체 Phase1/LBT-60/운영 DR 완료를 뜻하지 않는다. 현재 all-PASS도 HOLD/false/false다.
실제 읽기·보관소/IAM·운영 Plan/원본 진위·active 증명·실 Lambda/ASL 통합 검증은 후속이다.
배포·merge·DR 전환·외부 메시지 전송 승인을 이 판정에서 도출하지 않는다.
