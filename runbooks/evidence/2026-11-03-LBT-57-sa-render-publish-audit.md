# LBT-57 · GitOps SA 소유권 렌더 검사 원격 반영 Audit

2026-11-03 KST. PRE_MERGE_AUDIT.md 전체 절차 적용. 사용자 요청은 변경된 합의를 검증하는 절차를 **기존 Draft Infra PR #38에 원격 반영**하는 것이다. Merge·AWS 적용·GitOps/DR 활성화·Jira/Confluence 수정·담당자 메시지 전송은 수행하지 않는다.

## 버전·전체 변경 검토

PR base `2b494893bb13fe75f10442868e039739e15648bb`, 기존 원격 HEAD/expected parent `b75b0213fc666943313f649b55cbf6ed26b11b17`, remote branch `feat/LBT-57-osaka-pre-g5`. 별도 worktree/branch `codex/lbt57-publish-sa-render`로 기존 dirty 작업물을 보존했다. 기존 PR149파일 + 신규 unit1/Audit2 = **전체152파일**, 이번 delta는 **11 source + Audit/results2 = 13파일**이다.

[results](2026-11-03-LBT-57-sa-render-publish-results.json)에 전체150개 소스/과거 Evidence의 파일별 목적·LF 정규화 hash·이번/승계 검토 범위를 기록했다(자기 Audit/results2 제외). 이번11개는 실제 테스트 worktree byte hash와 원격 Git LF hash를 함께 기록한다. 동일 실행 코드에 대해 Windows CRLF↔Git LF 정규화만 허용하고 원격 tree와 재대조한다.

전체149 기존 파일은 [이전 전체 검토](2026-10-29-LBT-57-final-file-review.md), [Delivery/Infra 최종 감사](2026-10-30-LBT-57-delivery-infra-audit.md) 및 그148개 manifest와 대조했다. 기존 results 자체1개를 제외한 파일 집합이 정확히 일치하며 hash 차이는 b75의 SA 삭제 chart와 bootstrap/foundation 기본값3파일뿐이다. 이3개는 최신 합의에 맞음을 직접 재검토했다. 이전 감사의 모든 시험을 이번에 새로 전수 재실행한 것처럼 표시하지 않는다. retained shared EKS/VPC/RDS, moved 주소/default, source backup0 opt-in, 전체 SG quarantine 교체, 최소권한/Replica precondition, Namespace keep/cleanup·승격 후 state 재대조 경계를 재검토했다.

최신 main `ca66c4d`도 fetch했다. PR base 이후 Budgets root·Seoul ALB 변경이며 이번 delta와 겹침 없다. 기존 base의 service capacity는 이미 SPOT로 확인돼 과거 댓글의 ON_DEMAND→SPOT 회귀 주장을 이번 scope의 확정 결함으로 채택하지 않았다. 원격 HEAD 변경 시 재조회하고 기존 parent 위로만 fast-forward한다.

## 최신 SSOT

- **최신 사용자 원문:** ServiceAccount는 GitOps가 create:true로 생성, Infra는 같은 namespace/name의 Pod Identity 연결, Namespace·SPC는 Infra 소유 유지. 후속 진욱 커밋의 기본값 backend를 유지한다. 과거 LBT59 #11047/11048의 Infra SA/create:false 방향은 현재 합의가 아니므로 복원하지 않는다.
- 이번에 직접 재조회: Jira LBT57/59 본문·최신 댓글, Confluence [Gate v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398877), [D24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749), [Sprint03 v7](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/46202881). G5 전 준비·실제 유료 실행 승인·실제 G6 검증 경계를 유지한다. 기존 Seoul Source 삭제/새 fixture 제안은 실행 승인이 아니다.
- GitOps #96 HEAD `e85f0755a2c4fff2dbfc8a56bfb545e8efc40db0`를 직접 확인하고 해당 read-only checkout의 tracked14개 Application/values/common-app 의존성 hash로 고정했다. ignored pyc는 출처에서 제외한다. #96 mergeable=false는 그대로 남는다.
- CONTRIBUTING.md 및 하위 AGENTS/TESTING 유무를 확인했다. HTTP/Connector/Realtime/DB physical migration/Backend application runtime 구현 변경은 없고, 해당 저장소 owning 계약을 수정하거나 제품 E2E 완료를 주장하지 않는다. 영향 계약은 GitOps chart→Pod SA/CSI file→Infra namespace/SPC/identity handoff다.

## 이번 파일별 목적

