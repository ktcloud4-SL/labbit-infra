# LBT-60 · Osaka 기동 전·후 보조 검증 Audit

실행일 2026-11-11 / Windows / Python3.12.14. 사용자 요청은 현재 최소 대기 구성을 기준으로
기동 전·후 읽기 검증을 구분하고, 권한·공용 설정 변경이 필요하면 먼저 알리는 것이다.
실제 앱 기동·Argo Sync·DB 승격·DNS 전환은 요청 범위가 아니다.

## 소스·전체 변경 범위

Repo ktcloud4-SL/labbit-infra, branch codex/feat/LBT-60-dr-precheck-executor.
PR merge-base f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd / 시작·검증 HEAD d6c7dfaceec45d96e3adf158840ca1f82d1205a2.
이번 실행 소스는 미커밋 상태이며 validation JSON의 파일별 SHA256으로 식별한다.
기존 Draft PR51의 93개 누적 파일은 보존했다. 전체 inventory/hash를 확인하고 기존 audit와 최신 요구사항을 대조했다.
이번에 코드 의미를 새로 정밀 검토한 범위는 아래 증분 전체와 기존 영향 경계이며,
누적 93개 모든 줄을 처음부터 다시 독립 정밀 검토했다는 뜻은 아니다. PR 전체 재승인 판정은 하지 않는다.

| 이번 파일 | 목적·영향 |
| --- | --- |
| scripts/dr_delivery_phases.py | prepared/active Target에 결속한 별도 pre/post 관측·제한 판정·HOLD 보조 CLI |
| scripts/tests/test_dr_delivery_phases.py | 실제 Git fixture와 Fake Kubernetes를 이용한 21개 회귀 |
| .github/workflows/dr-preflight-contract-offline.yml | 새 CLI 변경 시 기존 offline CI가 실행되도록 path 추가 |
| runbooks/operations/aws-dr-delivery-phases.md | 현재 topology, 재현 방법, 단계·실제 기동 방식 미확인 경계 |
| runbooks/operations/aws-dr-precheck-executor.md | 기존 strict Adapter와 별도 보조 보고서의 관계 명시 |
| 본 audit 및 같은 이름 validation JSON | 버전·추적성·실환경/합성 구분·제한 기록 |

기존 계약/워크플로·수집기·Adapter·저장소·Handler·ASL·SDK 패키저·TF/IAM·알림의 영향 경계를 대조했다.
Lambda/Step Functions에는 새 보조 CLI를 배포·연결하지 않았다. 기존 DELIVERY_CONFIG 결과는 그대로 NV/HOLD다.
Terraform/GitOps/클러스터/공용 AWS config/kubeconfig/권한/replicas 변경은 없다. commit/push/PR 수정도 하지 않았다.
ignored 실행 도구·의존성·live bundle 역할 및 해시는 validation에 기록한다. credential/raw state/token은 보관·열람 범위 밖이다.

## 원문·SSOT 추적성

