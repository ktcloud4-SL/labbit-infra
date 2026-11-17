# LBT-60 AWS 첫 조회 전 오프라인 준비 Audit

## 목적·버전·범위

사용자 요청: AWS 조회 검증 전까지 필요한 준비를 진행한다. 실제 AWS/Argo/Kubernetes 조회·S3 업로드·배포·복구는 제외한다.
2026-11-10 Windows/Python3.12.14/Terraform1.15.8/provider5.100.0에서 실행했다.
저장소 `ktcloud4-SL/labbit-infra`, branch `codex/feat/LBT-60-dr-precheck-executor`, Draft #51.
시작 HEAD `841cc539f7c8ecf6ebf3a6f14c5a0e46e158cd26`, merge-base `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`.
최신 main `40f37253f449b8ec728793d37aae1ad9d1df1c44`의5개 Seoul 관측 Secret 변경은 비중첩이다.
main 변경을 삭제로 취급하지 않고 merge-base→HEAD+index/worktree/untracked 전체를 검토했다. rebase/merge는 하지 않았다.

사용자 PRE_MERGE_AUDIT와 CONTRIBUTING을 직접 읽었으며 scoped AGENTS/TESTING은 없다.
Confluence60850179 v9(2026-11-10T05:46:27.622Z), D-24/6815749 v13, Jira LBT-60 본문/AC/댓글11179
(updated2026-11-10T16:02:28.530+0900)를 직접 다시 조회했다. 초안·Plan 문자열은 팀 채택/운영 승인이 아니다.
현재 infra 저장소에 contracts/http·connector·realtime, db/migrations, runtime, docs/backend owning 경로는 없다.
전체 diff는 메타데이터 조회/판정·저장·배포 준비뿐이며 HTTP/WSS/Connector/DB schema·Mutation 계약은 변경하지 않는다.
D-24의 Reconciliation 전 자동 Mutation 금지와 운영자 판단 원칙은 그대로 유지한다.

## 전체 diff 검토

validation의 `file_inventory`는 파일별 목적·정확한 SHA256을 포함한다. 검토에서 제외한 변경 파일은 없다.
누적 Lambda9·판정기/오프라인 helper·138 tests/4pairs·공통7Target/UTC/TTL·S3/FileStore·CLI·ASL·IAM/Terraform·CI·운영자료와
새 준비 producer/검증 consumer/계획 예시/미추적 파일을 함께 확인했다. 이전17개 LBT60 Evidence는 HEAD 바이트 그대로 보존했다.
원본 인수 manifest28개 중24개 동일/4개 의도적 변경도 다시 비교했다. 새 준비 도구는 Lambda ZIP에 넣지 않는다.
런타임13코드/SDK는 이전 Delivery HEAD와 동일하지만 현재 소스에서 패키지를 새로 만들고 member/소스 해시를 재검증했다.
ignored SDK·테스트 의존성·묶음/ZIP은 fixture이며 재현 방법은 첫 조회 문서·Terraform README에 있다. 자격정보를 수집하지 않았다.

## 수정 전 Findings

| ID·심각도 | 수정 전 파일/라인·재현 | 영향·근거 | 수정·회귀 |
| --- | --- | --- | --- |
| READY-1/P2 | 새 로컬 scripts/dr_precheck_readiness.py:106–120의 초기 package_check. 코드13개만 든 ZIP에 sdk_vendored/pinned versions를 주장하고 일치하는 sidecar/ready 해시 재계산 | SDK가 실제0개여도 OFFLINE_BYTES_VERIFIED_ONLY 반환. 실조회 전 배포 패키지 검사 누락. DR GO는 없음 | SDK필수7 root/init·7 dist-info METADATA 실제 Name/Version/중복헤더·boto3/botocore AST version 검사 추가. code-only 위장·METADATA 실제버전·모듈 실제버전 3개 회귀 PASS |
| READY-2/P3 | aws-dr-first-read.md:60 및 초기 이 Audit:66에서 Pod LIST를 metadata 접근으로 설명 | 실제 list 권한은 spec/status/평문env 포함 전체 Pod 응답 접근 가능. 권한 검토의 범위 축소 오해 | 사용자에게 수정 전 보고 후 공식 Kubernetes Authorization 문서와 대조해 문구 수정. 권한·실행 소스 변경 없음, 기존 Role 회귀 유지 |

