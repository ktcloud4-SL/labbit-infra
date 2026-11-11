# LBT-60 · Trial/Phase DELIVERY_CONFIG·Finalize 연계 Audit

2026-11-11, Windows 로컬. 사용자 요청: 공통 시험 ID 아래 단계별 RUN_ID를 분리하고
DELIVERY_CONFIG/Finalize를 연결하며 네 가지 미검증과 HOLD를 유지, 테스트.
이번에는 AWS 조회·공유 설정/IAM 적용·앱 기동/정리·실 Slack 전송·배포·commit/push/PR 갱신을 수행하지 않았다.

## 검토 기준과 전체 변경

저장소 ktcloud4-SL/labbit-infra, branch codex/feat/LBT-60-dr-precheck-executor.
누적 PR base f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd,
HEAD 003d50198b44f1993da72da8f8579b287869a6c0 + staged/unstaged/untracked 전체를 대상으로 한다.
HEAD에서 변경되지 않은 과거 누적 파일은 [publication audit](2026-11-11-LBT-60-publication-audit.md),
이전 로컬 Slack 변경은 [Slack audit](2026-11-11-LBT-60-slack-delivery-audit.md)의 바이트별 inventory와 대조했다.
이 문서와 새 trial-phases.validation.json이 현재 작업 사본의 검토 스냅샷이며,
기존 audit는 그 당시 source·결과를 보존한다. 새 validation은 모든 누적 파일의 현재 SHA256·목적·검토 경계를 기록한다.
자기 JSON은 순환 해시를 피하려고 inventory에서 제외한다. 기존 audit의 현재 해시 검증이 새 기능의 실환경 검증을 뜻하지 않는다.

원격 branch HEAD는 003d501 그대로, 최신 main은 960470ebbe8221fb8152df10a0f26a7bc5439f42다.
이전 main f28d856 이후 서울 Valkey/03-data 변경 4개 파일을 확인했다. 이 경로와 새 Phase 실행기는 겹치지 않는다.
서울의 새 필수 설정을 오사카에서 준비했다고 추정하지 않으며 REQUIRED_SETTINGS·SERVICE_FUNCTIONS는 계속 미검증이다.
main merge/rebase나 Terraform apply는 하지 않았다.