| 파일 | 요구사항·영향 |
|---|---|
| `aws/terraform/environments/osaka/bootstrap/README.md` | Namespace/SPC/controller lifecycle and no app sync; GitOps Backend SA consumer contract |
| `aws/terraform/environments/osaka/bootstrap/tests/bootstrap.tftest.hcl` | Namespace/SPC/controller lifecycle and no app sync; GitOps Backend SA consumer contract |
| `aws/terraform/environments/osaka/bootstrap/tests/render.py` | Namespace/SPC/controller lifecycle and no app sync; GitOps Backend SA consumer contract |
| `aws/terraform/environments/osaka/preflight/deployment.example.json` | Review-only input and state/identity/approval boundaries |
| `aws/terraform/environments/osaka/warm-standby/README.md` | Osaka VPC/EKS/private Replica, scoped Pod Identity and handoff; no automatic promotion |
| `aws/terraform/environments/osaka/warm-standby/tests/standby.tftest.hcl` | Osaka VPC/EKS/private Replica, scoped Pod Identity and handoff; no automatic promotion |
| `runbooks/operations/aws-osaka-delivery-infra-readiness.md` | Operational ownership, stop/approval/cleanup and known unverified boundaries |
| `runbooks/operations/aws-osaka-pre-g5.md` | Operational ownership, stop/approval/cleanup and known unverified boundaries |
| `runbooks/security/aws-osaka-security-handoff.md` | Operational ownership, stop/approval/cleanup and known unverified boundaries |
| `scripts/tests/test_osaka_backend_contract.py` | Offline preparation/capacity/cost/fencing validators and negative regressions |
| `scripts/tests/test_osaka_prepare.py` | Offline preparation/capacity/cost/fencing validators and negative regressions |

Source fixture SQL/harness·목요일 메시지/준비표와 이전 미커밋27파일 Audit는 포함하지 않았다. pre-g5에는 SA 소유권 행만 반영하며 unpublished fixture 문서 링크를 넣지 않는다. 이번 감사2파일은 검증 로그·소스hash·재현/제한을 공유하기 위한 산출물이다.

## Findings → 수정 → 회귀

| ID·심각도 | 수정 전 위치·조건·영향 | 수정/검증 |
|---|---|---|
| F-SA/P1 | parent render.py95–100/157: Infra SA next()/create:false·PR89 전용 경로가 최신 GitOps SA 계약을 잘못 거부 | Infra Backend chart SA0/SPC1, 공식96 실제 common-app SA1/PodSA, create:true 및 legacy false 거부; 새12회귀·실제 Helm PASS |
| F-INPUT/P1 | parent example.json80: osaka-backend 명시값이 default backend를 override해 연결 불일치 | example backend·생성 두 tfvars backend·old handoff 거부/partial package 없음 테스트 PASS |
| R-01·R-02/P2 | 앞선 로컬 중간 구현: namespace생략 SA/SPC 중복이 aggregate 필터를 우회 | 개별 Backend chart 모든 SA 거부·SPC 전체 개수1 검증, namespace생략/foreign·중복 반례 PASS |
| P-01/P2 | security-handoff.md9/12: active 인수표에 create:false/Infra SA 순서 잔존 | 수정 전 사용자 보고 후 GitOps 생성/Infra Namespace·SPC 선행으로 정정. reviewer 확인/문구 대조 |
| DOC-NAME/P3 | pre-g5.md21: Seoul SA 이름 재사용 금지가 canonical backend와 충돌 | 수정 전 보고 후 금지 대상을 실제 cluster/Secret ARN/association 참조로 한정 |

수정 전 findings는 사용자 commentary로 보고했다. 이번 새 QA에서 code failure/skip 없음. 초기에 pre-g5 텍스트 선택 assertion이 마침표 차이로 실패해 행 단위로 선택했고, workflow 디렉터리 조회는 부재를 확인했다. 이 준비 단계 오류를 제품 실패나 CI 성공으로 바꾸지 않는다.

## 요구사항 추적성

| 요구·AC | 구현/자동 검증 | 이번 실제 결과 | 실환경·공백 |
|---|---|---|---|
| GitOps SA 생성/Infra SA0 | render.py validate_backend_contract/consumer/candidate, BackendContractTests | Python46 중 새12, 실제 공식96 Helm SA1/Pod 참조 PASS | 실제 live SA ownership/adoption 미검증 |
| Pod Identity·동일 namespace/name | foundation default/explicit trust·association/handoff, bootstrap handoff tests, assembler identity 회귀 | foundation22/bootstrap12 Mock, labbit/backend consumer 대조 PASS | AWS IAM/Agent 인증 증거 아님 |
| Namespace/SPC는 Infra | Namespace exact1/Restricted4downgrade, Backend SPC exact1, GitOps NS/SPC0/Namespace관리 override 거부 | actual Helm11release·5candidate negative·단위 중복/누락/foreign/namespace생략 PASS | admission/PSA/Istio주입·실ArgoSync 미실행 |
| file-only CSI/AWSCURRENT/Secret 최소권한 | 기존 audience·syncSecret/RBAC·alias/env/mount 검증 유지 | 8 upstream SHA256·CSI/권한/읽기전용 반례 PASS | Secret read/rotation/실DB SQL접속 미실행 |
| 공식 Application과 실제 common-app 일치 | source/path/단일 values/추가override·CreateNamespace/managed metadata 거부; legacy는 최신기준 적용 | 고정96 Application/values+actual Helm PASS, override/legacy false 거부 | Argo repo credential/targetRevision 선택·실제 wiring 미검증 |
| LBT57 G5전 IaC·실행/정리 준비와 G5후 실환경 분리 | 기존 보호/분리state/승인=false·문서 경계 유지 | 로컬 검사 갱신 및 원격 준비 코드만 | G5 GO/예산·실행창/Source·Ledger/실제Output·G6 미완료 |

