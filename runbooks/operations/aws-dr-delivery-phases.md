# Osaka 앱 기동 전·후 읽기 전용 검증

공통 시험 ID로 세 Phase를 묶고 DELIVERY_CONFIG/Finalize에 연결하는 신규 v0.2 경로는
[공통 시험·단계별 RUN 인수](aws-dr-trial-phases.md)를 따른다.
아래 v0.1 보조 보고서와 기존 RUN03 Evidence는 역사 범위로 보존한다.

현재 사용자 지정 구성은 평상시 앱 Pod를 실행하지 않고 수동 DR 중 기동한다.
Terraform bootstrap은 Argo CD/Namespace/SPC 등의 기반을 준비하고 앱 Application을 등록하지 않는다.
GitOps의 Application YAML·replicaCount0 소스가 존재하는 것과 Live 객체 등록은 별개다.
따라서 기동 전에는 앱 객체 미등록과 등록된 replica0 상태를 모두 관찰하고, 조회 실패와 구분한다.
이 구성 확인은 Warm Standby 상시 앱 기동으로 전환하는 결정이 아니다.

## 기동 전

`scripts/dr_delivery_phases.py`는 고정 Git commit의 기존 준비 도구를 재사용한다.
Backend/Web values 및 Application 4개 원본 SHA256·이미지·참조 선언·replica0을 확인한다.
선택적 live GET은 Argo API discovery, argocd/labbit Namespace, Backend/Web Application·Deployment·selector Pod다.
시스템 전체 Pod/노드나 기타 Namespace의 workload 부재를 주장하지 않는다.

- 앱 미등록: API 확인·두 Namespace Active가 확인된 경우 named GET404를 예상한 미등록 상태로 기록한다.
- 앱 등록: Application source/destination, Deployment replica0/이미지/참조/관측 generation을 비교한다.
- selector Pod: 완전한 LIST0만 대기 상태로 기록한다. Pending/종료 중 Pod도 남아 있다면 불일치다.
- 권한/네트워크 오류, 다른 namespace/이름/label, 응답 형식 오류, pagination은 부재로 바꾸지 않는다.

```powershell
python scripts/dr_delivery_phases.py --repo .local/delivery-gitops --request .local/pre-request.json --phase pre-activation --kubectl <기존-kubectl-경로> --output .local/delivery-pre.json
```

요청은 기존 `run_id/target/plan_ref` 3필드이며 target.stage=prepared다.
공통 Target7필드는 기존 계약과 같고 GitOps Revision은40자리 commit으로 고정한다.
`--kubectl` 생략 시 소스만 읽고 Live는 NOT_QUERIED다. kubeconfig를 생성·수정하지 않는다.
인증된 명시적 Target context가 이미 있어야 하며 권한·공용 설정 변경이 필요하면 적용 전에 알린다.
읽기 전용 실행에서 기존 관리자 역할을 사용했다고 최소권한 운영 역할까지 검증된 것은 아니다.

## 수동 기동 이후

기본 `git-source` 프로필은 준비 source 전체 일치와 Synced를 요구한다.
Git desired0 상태에서 수동 scale하거나 Helm override로 바꾸면 기본 기준과 충돌한다.
이번 앱 기동 시험의 **commit 고정 + replicaCount override**는 아래 별도 프로필로 비교한다.
이는 관측 프로필 추가이며 기존 수동 DR 전체의 기동 후 검증 통합 완료를 뜻하지 않는다.

실제 기동은 기존 Runbook에 따라 별도로 수행한다. 이 도구에는 기동 명령이 없다.
새 RUN_ID와 target.stage=active, 명시적인 기대 replica 계획 파일을 사용해 다시 조회한다.
계획 파일의 예는 `{"backend":1,"web":1}`이며 운영 목표·승인 정책으로 자동 채택하지 않는다.
기동 후 관측은 고정된 Git 준비 기준(replica0)과 별도 기대 기동 수를 비교하므로 Git 변경을 요구하지 않는다.
기동 때 이미지/Revision/Helm override가 달라진 경우 기준을 명시적으로 검토하고 수정해야 한다.

```powershell
python scripts/dr_delivery_phases.py --repo .local/delivery-gitops --request .local/post-request.json --phase post-activation --activation-replicas .local/activation-replicas.json --kubectl <기존-kubectl-경로> --output .local/delivery-post.json
```

### commit 고정·replica override 프로필

`--activation-profile pinned-replica-override`는 post-activation에서만 사용할 수 있다.
고정 Git 원본의 Application source에서 다음 두 항목만 바꾼 기대값과 **전체 source를 비교**한다.

- `targetRevision`: 요청 Target의 고정 Git commit.
- `helm.parameters`: 역할별 기동 계획 수를 문자열로 넣은 `replicaCount` 항목 한 개.

repoURL, chart path, releaseName, valueFiles는 원본과 같아야 한다. 다른 parameter, 중복 항목,
추가 valuesObject/forceString, 다른 revision·image·replica는 허용하지 않는다.
단일 source만 지원하므로 `spec.sources`가 함께 있으면 빈 값·잘못된 형식을 포함해 FAIL이다.
기존 Deployment·Pod·Sync/Health 검사는 그대로 적용한다. Git 원본의 replicas0도 변경하지 않는다.