사용자 PRE_MERGE_AUDIT.md, 저장소 CONTRIBUTING.md 직접 확인. 별도 scoped AGENTS/TESTING 없음.
[공통 계약60850179](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179) v10,
[첫 읽기 인수61276178](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/61276178) v2,
[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문/AC/최신11183 및 LBT-59 최신 관련 기록을 직접 읽었다.
문서의 초안·과거 미실행 기록과 이번 실제 읽기 결과는 구분한다. 사용자 최신 지시가 현재 최소 대기 프로필의 기준이다.
HTTP/Connector/Realtime/DB migration/runtime 기능을 변경·호출하지 않아 그 제품 계약 변경은 해당 없음.
기능 검증·단일 Writer/RTO/RPO는 충족한 것으로 취급하지 않는다.

| 요구사항·근거 | 구현·자동 테스트 | 실제 Evidence / 공백 |
| --- | --- | --- |
| 준비 Pod0은 자동FAIL 아님 / 계약§2·10 및 현재 사용자 지시 | collect/pre, test_absent_apps_and_zero_pods..., test_registered_zero_replica... | 09:46KST Git4파일·API/Namespace·namedGET404·완전 PodLIST0 확인. metadata 범위만 충족 |
| source 선언 vs Live 등록 분리 / bootstrap README13·15, 현재 GitOps | 기존 prepare 재사용, Git revision/hash4 및 별도 관측 | pinned1c8bba2cf55e8d98316a9c4e3ba23e0c35ed3a07. repo source 존재가 Live 등록 증거가 아님 |
| 오류/누락은NV, 확인된불일치FAIL / 계약§3·4 | query상태, mapping/reference/Ready guard, 21개 회귀 | API9GET에서 권한/네트워크 오류없음. 오류분기는 Fake로만 검증 |
| phase와 Target/Plan 결속·별도 기동 replica 계획 | collect validation 및 test_post_requires_stage... | pre만 실제 실행. active는 합성·후보 기준 |
| 이미지·Ready 등 단계별 metadata | Application/Deployment/selectorPod 체크 | active 실환경 미실행, 실제 Activation override/Sync 프로필 호환성 미확인 |
| 모든PASS도HOLD / 계약§4·15 | 별도schema, legacy_adapter_compatible=false, 21개+기존 workflow회귀 | pre 전체 NV/HOLD. 기존 AdapterPASS로 변환안함 |
| 읽기전용·권한/설정 변경전 알림 / 사용자제약 | 허용 GET, Secret/env/rawerror 배제, CLI output생성전용 | 기존 bootstrap역할 사용. config해시 동일. cloud mutation없음 |
| Evidence추적 / 계약§8.3·14 | RUN/Target/time/hash 및 실행 bundle manifest | 로컬 byte대조만. S3 진위/불변성·서울장애접근성·TTL정책 미검증 |

LBT-60의 Fencing→DB→Compute→Health→Traffic, RTO/RPO·Failback AC는 더 큰 후속 범위이며 이 작업으로 완료되지 않는다.

## 수정 전 Findings·수정·회귀

최초 계약 경계 G1/P2: 기존 delivery_verdict.py92–110/Adapter149는 Live App/Deployment를 요구한다.
이는 기존 계약 범위로서는 보존하고, 현재 app-off 구성 보조 보고서를 별도 추가했다. strict 계약을 임의 완화하지 않았다.
G2/P2: delivery_adapter.py152의 active provenance 미증명은 유지한다. activePASS를 추가하지 않았다.

독립 reviewer가 아래 문제를 재현했으며 사용자에게 수정 전에 보고했다. 라인은 수정 전 스냅샷 기준이다.

| Finding | 수정 전 위치·재현·영향 | 해결·회귀 |
| --- | --- | --- |
| F-PHASE-1/P2 | 새 CLI124/155–188. namespace.status=null 또는 Deployment replicas7+statusnull이면 AttributeError로 보고서 유실 | 중첩mapping/list/참조 가드, 이미확인한replica/imageFAIL보존. null/wrongshape·부분결과 회귀PASS |
| F-PHASE-2/P2 | 새 CLI Namespace/Pod readiness 분기. Running이나 Ready조건누락이면FAIL로단정 | missing/duplicate/Unknown/invalidReady 및 invalidNamespacephase는NV; explicitReadyFalse/Pending/Terminating과구분. 회귀PASS |

초기15개, 첫보완19개, 최종21개 테스트는 각각PASS. 독립 negative repro에서 발견한 문제를 별도 기록했으며
초기PASS를 모든 비정상경계 검증으로 확대하지 않는다. 최종 전체257건에도 이번21건이 포함되어 중복합산하지 않는다.

## 실행·Mock·실환경 구분

- 전체 scripts/tests **257/257 PASS**, skip0. 테스트 원문 로그·해시는 validation 참조.
- 인수 순수 판정기 **138/138 PASS**, skip0. 예제 **4쌍 PASS**. 별도 검증 묶음이다.
- phase21건: Git init/commit/show는 실제 로컬 Git, Kubernetes는 Fake. post실제기동/Cloud 검증 아님.
- 기존 SDK Stubber/Fake S3/FileStore/제한ASL/ZIP import 회귀 포함. 실제 Lambda Linux/ASL/S3/Slack 호출 아님.
- 실환경: 2026-11-11 **09:46:56~09:46:57 KST** Kubernetes9GET. STS 계정확인/EKS metadata조회/기존역할token 후 TLS CA·hostname 검증.
  Argo discovery200, argocd/labbit Active200, Backend/Web Application·Deployment 각404, 두 selectorPodLIST200·0개.
  **10개 제한 metadata항목PASS + 4개NV, 전체NV/HOLD**. 시스템 전체/다른 namespace·소유Pod·기능·Writer 안전 증명 아님.
- 새 권한·RBAC·공용 config·kubeconfig·GitOps·replicas·DB·DNS 변경 없음. raw 응답·token·Podenv·Secret 값 저장 없음.
- 실제 post검증은 **미실행**. 앱 기동·유료 자원 생성 없이 후보 분기만 검증했다.
- Terraform 파일 변경이 없어 TF mock/plan/apply는 이번에 재실행하지 않았다. 이전4mockPASS는 과거근거이며 새실행으로 세지 않는다.

## 실패·보안·수명주기 검토

권한오류/timeout/404/부분응답/타입오류/페이지누락/다른대상·label·미등록·예상외Pod·stalegeneration·명확한 mismatch를 구분했다.
기동/재시도/작업대기 자동화가 없으며 각 실행은 새 RUN/원본 생성전용이다. 중복 output은 덮어쓰지않고 exit2.
예전보고서를 최신으로 재판정하지않는다. freshness/TTL 승인·서명·영속실행잠금·불변보관은 구현범위밖으로 명시했다.
이 도구는 역할의 권한을 바꾸지 않으며 임의 Secret/path 읽기 인터페이스도 제공하지 않는다.
기본 kubeconfig context의 신뢰·exec plugin은 운영자가 관리해야 한다. 실측은 기존 역할 token을 메모리에서 사용한 직접HTTPS였다.
직접HTTPS transport의 provider/raw본문은 메모리에만 있고 allowlist필드/상태를 보관했다. K8s객체/변경 리소스 생성·Cleanup은 해당없음.

## 독립 검토·판정·잔여 공백

별도 reviewer /root/review_delivery_phases가 새 변경전체·영향 경계·SSOT·21개 회귀를 독립 검토했다.
실행소스5개/보조driver와 원본3개해시, RUN/Target·9개 trace/report·allHOLD를 대조했다.
reviewer는 실cloud조회·credential/rawstate열람을 하지 않았고 저장된 선별 Evidence만 검토했다.
현재 보조 범위에서 수정 후 확인된 결함 없음. cumulative93개전라인의 새독립정밀검토나 운영전환승인은 아니다.

**기동 후 기준은 후보:** 기존11/6실제Activation명령/override가 문서상미확인이다. 현재 standby source전체일치+Synced와
Helmreplicaoverride/수동scale이 충돌할 수 있다. 실제Delivery계획과 기대Sync/override프로필을 맞춰야 하며 운영오류로단정하지 않는다.
따라서 판정은 **기동 전 보조 구현·실조회 및 기동 후 후보 모의검증 확인 / 전체 DR·active통합 완료 아님 / HOLD 유지**다.
PR 전체의 새 merge 가능 판정·운영 배포/공용 설정 변경 승인은 하지 않았다.