독립 reviewer가 직접 재현했고 사용자에게 파일/라인·영향·필요 회귀를 보고한 후 부모가 수정했다.
초기16개 PASS는 위 반례를 포함하지 않았다. 수정 후19개 PASS, partial/extra2개 추가 후21개가 전체220에 포함됐다.
추가 confirmed finding은 검토한 범위에서 없다. 초기 결과를 최종 소스의 검증으로 확대하지 않는다.

## SSOT 추적성

| 요구사항/AC | 원문·버전 | 구현·경계 | 실행한 테스트·Evidence | 실환경·공백/판정 |
| --- | --- | --- | --- | --- |
| 실제 조회 전 준비만 수행 | 사용자 현재 요청 | readiness.py prepare/verify, 실제 client/credential chain 호출 없음 | readiness21, 실제 CLI prepare/verify, socket/AWS factory 금지 fixture | 오프라인 준비 충족; AWS 인증/조회 미실행 |
| 공통 RUN/Plan/Target7필드·명시TTL/복제정책 | 계약v9 §11–15 | validate_plan→실제 workflow.begin 임시 store, 별도 delivery_plan | invalid mode/region/account/stage/policy/TTL/extra/credential/KMS/logretention 거부; 생성 request→실제 executor | 운영 Plan 승인·실리소스 확인 미검증 |
| 최소 prepared·active 구분 | 계약v9/D-24v13 | prepared만 준비 허용, 기존 active Adapter NV | active 입력 거부, 기존 Delivery22·순수 판정기 회귀 | active Pod 소유권/digest/Secret mount 기능 후속. 준비 완료≠Warm Standby 실증 |
| 정확한 읽기 범위·비밀값 제외 | 계약v9/기존 collector | read_policy, roles, exact fields·정형 예외 | RDS/EKS exact ARN·CloudWatch Osaka, Role get/list만·Secret 권한 없음 | 실제 IAM/SCP/RBAC/RoleBinding·kubecontext 신뢰 미검증 |
| 실행 소스와 배포 패키지 일치 | 사용자 요청/기존 배포 구성 | package_check·ZIP/sidecar/hash·SDK contents | READY-1 세 회귀·runtime 소스 변경·SDK/ZIP/hash 위조 거부, isolated 기존 SDK/Handler 시험 | Windows/CI Python package 검증; 실 Linux Lambda 미검증, 공급망 서명/출처 인증 아님 |
| 생성 전용/실패·부분 결과 안전성 | 계약v9 Evidence·RUN 원칙 | output .local 제한·create-only·완료표시 마지막 | 기존 폴더/부분 생성 재사용 거부·marker 없음·extra/missing·경로·중복JSON/NaN·출력 비노출 | 개인 로컬 디렉터리 신뢰. 운영 S3 불변 보존 미검증 |
| 모두 PASS도 HOLD/권한 미부여 | 사용자/계약v9 §15/D-24 | 준비 status와 Check PASS 분리, runtime HOLD 유지 | GO변경 거부, 모든 새출력 false/false/HOLD, 기존 all3PASS 제한ASL 통합 | 실제 Lambda/ASL 미실행, 복구 승인 없음 |
| LBT60 Freeze/기수락 작업/Reconciliation/Writer격리 | LBT60 본문 | Mutation 없음 | no-mutation/기존 scope 회귀 | 실제 작업 제어·SingleWriter 미구현/미검증, 이번 준비 범위 제외 |
| LBT60 DB→Compute→Health→Traffic·API/WSS/Connector 정합성 | LBT60 AC1/2 | 읽기 준비만 | 해당 실제시험 없음 | 전체Failover 미충족·후속 |
| LBT60 RTO/RPO·Failback/재보호·비용/정리 | LBT60 AC3/4/5/D-24 | 클라우드 자원 생성 없음, 고정 목표 추가 없음 | Terraform mock teardown/기존 비용모델 회귀만 | 공식RTO NOT MEASURED/시간형RPO NOT VERIFIED; 실제회차 별도 |

## 실패·보안·수명주기 분석

- 입력 exact key/형식/Target/계획·동일 계정 오사카KMS, duplicate JSON/NaN·크기 제한을 검토했다.
  실식별자는 알 수 없으므로 합성 예시에서 추측하지 않는다. 타입/입력 오류 시 CLI는 정형코드/HOLD만 출력한다.