PRE_MERGE_AUDIT.md·CONTRIBUTING.md를 읽었고 하위 AGENTS.md는 발견되지 않았다.
최신 [공통 검증 계약60850179 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
[첫 조회 인수61276178 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/61276178),
[LBT-60 본문/AC·최신 댓글11192](https://samsunglions.atlassian.net/browse/LBT-60)을 원문으로 대조했다.
당일 원문은 ignored .local/trial-phase-ssot-20261111.json에 보관한다.
이번 Trial 확장은 사용자 최신 지시를 구현하는 연계안이며, 동료 초안을 운영 승인이나 확정된 전사 계약으로 간주하지 않는다.
개인 QA 181개와 팀 인수 판정기138개는 별개다. 개인 최신 코드를 임의로 교체하지 않았다.

전체 diff 경로·호출자를 대조했다. HTTP/OpenAPI, Connector/Realtime, DB migration, Application Runtime의
제품 동작 계약은 수정하지 않는다. 기존 VM 중복 방지/정합성·Terminal·Single Writer를 이번 판정으로 증명하지 않는다.
기존 GitOps, Argo/K8s 관측기, S3 store, Lambda handler, ASL, 패키징/readiness와 IAM 경계는 직접 확인했다.

## 요구사항 추적성

| 요구사항·원문 | 구현·위치 | 실행한 자동 검증 | 실제 Evidence·공백 |
| --- | --- | --- | --- |
| 사용자: 공통 시험 아래 세 RUN, Target stage 불변; 계약 동일 RUN/Target | phase_delivery.py:37/58/66, workflow.py:63/87 | three_phase_runs, same_execution_retry, same_prepared_stage, trial_rebinding | 로컬 Git/FileStore·FakeS3. 실제 S3 동시 실행 미검증 |
| prepared/active/prepared와 git-source/override 분리 | dr_delivery_phases.py:105/261, phase_delivery.py:85 | 각 phase metadata10PASS·필수4NV, 잘못된 profile/replica/phase/stage·old schema 거부 | 과거 RUN03 v0.1 보존. 새 v0.2 실 Argo/Pod 수집은 미실행 |
| DELIVERY_CONFIG/Finalize 연결; 기존 legacy 입력 유지 | workflow.py:147/210/288, phase_delivery.py:138/190/205 | 새 handler/ASL Held·격리 ZIP, 기존 delivery_adapter 전체 회귀 | Fake interpreter. 실제 Lambda/SFN/S3/KMS 미배포 |
| 원본 ref/hash·시간·TTL·동일 Plan 검증 | phase_delivery.py:85/138/158/190 | report mismatch, duplicate query/check, git refs, stale/future/missing, input/anchor 변조·유실 | 바이트/문맥 재검증이며 발행자 진위·KMS/서명 증명 아님 |
| 필수4NV·전체 HOLD/falsefalse; metadata PASS≠GO | phase_delivery.py:17/100/205, workflow.finalize/hold | 3phase final/HOLD, safety PASS 주입 거부, false PASS claim 재판정, hold_handler | DR 승인·복구 실행·RTO/RPO 미검증 |
| 부분 실패·재시도·계획 선점 | phase_delivery.bind_trial, workflow.begin, storage.put_once | partial_begin 재개, competing_anchor winner 재독출, 변경 계획 거부 | 제어된 Fake 경쟁 순서. 실 AWS 경합 시험 아님 |
| raw 오류/불필요 값 비노출 | normalize·normalized_time·CHECK_REASONS | extra Secret/raw provider 제외, 잘못된 timestamp/reason 주입 회귀 | 원본 입력 업로드 자체의 비민감화는 수집자 책임. 파생 Evidence만 allowlist |
| Lambda SDK/배포 준비 및 기존 Slack 보존 | package_dr_precheck.FILES, 기존 readiness/TF/notifications | 전체302·판정기138·예제4·TFmock6, SDK ZIP 격리import/prepare→verify, 독립 packaging47 | Windows/Mock만. 기존 Slack live sender는 미배포/미전송 |
| LBT-60 AC: 전환·기능·RTO/RPO·Failback·재보호·정리 | 본 변경은 사전점검 연계 부분 | 해당 제품 회귀를 과대 해석하지 않음 | 전체 AC 미완료. 공식 RTO/시간형 RPO 근거 새로 없음 |

## 수정 전 finding과 해결

F-PHASE-01 / P2 — 초기 phase_delivery.py SHA256
f09f217289f9a9ddda27de8bf163170b9dc564326bdafc204193169f7e9bff3f의 90–98,120–124,201행.
독립 reviewer가 임의 대문자 reason_code와 잘못된 observed_at_utc/collected_at_utc를 입력해,
그 문자열이 파생 Evidence/Finalize에 그대로 보존되는 것을 재현했다. 기존 allowlist·비민감 관측 원칙과 충돌했다.
HOLD 우회는 없지만 업로더의 오류/비밀 문자열을 파생 파일에 복제할 수 있었다.
사용자에게 수정 전에 심각도·파일/라인·재현·영향·회귀 방향을 보고했다.
고정 CHECK_REASONS, normalized_time을 적용하고 주입 회귀2개로 파생 Evidence/Report 비포함을 확인했다.
독립 reviewer가 재실행하고 해결을 확인했다. 현재 확인된 미해결 차단 결함은 없다.

초기 신규 테스트는 NOT_VERIFIED인데 ASL 종료 상태를 HumanReviewRequired로 기대해 1/15 실패했다.
기존 ASL은 precheck HOLD를 Held로 종료하므로 기대값을 수정했다. 제품 동작을 테스트에 맞춰 바꾸지 않았다.
중간 전체297 PASS는 수정/추가 도중의 스냅샷이며 최종302 결과로 대체한다.
TF 최초 호출은 PowerShell 인자 전달 문제로 존재하지 않는 문자 그대로의 디렉터리를 지정하여 0개 실행됐다.
이를 통과로 집계하지 않고 로그를 보존, 인자를 수정해 실제6개 모의 테스트를 다시 실행했다.

## 실패·보안·수명주기 분석

- 잘못된 ID/Target/Trial, phase/run 매핑 누락·중복, 다른 계정/DB/EKS/고정Revision/계획/TTL/replica 재사용을 거부한다.
  기존 RUN owner 경계와 생성 전용 객체를 유지한다. 다른 실행 owner가 RUN을 인수하지 못한다.
- Trial anchor는 안정된 Target(stage 제외)·계획을 고정한다. 각 RUN의 stage/입력 해시는 별도 manifest에 고정한다.
  세 phase를 하나의 가변 RUN에 합치지 않는다. 동시 선점 뒤 winner를 재조회한다.
- Begin 부분 실패 때 anchor/input이 남을 수 있다. 자동 삭제/덮어쓰기를 하지 않고 같은 계획으로 재시도한다.
  변경 계획은 새 Trial/RUN이 필요하다. 수동 앱 기동·cleanup·복구 mutation은 이 코드에 없다.
- 수집/판정/Finalize의 상태와 실제 원본 바이트를 분리한다. Finalize에서 stale/future/missing·원본 재조회 실패는 미검증,
  입력 해시 불일치·같은 문맥의 유효한 metadata FAIL은 FAIL을 보존한다. 기록된 PASS로 복구를 승인하지 않는다.
- Lambda는 미검증 URI를 따라가지 않고 현재 설정 저장소의 고정 RUN key만 조회한다.
  S3 권한은 기존 artifact prefix의 Get/Put 범위로 trial anchor를 포함한다. 새 AWS 권한을 추가하지 않는다.
- 원본 report의 schema·RUN/Target/Trial/profile/check/query·Git hash 세트를 검사한다.
  일반 provider 원본의 재판정이 아니라 수집자가 만든 선별 판정 보고서 인수다. 출처 인증/서명·실 원본 attestation은 후속이다.
- Finalize `provider_provenance_verified`, `cleanup_ownership_verified`, `cross_phase_order_verified`는 false다.
  순서 자동 진행·복구 승인·자원 소유권/정리 보장을 구현했다고 주장하지 않는다.
- Timeout/권한/원본 조회 실패는 safe reason과 NOT_VERIFIED/HOLD로 닫힌다. raw provider 오류를 알림/보고서로 복사하지 않는다.
  Slack 접수 상태는 검증 판정에 영향을 주지 않는다. 입력/로그의 pattern scan은 비밀 부재의 완전한 증명은 아니다.
- PTY·웹소켓·VM 채널 수명주기는 변경하지 않아 해당 없음. 배포·인프라 리소스 생성/삭제도 이번 작업에는 해당 없음.

## 실행과 Evidence

최종 동일 소스 기준 전체 scripts unittest **302/302**, skip0; 팀 판정기 **138/138**, 예제4쌍,
Terraform fmt/validate 및 **mock6/6**, SDK 포함 ZIP 생성·격리 import·readiness prepare/verify를 실행했다.
새 trial 회귀20개는 전체302에 포함한다. 독립 runtime20개, packaging/legacy/readiness47개도 전체와 중복되므로 합산하지 않는다.
로그·SDK manifest·원문 cache·필요한 로컬 derived TF fixture의 해시는 옆 validation JSON에 연결한다.

재현은 저장소 CI의 requirements 두 파일+고정 SDK 설치 절차를 따른다.
`python -m unittest discover -s scripts/tests -p 'test_*.py' -v` 및 scripts/dr_preflight_contract의
unittest/verify_examples.py, 새 생성 전용 SDK ZIP, readiness prepare/verify, TF mock을 실행한다.
로컬 TF fixture는 기존 tests/offline.tftest.hcl에서 SDK 경로만 `.local/trial-phase-sdk-final.zip`으로 바꿨다.
나머지 설정은 같으며 nonhidden 임시 test directory는 시험 후 제거했다. fresh checkout CI는 기존 기본 경로로 새 ZIP을 생성한다.
Windows import를 Lambda Linux 실환경 실행으로 보지 않는다. Mock/Fake SDK·S3·K8s·ASL·HTTP/Secret·TF 경계를 분리한다.
이번 작업의 실제 AWS 조회·Kubernetes mutation·Slack POST·배포·원격 push 횟수는 모두0이다.

## 독립 두 번째 검토와 판정

runtime reviewer는 새 module/workflow/collector/test/runbook과 기존 storage/contract/ASL/legacy Adapter 소비 경계를 검토했다.
원문 Confluence 두 페이지 v10 및 Jira11192를 직접 재조회하고 finding 해결 후20개 회귀를 직접 실행했다.
packaging reviewer는 패키징·readiness·TF IAM·ASL·기존 Adapter·문서/속성과 이전 audit inventory를 대조하고47개를 직접 실행했다.
두 reviewer는 코드를 수정하지 않았다. 미변경 역사114개 전 파일을 이번에 줄 단위로 다시 리뷰한 것은 아니다.
동일 바이트 누적 영역은 이전 독립 audit의 범위를 재사용했고 변경된 source·consumer는 새로 검토했다.

판정: **요청한 로컬 코드 연계 범위 완료 / 해당 범위 PR 가능**, 실환경 통합과 LBT-60 전체 완료는 아니다.
현재 알려진 제한은 새 v0.2의 실환경 연계·보관소 가용성/발행자·순서·cleanup 소유권·필수4항목·복구 단계·DR RTO/RPO다.
Audit 통과를 commit/push/PR 갱신·배포·외부 메시지 전송 승인으로 사용하지 않았다.
