# LBT-57 Namespace·Secret·CNI·RDS 인수 최종 audit

2026-10-30 KST, PRE_MERGE_AUDIT.md 전체 읽기/적용. 요청 범위는 희철의 Infra 4개 선행조건 확인·수정·로컬 검증·Draft PR38 업데이트다. AWS 적용/접속, 실제 plan, GitOps 변경/활성화, 팀 메시지 전송은 범위 밖이며 수행하지 않았다.

## 검토 기준·전체 변경

Repo ktcloud4-SL/labbit-infra, branch feat/LBT-57-osaka-pre-g5. PR base `2b494893bb13fe75f10442868e039739e15648bb`, 작업 전 HEAD `bfa748fc517e716b2c3f02f2edd5d93c708e1a5c`. main fetch 확인 `452501baf8283e16c8b7640c6a43ab111ba3edea`(budgets root 변경, 겹침 없음). 현재 전체 PR inventory 및 LF 정규화 SHA256은 delivery-infra-results.json에 기록한다. 전체 기존 파일은 final-file-review.md/기존 security audit와 DB audit에 대조하고 영향 경계를 재검토했다. 과거 전체 검토/실행을 이번 신규 전수 재실행으로 표시하지 않는다.

| 신규 delta 파일/그룹 | 요구·검토한 영향 경계 |
|---|---|
| bootstrap/namespace.tf | 별도 Infra Namespace release·backend dependency·파괴 보호 |
| bootstrap/charts/app-namespace/{Chart.yaml,values.yaml,templates/namespace.yaml} | 최초 생성 PSA6라벨/injection·single owner·keep lifecycle |
| bootstrap/main.tf | backend_contract create_namespace=false·Namespace 선행 dependency |
| bootstrap/charts/backend-contract/templates/contract.yaml | DSN alias 유지·AWSCURRENT stage 명시, version pin/값 관리 없음 |
| bootstrap/outputs.tf | Namespace owner/Secret version 인수, admission/mount proof=false |
| bootstrap/tests/bootstrap.tftest.hcl + tests/render.py | namespace 분리·target dependency closure·11release 렌더·실 GitOps snapshot parity/negative tests |
| capacity/addons.json | Osaka CNI standard mode 명시, 기능/agent/예산 유지 |
| warm-standby/outputs.tf + tests/composition.tftest.hcl | 선언 DB subnet/SG/5432 및 CNI 계약 전달·승인/실집행 false |
| scripts/osaka_capacity.py | 실제 Mock addon config/schema 비교·CNI설정 변조 negative2추가 |
| bootstrap/README.md + security/aws-osaka-security-handoff.md | 기존 Namespace/보안 책임 설명 갱신 |
| operations/aws-osaka-delivery-infra-readiness.md | 4개 선행 순서/소유권/운영 입력·실환경 Acceptance |
| 본 audit + delivery-infra-results.json | 실행결과·SSOT·파일 해시·실패/미검증·독립리뷰 |

GitOps는 PR89 HEAD `f68c9d30155f7c23e9201ae62c7e14d3fbcd01d7`의 Namespace/NetworkPolicy/Backend·Web 후보, README/보안 인수 및 Argo의 기존 inert valueFiles 경계를 읽었다. dirty 로컬 GitOps checkout을 수정하지 않고 해당 commit의4파일을 `.local/osaka/gitops-pr89`로 추출해 검증했다. snapshot은 재현용 ignored 자료이며 원격 commit/path/hash로 고정한다. HTTP/Connector/Realtime/DB migration/Backend runtime 구현은 변경하지 않았다. 영향 계약은 DSN file/SA·namespace/Pod admission·DB egress이며 GitOps가 기록한 raw DSN LoadDSN 계약과 유지한다. Backend Go 구현은 이번에 별도 재실행/전수검토하지 않았다. 새 애플리케이션 기능/DB schema/PTY채널 변경은 해당 없음.

## 수정 전 findings

**F-N1/P2** — bfa748f `bootstrap/main.tf:98–109`, `charts/backend-contract/templates/contract.yaml:1–20`. backend_contract가 create_namespace=true로 라벨없는 앱 Namespace를 만들고 차트에는 SA/SPC만 있어, 후속 첫 앱/Job Pod 전에 PSA Restricted가 적용된다는 보장이 없음. 사용자·Security 원문의 Restricted1.36 및 희철 최초생성 순서 요구 위반 가능. 코드 분석/독립 reviewer 확인 후 **수정 전에 사용자에게 파일·재현·영향·수정/회귀 방향을 보고**했다. 별도 Infra-owned Namespace에 라벨 포함 생성→backend_contract dependency로 보완했다. target Mock plan의 dependency closure 및 실제 Helm 렌더·downgrade 반례로 검증했다.

