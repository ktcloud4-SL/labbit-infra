# LBT-60 · 실제 기동 방식에 맞춘 보조 관측 프로필 Audit

2026-11-11 / Windows Python 3.12. 사용자 요청: 이전 앱 시험에 이어 필요한 다음 작업 진행.
이번 범위는 **보조 읽기 CLI의 기동 후 비교 기준 보완**이다. 클라우드 변경·재기동·배포·외부 메시지는 없다.
이전 delivery-phases audit/validation은 당시 소스·09:46 실조회 기록이며 현재 소스의 시험으로 재사용하지 않는다.

## 버전·검토 범위

Repository ktcloud4-SL/labbit-infra / branch codex/feat/LBT-60-dr-precheck-executor.
base f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd / HEAD d6c7dfaceec45d96e3adf158840ca1f82d1205a2.
코드는 미커밋 상태다. 같은 이름 validation JSON에 base→HEAD 및 staged/unstaged/untracked 전체 파일 목록,
파일별 목적·영향 경계·현재 바이트 해시를 기록한다. 본문·validation 자체의 순환 해시는 제외한다.

이번 수정: scripts/dr_delivery_phases.py, scripts/tests/test_dr_delivery_phases.py,
runbooks/operations/aws-dr-delivery-phases.md 및 본 audit/validation.
앞선 미커밋 CI path trigger·실행기 문서·과거 phase audit는 유지한다.
변경된 실행 코드 전체와 caller/prepare/contract/context 경계를 재검토하고, 누적 93개 변경 파일은
기존 audit·현재 영향 경계와 대조했다. **누적 93개 전 라인을 이번에 새로 독립 검토한 것은 아니다.**
PR 전체 승인·병합 가능 여부는 재판정하지 않는다. commit/push/PR 수정도 하지 않았다.

## 최신 SSOT와 추적성