```powershell
python scripts/dr_delivery_phases.py --repo .local/delivery-gitops --request .local/post-request.json --phase post-activation --activation-replicas .local/activation-replicas.json --activation-profile pinned-replica-override --kubectl <기존-kubectl-경로> --output .local/delivery-post-pinned.json
```

보고서에 `activation_profile`을 기록한다. 프로필 선택은 기동·전환 승인이 아니다.
2026-11-11 11:34~11:35 KST, 별도 RUN `osaka-phase-live-20261111-03`으로 수정 도구를 실제 실행했다.
기동 전 조회 → 사용자가 승인한 수동 Backend/Web 각1개 기동 → post 실조회 → 시험 리소스 정리 → pre 재조회를 수행했다.
post 결과는 제한된 metadata 점검10개 PASS, 기능·mount·provenance·Single Writer4개 NOT_VERIFIED, 전체HOLD다.
이전에 보관한 PASS를 재사용한 것이 아니다. 새 권한·공용 설정 변경이나 DB 승격·DNS 전환은 없었다.
앞선 RUN02는 Sync PATCH422에서 중단하고 생성된 App1개만 정리했다. 422 원인은 미확정이며 실패 이력도 보존한다.
조회 도구 자체가 기동을 승인하거나 실행하지 않는다. 시험의 수동 기동/정리는 별도 운영 보조 도구로 수행했다.

Argo source·destination·Revision·Synced/Healthy, Deployment 기대 replicas/Ready/Available·generation·이미지·참조,
selector의 Running/Ready Pod 수를 확인한다. 이는 metadata/selector 수량 점검이다.
Deployment→ReplicaSet→Pod 소유 관계, 기대 OCI digest/실행 digest, Secret 존재/실제 mount,
API·인증·DB·Connector·Terminal 기능, Single Writer는 아직 별도 미검증이다.
Pod Ready·이 도구 exit0을 서비스 정상화나 다음 DR 단계 승인으로 사용하지 않는다.

## 결과와 기존 실행기 경계

`labbit.dr.delivery-phase-report.v0.1-proposal`은 보조 Evidence이며 기존 DELIVERY_CONFIG wire가 아니다.
희철님 판정 함수/Adapter의 prepared 계약을 완화하거나 새 보고서를 기존 입력으로 변환하지 않는다.
기존 실행기는 그대로 NOT_VERIFIED/HOLD를 유지한다. 계약 통합은 별도 상호 검토가 필요하다.

각 scoped check는 PASS/FAIL/NOT_VERIFIED, 읽기는 OBSERVED/ABSENT/QUERY_FAILED/NOT_QUERIED로 구분한다.
관측값이 명확히 다르면 FAIL을 보존하며 형식 오류·필드 부족 때문에 이미 확인한 FAIL을 지우지 않는다.
report에는 RUN/Target/Plan/context·관측시각·Git SHA가 연결된다. 이는 출처 서명이나 보존 불변성 증명이 아니다.
TTL·허용 시계 오차는 이 보조 도구에서 운영 정책으로 정하지 않는다(freshness_policy_verified=false).
저장 원본 바이트 해시와 실행 소스 해시는 실행 Evidence bundle에서 따로 연결한다.
이전 RUN의 결과를 현재 조회나 최종 전환 판단에 재사용하지 않는다.

모든 경우 execution_gate=HOLD/recovery_authorized=false/cloud_verified=false다.
미검증 기능 항목이 있어 phase_status도 PASS가 되지 않는다. 기동 전 보고서에는 기동 후 실제 시험 보류를 명시한다.
raw API 본문/Pod env/Secret 값/provider 오류를 보고서에 복사하지 않는다. 출력은 ignored .local 아래 생성 전용이다.
조회·파일 오류로 report가 생성되지 않으면 exit2이며, 평가가 끝난 exit0도 FAIL/NV/HOLD일 수 있다.
실제 클러스터 권한/설정/replicas·GitOps·DB·DNS·Slack 설정을 변경하지 않는다.

v0.1 경로의 희철님 공통 Target/판정 코드는 그대로다. 새 trial 요청과 v0.2 Phase Adapter는
위 연계 문서에서 분리해 관리하며, 기존 보조 보고서를 소급하여 통합 완료로 표시하지 않는다.

합성 회귀: `python -m unittest discover -s scripts/tests -p test_dr_delivery_phases.py -v`.
최초 pre 실조회 기록은 [기동 전·후 분리 audit](../evidence/2026-11-11-LBT-60-delivery-phases-audit.md),
현재 기동 프로필과 새 회귀 결과는 [후속 프로필 audit](../evidence/2026-11-11-LBT-60-activation-profile-audit.md)에 구분한다.
이후 수행한 [실제 post 조회 audit](../evidence/2026-11-11-LBT-60-activation-profile-live-audit.md)는 별도 회차와 소스를 기록한다.
공유 가능한 원본 사본과 해시 목록은 [공개 Evidence manifest](../evidence/2026-11-11-LBT-60-delivery-phase-live/manifest.json),
최종 누적 검토와 최신 미검증 경계는 [PR 반영 audit](../evidence/2026-11-11-LBT-60-publication-audit.md)을 따른다.