## 실패·보안·수명주기

잘못된 SA/namespace/PodSA·SPC누락/중복/foreign·create:false·읽기쓰기/aliaspath·replicas1은 거절한다. 공식 경로가 있으면 오류를 legacy fallback으로 숨기지 않는다. 지원하지 않는 source/options/inline Helm overrides는 검토 없이 무시하지 않는다. updater는 old HEAD를 기대값으로 고정해 다른 커밋을 덮어쓰지 않고, rejected lease이면 재조회한다.

실제 런타임 mutation·동시성·restart·provider 재시도·resource adoption/rename/cleanup은 이번 코드 변경에 해당 없음. namespace keep/CRD·SA 상태는 실환경 조회 전 추정하지 않는다. 기존 writer·DB/snapshot/KMS/공유 state/DNS와 다른 actor를 자동 삭제하지 않는다. promotion 후 DNS만 되돌리는 rollback이나 state 새로 만들어 blind apply하는 경로는 추가하지 않는다.

실제 SecretValue/DSN/token/state·전체 Helm 렌더의 generated credential은 공유 Evidence에 저장하지 않았다. fixture ARN과 안전한 요약 로그만 포함한다. chart checksum 확인은 로컬 다운로드 검증이며 실제 helm_release apply의 digest 강제·이미지 취약점/실제 K8s 호환성/용량·부하 보장이 아니다. backend-contract chart 기본 values의 남아 있는 serviceAccount 키는 템플릿이 사용하지 않으며, 실제 Mock 계획은 backend를 handoff와 검사에 전달한다. SA가 다시 추가되면 새 검사가 거부한다.

## 실행·재현·한계

이번 반영용 별도 worktree에서 Python **46 PASS/0skip**, bootstrap **12 Mock PASS**, foundation **22 Mock PASS**, 두 root validate/fmt-check 및 diff-check PASS. 실제 Helm11개 release lint/template, upstream8checksum, 공식96 common-app 및 negative5/Namespacedowngrade4 PASS. Terraform은 mock_provider와 command=plan이며 AWS actual plan이 아니다. 이전 로컬50에는 이번 범위 밖 source fixture cleanup4가 포함돼 있었고 원격 대상46과 혼동하지 않는다.

환경: Terraform1.15.8, Helm3.18.6, Python3.12.14/PyYAML6.0.3. 각 root `init -backend=false -input=false -lockfile=readonly` 후 validate/test. Python capacity 의존성은 scripts/requirements-capacity.txt로 준비한다. 실제 Python runtime을 사용하고 WindowsApps alias는 사용하지 않았다. 고정 GitOps checkout에 charts/common-app 전체가 필요하다. 정확한 명령·로그·해시는 results와 bootstrap README에 있다.

두 root init은 local providers/modules만 준비하고 remote backend는 초기화하지 않았다. Mock teardown 완료, 실제 AWS 자원 생성·삭제 없음. ignored .terraform/.local 캐시·비민감 로그를 보존했다. foundation의 기존 EKS resolve_conflicts deprecation4경고는 그대로 기록했으며 공유 모듈을 이 범위에서 바꾸지 않았다. .github/workflows는 현재 Infra 소스에 없고 새 CI workflow도 추가하지 않으므로 로컬 PASS를 원격 CI PASS로 표시하지 않는다.

미실행: 실제 AWS plan/apply/권한·state 확인, ArgoSync/PodIdentityauth/CSI Secret읽기/admission, Source생성/복제/승격/Failback/RTO·RPO 및 기존 unchanged suite의 이번 전수 재실행. 과거 realmetadata/비용 관측을 현재 live 사실로 승격하지 않는다. 기존 evidence는 각 hash/시점에 한정한다.

## 독립 리뷰와 판정

`/root/dr_design_review`가 이번11 source·전체149 기존inventory/prior148manifest+3SA변경·주요공유경계를 독립 검토했다. unit46을 별도 실행해 PASS했고 P-01을 발견해 수정 후 확인했다. 최종13파일 범위, source11의 원문/LF hash, 전체PR manifest150의 집합/LF hash, safe log5개와 GitOps tracked14 hash를 독립 대조해 일치를 확인했다. Mock12/22 및 실제 Helm 검증은 원문 로그를 검토했으며 독립 재실행은 unit46에 한정한다. 남은 confirmed finding은 없다.

이번 변경의 pre-merge audit와 기존 PR38 브랜치 원격 반영 준비는 통과했다. 이 판정은 PR 전체 merge 또는 실환경 실행 GO가 아니다. 원격 쓰기는 사용자 요청 범위인 같은 PR 브랜치의 expected-head 검증을 포함한 fast-forward 커밋 반영만 수행한다.