- prepare는 pinned SDK를 먼저 검사하고 새 디렉터리를 예약한다. 부분 파일이 남으면 marker가 없거나 검증이 실패한다.
  자동 삭제/overwrite 없이 새 경로를 사용한다. verify는 extra·missing·하위 directory·link/junction을 거부한다.
  동시 prepare는 한 mkdir만 성공하며 기존 자료를 고치지 않는다. 로컬 root/작성자는 신뢰 경계로 원격 공격자 인증을 대체하지 않는다.
- 입력/모든 파생 파일 hash를 바꿔도 독립 Plan에서 재생성한 request/IAM/tfvars 내용과 비교한다.
  일치하는 hash 자체는 Plan 승인·원본 관측 진위·발행자 서명·업스트림 SDK 신뢰를 입증하지 않는다.
- SDK 필수내용과 실제 버전·현재 runtime byte를 검증하고 ZIP 중복member/크기 상한을 확인한다.
  공격자가 검증기/소스/Plan 전체를 바꿀 수 있는 로컬 권한 경계 밖의 진위 보장은 하지 않는다.
- bundle은 현재 위치/소스를 기준으로 묶으며 이동/소스 변경 시 재생성한다. verify 자체는 파일을 수정하지 않는다.
  CLI 종료0도 업무 PASS나 실제조회 성공이 아니다. readiness 파일은 검증 명령으로 다시 확인해야 한다.
- IAM/RBAC JSON은 선언 생성만 한다. Pod LIST는 labbit namespace 전체 Pod 응답(spec/status·평문env 포함 가능) 접근 범위이며 label은 권한 경계가 아니다.
  Evidence의 선별 필드 저장은 조회 권한 범위를 제한하지 않는다.
  RoleBinding·추가 auth·실서비스 접근은 생성하지 않는다. 실제 자격/계정/리전/Clock/S3 접근성은 첫 실조회에서 확인한다.
- DB·VM·PTY·DNS/SSM/Connection 자원을 만들지 않아 해당 cleanup/lifecycle은 해당 없음이다.
  생성한 로컬 bundle/ZIP은 ignored 아래 보존하며 비밀정보·실제 provider 응답은 없다. 기존 collector client와 streaming body close 회귀는 유지한다.

## 실행 결과와 재현

현재 소스 repository220 PASS(readiness21 포함), 인수138 PASS, 예제4쌍 PASS, skip0.
Terraform fmt/init(readonly)/validate/mock3 PASS. SDK ZIP2221/코드ZIP13 member/hash·현재 runtime bytes 일치.
실제 오프라인 prepare/verify CLI를 합성 Plan으로 실행해 준비10파일을 생성하고 검증했다.
원본 command/UTC/exit/stdout/stderr, tested source와 bundle 파일 hash는 validation에 기록했다.
재현은 `runbooks/operations/aws-dr-first-read.md`, 의존성 pin/전체 테스트/TF mock은 배포 README를 따른다.
개인 helper는 위 문서와 validation의 명령을 순서대로 실행하는 로그 수집기일 뿐 필수 런타임 의존성이 아니다.
실 AWS·Argo/Kubernetes·S3·IAM·KMS·Lambda/ASL·DR E2E는 미실행이다. Fake/Stubber·제한ASL·실제로컬Git·package 검증을 구분한다.
실제 외부 조회는 SSOT/GitHub/Git/공식 AWS·Kubernetes 문서뿐이며 인프라 API를 호출하지 않았다.

독립 reviewer `/root/review_target_identity`는 구현하지 않았으며 동일 누적diff/최신SSOT/consumer/문서·실패 경계를 재검토했다.
READY-1 재현/수정 확인, repository220·인수138·예제4·TF3을 별도 실행했다. 실환경 미검증이라는 동일 한계가 있다.
READY-2의 문구만 테스트 후 정정했으며 validation에 이전/현재 문서 해시와 실행 소스 불변을 별도 기록한다.
독립 reviewer가 최종 inventory84+validation1, 원본로그12·SDK/bundle·역사17 보존을 대조했다.
누적85개 파일의 index/worktree/새 Windows checkout 바이트 일치도 publication 전에 확인했다.

## 판정

**오프라인 첫 조회 준비 범위는 PR 가능**이다. 제안된 준비 도구·입력/권한/ZIP·절차와 관련 회귀/독립 검토를 충족했다.
실제 계정·운영 Plan·인증·권한 적용/리소스 상태·보관 진위·Lambda/ASL은 실제 검증 전까지 미확인이다.
이는 Phase1/LBT60 전체 완료나 복구 실행/배포/merge 권한이 아니다. Draft 유지·모든 결과 HOLD/false/false를 유지한다.