CNI 기본 standard의 초기 허용은 기존 동작이며 이번에 확인된 버그/strict 채택 결정으로 바꾸지 않았다. 이를 명시하고 보안 수용/실집행 검증을 HOLD에 포함한다. GitOps RDS egress 공백은 명시적으로 계획된 No-Go이며 Infra SG만으로 활성화 완료라고 하지 않는다.

## 최신 SSOT·AC 추적

직접 확인: LBT57 updated10/29 09:35, LBT59 updated10/30 15:17 #10940·10941, D24v13, 보안 Task page19398776 v12, CONTRIBUTING/하위 AGENTS·TESTING 부재, 사용자 최신 요청·보안 회신. 기존 보안 문서의 VAP는 조건부/P1이며 실제 Osaka Policy/Binding은 확인되지 않았다는 최신 GitOps 기록과 일치한다. 임의 구현/해제하지 않는다. 이전 담당 지은 기록과 최신 실행 Security Owner 주희를 구분한다.

| 요구·원문 | 구현/자동 검증 | 실행·판정 | 실환경 공백 |
|---|---|---|---|
| [LBT57](https://samsunglions.atlassian.net/browse/LBT-57), [D24v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749): Warm Standby/승인후 실제 실행 | 기존 medium3대·역할·별도state 유지 | 이번 Mock30·정적 capacity2profile PASS | G5·실제 plan/apply·Drill 미실행 |
| 희철 요청1/[LBT59 #10940·41](https://samsunglions.atlassian.net/browse/LBT-59): 최초 Namespace PSA | Namespace 별도 Helm chart/release·backend depends_on·create_nsfalse | Namespace6labels/keep/target closure, downgrade4, GitOps후보 labels parity PASS | server admission/주입/예외 검증 안 함. VAP확정/정책·Binding 인수 대기 |
| 요청2: Pod Identity/Secret version | 기존 trust/association·파일 alias 유지, SPC AWSCURRENT, 두 output계약 | foundation IAM회귀 및 SA/CSI/DSN 후보 parity·반례4 PASS | Secret version 존재/값/권한/CSI mount/rotation/DB 읽기 미검증 |
| 요청3: VPC CNI 집행 | addon enableNetworkPolicy true, standard env, before_compute 기존 유지 | pinned schema + 실제 full-composition Mock addon config 대조·CNI변조 negative2 PASS | standard 초기defaultallow 수용/PolicyEndpoint/실제Allow-Deny·Istio/ENI미검증 |
| 요청4: RDS5432 | private Replica·nodeSG5432 기존 유지, DB subnet/SG/port output 전달 | foundation SG/replica 회귀 및 output 테스트 PASS | NP5432 후보미허용·route/NACL/실제ENI/SQL/TLS미검증. nodeSG는Backend외동일SG도허용 |
| [보안Task v12](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398776), PR89 | PSA/NP·VAP 소유권·기준 불명확 부분 분리 | 문서/producer-consumer대조 | VAP 실제정책NOT VERIFIED, Web PENDING_CNI_PORT_PARITY, Recreate PENDING_CHART 유지 |

공식 근거: [PSA namespace labels](https://kubernetes.io/docs/tasks/configure-pod-container/enforce-standards-namespace-labels/), [CNI startup standard/strict](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy-configure.html), [CNI 제한·Service port](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html), [ASCP stage/alias](https://docs.aws.amazon.com/secretsmanager/latest/userguide/ascp-examples.html). 구현과 주장 범위 확인에 사용했으며 실환경 증거로 취급하지 않는다.

## 실행 Evidence·재현·실패 구분

Windows PowerShell/Terraform1.15.8·locked AWS5.100/Helm2.17 provider, Helm3.18.6, Python3/PyYAML/jsonschema. 현재 변경 root validate2 및 foundation Mock20/bootstrap Mock10 PASS, 0skip/0fail. Python 기존34 PASS(준비/DB fence/cost 도구; capacity는 별도 CLI 검증). upstream8 tgz checksum 불변·로컬3 포함 **11release** lint/template PASS. Namespace downgrade4, GitOps 후보SA/파일/writable/replicas 반례4 거부. target backend_contract Mock의 resource_changes에 namespace 포함 확인. standby/active capacity 각각 negative6(기존4+CNI기능OFF/잘못된mode2) PASS. peak GitOps17Pods, Service1825m, 메모리 budget내, 새 workload/Pod 없음. 실제RSS/OOM/부하/노드join은 이번 검증에 없다.

초기 `terraform graph -type=plan`은 S3 backend 미초기화 요구로 거절돼 **그래프 성공 Evidence 아님**. AWS backend를 초기화하지 않고 Terraform test targeted Mock plan의 dependency closure 검사로 대체했다. bootstrap9PASS 렌더 뒤 dependency-target test를 추가해10PASS로 재실행했으며 최종 log는 `handoff-render-final.log`다. 초기9PASS를 현재 최종10PASS로 혼동하지 않는다. 이번 최종 자동 테스트에서 제품 실패/skip 없음.

재현: 각 변경 root에서 `terraform init -backend=false` 후 validate/test. foundation `terraform test -json -verbose`를 로컬 JSONL에 저장. root에서 `python -m unittest discover -s scripts/tests -v`. PR89 위 commit의 Namespace/Backend 후보 경로를 `git show`로 ignored snapshot에 추출한 뒤 `python aws/terraform/environments/osaka/bootstrap/tests/render.py --helm <Helm3> --gitops-root <snapshot> --output-json <ignored-render.json>`. `python scripts/osaka_capacity.py --plan <foundation.jsonl> --rendered <render.json> --helm <Helm3> --mode standby|active --negative-tests --output <local-report.json>`. PyYAML/jsonschema 설치 또는 PYTHONPATH 필요. Root의 실제 backend/전체 output/Secret 값은 읽지 않는다. `.terraform` cache·합성 Secret 포함 가능한 전체Mock/render는 ignored 로컬 자료, 공개 results는 안전한 요약·해시·실행 log만 포함한다. 기존 prerequisites/Seoul DB fence/shared EKS 호환성 테스트는 이번에 재실행하지 않았으며 변경이 없는 과거 Evidence를 승계한다.

## 실패·보안·상태/수명주기

- 최초 생성은 Namespace 객체에 제한 라벨을 포함한다. 별도 외부 actor가 선행 Pod를 만드는 경쟁은 코드 순서만으로 방지할 수 없어 Activation/RBAC 운영 gate 필요. GitOps 후보 Namespace를 적용/prune하지 않는 single owner 계약을 명시했다.
- Namespace keep/prevent_destroy는 우발적 삭제 방어이며 변경된 namespace이름·Helm수동제거·별도cluster-admin 삭제를 막는 완전한 보안 경계 아님. 기존 Namespace/중간 실패 orphan을 자동 강제채택하지 않는다. 실제 state/release·소유권·내용대조 후 별도승인 recovery/adoption·cleanup. rename은별도검토, 보호해제 자동화 없음.
- AWSCURRENT 변경/응답유실/회전은DSN재로딩·Writer안전승인이 아님. Secretvalue/version을Terraform에서 만들거나읽지 않음. 비민감VersionId와기록·권한을승인경로에서인수하고 read/mount 실제검증은별도.
- standard초기허용, additive policy합집합·HostNetwork예외·CNI/sidecar/PolicyEndpoint는미검증. strict변경은전endpoint·CoreDNS정책검증없이실행금지. Webport80→8080호환성과5432미허용을후속HOLD로유지.
- DB subnet CIDR은FQDN/동적RDSIP를직접pin하지않는인수참조이며실제승인된NP규칙이아님. 같은subnet목적지범위/SG범위한계를기록. SG/TCP성공을singlewriter/TLS/SQL권한/fencing으로판정하지않음.
- 실제 생성·재시작·동시Mutation·Provider reconciliation은실행안함. BackendWorker/oldPrimaryfencing,DBdurable상태,실제rollback은기존런북/광근·운영gate소유를유지. 임의재실행/자동fallback없음. 통신채널/PTY·고객Provider리소스수명주기변경은해당없음.
- 비용/노드수/정적Pod수변화없음. 계산을실제성능/Spot확보/무중단보장으로확대하지않음.

## 독립리뷰·최종 판정

독립 reviewer `infra_gitops_contract_review`가 초기 F-N1을 확인하고 수정 후 신규18파일·consumer 경계 및 증거를 검토했다. 추가 차단 결함 없음. 원본 Mock20+10·0fail/0skip, 렌더/negative/capacity 및 전체148개 inventory/해시를 대조하고 Python34개를 별도 재실행해 PASS했다. GitOps Namespace/Backend snapshot의 Git blob SHA도 원격 f68c9d3와 일치 확인했다. 과거 PR 전체 전수검토를 이 reviewer가 새로 했다고 표시하지 않는다. 최종 판정 문구 추가로 바뀐 본 audit hash는 다시 생성했다.

**판정: 요청한4개 Infra 비배포 준비 범위 audit 통과 / 기존 Draft PR38 업데이트 가능. merge·AWS 적용·LBT57 전체완료·G5 통과 판정은 아니다.**

현재 대기: 실제 Secret version/DSN·권한/마운트, PSA server admission/VAP 구체정책·Binding·negative tests, CNI standard초기허용 보안수용/실집행·RDS NP5432 후보와실통신, Web포트/공통Chart/서울회귀, 실제Output/승인plan·G5 gate. 사용자와 합의한 AWS 적용 보류를 유지한다.