사용자 PRE_MERGE_AUDIT.md와 저장소 CONTRIBUTING.md를 직접 읽었다.
[공통 계약](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179) v10,
[DR 제안](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60260353) v3,
[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문/AC·최신 댓글11191·선행11183,
Draft PR51의 현재 HEAD를 직접 확인했다. 원문 캐시는 ignored .local/activation-profile-ssot.json.
11191의 개인 판정기164건/Ref binding 보완은 팀 적용으로 간주하지 않으며 이번에 인수 코드를 갱신하지 않았다.
초안 문서의 과거 '실조회 미실행'과 이후 사용자 승인 시험은 날짜·소스별로 구분한다.

| 요구사항·원문 | 구현·자동 검증 | 실제 검증 및 공백 |
| --- | --- | --- |
| 현재 앱-off 준비 기준 유지 / 사용자·공통계약§2 | collect의 prepared baseline·원본4개 SHA·default git-source 유지. 기존 pre 회귀 | 과거09:46 pre실조회는 과거 소스만 검증. 이번 소스 live조회 없음 |
| 시험한 commit 고정·replica override를 명시적 프로필로 비교 / 사용자 후속 요청·시험 plan | collect의 post-only activation_profile, exact source equality. test_trial_override_requires_explicit_profile..., test_override_profile_rejects... | 실제 시험 plan.json의 고정cad804…+replica1 형태와 대조. 새 checker post 실조회는 미실행 |
| 다른 revision·이미지·경로·수량·Sync 불일치 차단 / 계약§2 | source 전체 비교, 기존 Deployment·Argo 검사. test_profile_does_not_hide... | Fake 분기 검증. 실제 잘못된 배포 주입은 하지 않음 |
| 미지원 다중 소스 오인 방지 / 단일 source 비교 범위 | Git spec.sources는 query 전 거부, Live sources는 FAIL. test_multi_source..., test_pinned_git_multi_source... | Fake/로컬 Git만. 다중 소스 지원이나 운영 정책 채택 아님 |
| PASS/FAIL/NV와 HOLD 분리, 모든 PASS도 HOLD / 계약§3·4 | 기존 상수 HOLD/false·필수 미검증4항목·legacy_adapter_compatible=false. 신·구 회귀 | legacy 판정·ASL·Lambda·Wire 변경 없음. DR GO·실행 승인 아님 |
| 비민감 Evidence와 대상·시각 연결 / 계약§8·14 | profile 필드, requestcontext, sourcehash; CLI 생성전용 출력과 no-live 회귀 | 과거 시험 원본은 로컬 ignored bundle. 원격 불변성·서명·TTL 운영정책 미검증 |
| LBT-60 전체 AC: Fencing·전환·기능·RTO/RPO·Failback·재보호 | 이번 관측 코드의 범위 밖 | 미충족/후속. 앱 Ready 시간으로 전체 AC를 완료 처리하지 않음 |

HTTP/OpenAPI·Connector·Realtime·DB migration·제품 runtime은 이번에 수정·실행하지 않았다.
누적 실행기/SDK/TF/알림 변경은 해당 서비스 기능을 정의하지 않고 read-only 조회·offline handoff·HOLD를 다룬다.
따라서 제품 계약 변경은 해당 없음이며 실제 로그인/Connector/Terminal E2E는 별도 미검증으로 남긴다.

## 수정 전 Findings와 해결

| ID·심각도 | 수정 전 위치·재현·영향 | 해결·회귀 |
| --- | --- | --- |
| F-PROFILE-0/P2 | dr_delivery_phases.py:188. 시험 plan처럼 targetRevision을 commit, Helm replicaCount1로 바꾸면 기본 Git source equality 때문에 Application FAIL. 실제 기동 방식을 표현할 프로필 없음 | 사용자에게 보고 후 post-only opt-in 추가. 기본은 계속 거부, 새 프로필만 정확한 두 변경 허용. 다른 source/image/replica/Sync는 계속 FAIL |
| F-PROFILE-1/P2 | 첫 수정본 dr_delivery_phases.py:200. 정확한 source와 foreign spec.sources가 공존하면 Application PASS. Git의 sources도 검증 누락 | 독립 reviewer 재현·수정 전 사용자 보고. Live sources 존재는 FAIL, Git sources 존재는 조회 전 거부. 모든 pre/post/default/override 및 malformed/empty/null 회귀 |

기타 확인되지 않은 의심은 결함으로 기록하지 않았다. 위 제한은 기존 strict DELIVERY_CONFIG wire나 희철님 함수를 완화해서 해결하지 않았다.

## 테스트·실제 Evidence

최종 현재 소스의 전체 unittest **264건(phase28 포함)**, 별도 인수 계약 **138건**, 예제 **4쌍**을 실행했다.
정확한 종료 결과·skip·로그 해시는 validation JSON 참조. phase 테스트는 실제 로컬 Git fixture와 Fake K8s다.
전체 테스트에는 SDK Stubber/Fake 저장소/제한 ASL·ZIP 회귀가 포함된다. 새 profile CLI 실행도 외부 조회 없이 확인했다.
중간261/263건 실행 및 phase27건은 후속 수정 전 기록이며 최종 소스 검증을 대신하지 않는다.
Terraform/IAM/의존성 변경이 없어 TF test/plan/apply는 이번에 실행하지 않았다. CI 원격 새 실행도 없다.

별도 과거 승인 시험 RUN=osaka-app-trial-20261111-01의 실제 결과:

- GitOps cad804831e048d6c30e4fd923997c40e306aa226, Backend/Web 각1개, 수동 Sync 후 Synced/Healthy.
- 이미 실행 중인 EKS/RDS·기존 노드3개에서 시험 시작→Pod Ready Backend34.401초/Web36.401초.
  Pod 생성 기준은28초/30초. 단일 시험이며 health 확인 시각에는 조사·접속 지연이 포함된다.
- localhost port-forward에서 Backend livez/readyz, Web healthz HTTP200. 최초 Pod proxy timeout도 원본에 보존.
- 원본 도구로 digest·owner chain·CSI mount를 확인했으나 **새 보조 CLI가 그 검증을 수행하는 것은 아니다**.
- 시험 앱·Deployment·Service·Pod 정리, 승인 등록한 인증 Secret2개 유지. DNS 서울 유지, Osaka DB Replica 유지.
  cleanup 최초409 후 fresh resourceVersion 재시도 및 잔여 확인 기록 보존.

원본은 ignored .local/osaka-app-trial-20261111-01/{plan.json,latest-observation.json,final-summary.json,
final-audit.json,manifest.sha256.json}; validation에는 원본 참조·바이트 SHA·당시 실행소스 해시를 연결한다.
개인 로컬 원본은 다른 사용자가 저장소만 clone해서 재현할 수 없다. 승인된 환경·별도 증거 전달이 필요하다.
**기동 프로필의 코드 회귀와 실제 기동 시험은 서로 다른 소스·실행이며 새 checker의 실환경 post 통합 성공은 아니다.**

## 실패·보안·수명주기와 협의 경계

알 수 없는 profile·pre와 override 조합·누락/부적절한 replica 계획은 외부 조회 전 거부한다.
확인된 불일치는 FAIL, 조회/불완전 상태는 NV를 유지하며 기존 FAIL을 누락 때문에 지우지 않는다.
새 profile 선택만으로 복구 허가가 생기지 않는다. raw 응답·env·Secret·provider 오류는 보고서로 복사하지 않는다.
새 클라우드 mutation·재시도·리소스 소유권 변경·cleanup은 없다. 기존 CLI의 bounded GET·새 output 생성만 사용한다.
과거 RUN/PASS 재사용·원격 보관 진위·TTL·승인·분산 잠금은 구현하지 않는다.
보고서의 source 일치는 전체 runtime 설정/Pod 소유 관계/digest/mount/업무 기능/Single Writer 증명이 아니다.

희철님에게 사전 메시지가 필요한 공통 계약 변경은 이번에 없다. 향후 DELIVERY_CONFIG 통합 시
기동 단계의 지원 profile·필수 검증 범위·Evidence/Ref binding·미검증 항목 처리는 함께 맞춰야 한다.
운영자 승인·알림·DB/DNS 전환 자동 연결은 후속 별도 작업이다. 외부 메시지는 전송하지 않았다.

## 독립 리뷰와 판정

구현과 분리된 /root/review_delivery_phases가 새 코드·회귀·문서·영향받는 누적 경계와 저장된 Evidence를 검토했다.
F-PROFILE-1은 수용·보완했으며 최종 재검토 결과는 validation에 기록한다.
최종 독립 교차검증에서 inventory99개·현재 파일/로그 해시·전체264/계약138·예제4쌍·과거 원본 해시가 일치했다.
reviewer는 phase28건과 예제4쌍을 별도로 실행했으며, 현재 검토 범위에서 남은 확인된 결함은 없다.
reviewer는 실제 AWS/Secret에 접근하지 않았다. 누적 전 파일의 신규 독립 전수 라인 리뷰는 수행하지 않았다.
이번 보조 구현의 모의 검증과 한계만 판정하며, PR 전체 준비·전체 DR 완료·운영 전환은 판정하지 않는다.
