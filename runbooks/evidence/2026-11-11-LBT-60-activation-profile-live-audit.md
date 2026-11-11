# LBT-60 · 기동 후 보조 검증 실조회 Audit

2026-11-11 / Windows / 기존 labbit-admin3 및 Osaka bootstrap 역할.
사용자가 승인한 다음 작업: 수정된 phase 도구의 실제 post 조회를 위해 기존과 동일한 Backend/Web 앱만 수동 기동·검증·정리.
이번 시험은 사전점검 HOLD를 우회한 자동 복구가 아니다. DB 승격·DNS 전환·Worker·IAM/RBAC·인증 설정 변경은 없다.

## 버전과 전체 변경 검토

Repo ktcloud4-SL/labbit-infra / branch codex/feat/LBT-60-dr-precheck-executor.
base f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd / HEAD d6c7dfaceec45d96e3adf158840ca1f82d1205a2.
production phase collector는 앞선 offline 검증과 같은 미커밋 바이트
`652ae0bd714f6a0c0feeffca5aeae7060bfb3a39e98c69c11988ed635fc16bb9`다.
이번 변경은 운영 문서·실측 Evidence와 ignored 시험 helper의 Sync 재조회 처리다. Lambda/판정기/ASL/TF 변경은 없다.

validation JSON에 base→HEAD + staged/unstaged/untracked 전체 파일별 목적·경계·해시를 기록한다.
누적 변경은 이전 audit와 대조하고 이번 증분 및 영향받는 lifecycle/consumer를 검토했다.
누적93개 전 파일의 새 독립 전수 라인 리뷰·전체 PR 준비 판정은 수행하지 않았다. commit/push/PR 수정도 없다.
ignored helper·Go parser·도구/요구사항 해시는 RUN03 source receipt12개에 기록하며, 바이너리·인증·환경을 포함한 clone 단독 재현은 지원하지 않는다.

## SSOT 추적성

사용자 PRE_MERGE_AUDIT.md·저장소 CONTRIBUTING.md 및 같은 세션에서 직접 읽은
[공통 계약60850179 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
[DR 제안60260353 v3](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60260353),
[LBT-60 본문/AC·11183·11191](https://samsunglions.atlassian.net/browse/LBT-60)을 적용했다.
원문 캐시 `.local/activation-profile-ssot.json`과 과거 audit는 당시 날짜/버전의 근거다.
문서의 과거 '실조회 미실행'을 현재 실측과 섞지 않으며, 개인 판정기164건 증분은 이번에 팀 코드로 인수하지 않았다.
고정 GitOps `cad804831e048d6c30e4fd923997c40e306aa226`의 Application/values/chart와 이전 승인 시험 계획을 재사용했다.

| 요구사항·AC | 구현·회귀 | 실제 Evidence·판정 |
| --- | --- | --- |
| 현재 앱-off 구성에서 전/후 별도 관측 / 사용자·계약§2 | dr_delivery_phases.collect, pre 기본/명시적 post profile; 기존28개 phase 회귀 | RUN03 pre9GET → 수동 기동 → post9GET → 정리 후 pre9GET. sourcehash 동일 |
| post는 pinned commit·sole replica override·Synced/Healthy·Deployment/Pod metadata / 계약§2·11 | exact source 비교·명시적 replica 계획·기존 generation/이미지/Ready 검사 | post-activation-latest.json 제한된10점검PASS +4NV. 실제 app spec과 plan 일치 별도 확인 |
| 실제 복구는 별도 운영 작업, 항상HOLD / 계약§1·4 | 조회 함수는 GET만. wrapper가 별도 승인된 trial helper start/cleanup 호출 | 2App+7workload 생성·정리. 모든 보고서HOLD/recovery_authorized=false. DR GO 없음 |
| 안전한 오류·재조회·소유 리소스 정리 / 사용자·계약§4 | request_sync fresh UID/RUN/spec/operation/RV +최대3회; 원래 UID cleanup | 첫 RUN02 PATCH422중단→App1개 정리. RUN03 두 요청첫시도접수→9개소유리소스정리·Pod0 |
| 인증/계정/리전·쓰기 영향 제한 / 사용자 승인 범위 | 기존 Client STS/clusterARN/TLS/기존역할. namespace/route baseline·DSN in-memory pgx검사 | 계정/Osaka cluster 확인, DSN Osaka only/TLS, external route 없음, 서울 DNS/DB replica/기존노드3·인증UID2·공용config 유지 |
| 비민감 Evidence·RUN/Target/source·시각 결속 / 계약§8·14 | report+query trace+source receipt+manifest | 로컬 원본·해시 대조. 원격 Evidence 인증/불변성/TTL 운영정책은 미검증 |
| LBT-60 전체 전환·기능·RTO/RPO·Failback/재보호 AC | 이번 범위 밖 | 미충족/후속. 앱 관측을 전체 DR 완료로 보지 않음 |

제품 HTTP/OpenAPI·Connector·Realtime·DB migration/runtime 코드/계약은 변경하지 않았다.
공개 GET은 기존 서비스의 제한된 `/`200·`/api/v1/me`401 비교만 수행하며 로그인/인증 성공·업무 E2E 증거가 아니다.

## 수정 전 Findings와 대응

F-LIVE-SYNC-1/P2 — ignored `.local/osaka_app_trial_20261111.py` 수정 전199~208.
생성 응답의 resourceVersion으로 한 번만 Sync PATCH하고 오류 시 중단하여 RUN02 BackendApp은 생성됐지만 Web은 생성되지 않았다.
실제 PATCH422·동일 UID/spec/RUN·operation 없음·Web404를 재조회했고 이를 사용자에게 보고한 뒤 수정했다.
**422의 정확한 원인은 원문 오류를 보관하지 않아 확정하지 않는다. resourceVersion 경합은 가능한 설명일 뿐이다.**

먼저 원래 helper로 App1개를 UID 조건부 삭제하고 최종 무잔여·기존 환경을 확인했다.
그다음 Sync 요청 전마다 실제 UID/RUN/spec/finalizer/operation/진행 상태/RV를 재조회하도록 보완했다.
409/422만 최대3회 새로 확인 후 동일 고정 요청을 보내며, 다른 오류·기존 작업·리소스 교체/설정 변경 시 중단한다.
성공/시도/거절 이력을 receipt에 기록한다. 응답 유실을 성공으로 추정하거나 기존 작업을 덮어쓰지 않는다.
보완 후 freshRV·409/422·UID/spec/marker/operation/Running 변화·3회상한·403중단을 검증한 offline5개가 PASS했다.
이는 production 복구 실행기의 재시도 기능이 아니라 이번 수동 시험 보조 도구 보완이다.

## 실행·검증·원본

- RUN02: 11:29 준비, 11:30 Sync422로 중단, 11:30:57 App1개 정리. 최종 환경/기동 전 재조회도 기록.
  source snapshot과 start-error-observation·cleanup·finished를 보존했다. 실패 기록을 RUN03 성공으로 덮어쓰지 않았다.
- RUN03: 11:33 준비·dry-run9개201, 11:34:28 수동 시작, 11:34:43 post9GET 수집 완료.
  Backend/Web 각1개 Synced/Healthy, Deployment 기대 조건·selector Running/Ready 확인. 실제 post10PASS/4NV, FAIL0.
- 11:35:16까지 시험 생성 App2개·Deployment2개·Service3개·ServiceAccount2개 삭제.
  남은 계획 리소스/selectorPod0, 이후 전체 labbit Pod0·App0·해당 리소스 없음 확인.
- 11:35:38까지 정리 후 pre9GET·환경 대조. 서울 DNS 유지·Osaka DB available/서울 replica 유지,
  기존 노드3개 UID·기존 인증Secret2개 UID·공용 AWS/kubeconfig 해시 동일. 새 Secret/권한/공용 설정 등록 없음.
- RUN03의 live probe는 `collect(..., reader=...)`를 직접 호출했다. reader는 계정/리전/clusterARN을 확인한 TLS CA/hostname 검증 transport다.
  기존 kubectl CLI transport를 실제 실행한 시험은 아니며, `requested_context` 문자열만으로 인증을 입증하지 않는다.

핵심 collector 소스/테스트는 이전 full264·계약138·예제4쌍 검증 당시와 동일하다. 이번에 다시 실행한 것으로 세지 않는다.
시험 helper 변경에는 offline5건을 새로 실행했고 독립 reviewer도 직접 실행했다. 초기 wrapper Fake7건은 RUN02 버전 검토다.
실제 post trial은 현재 소스의 외부 연계 검증이며, Lambda/Step Functions 배포·S3/KMS·Slack·TF plan/apply는 하지 않았다.

NOT_VERIFIED 유지: REQUIRED_SETTINGS(Secret 존재·mount), RUNTIME_PROVENANCE(owner/digest),
SERVICE_FUNCTIONS(API/Auth/DB/Connector), SINGLE_WRITER. 이번에는 localhost health probe/SQL도 추가 실행하지 않았다.
실제 Pod imageID를 별도 선별 기록했어도 이 도구가 owner/digest를 입증한 것으로 승격하지 않는다.
준비된 EKS/RDS·기존 노드·캐시된 이미지의 제한 시험으로 공식 RTO/RPO·Warm Standby 전체 검증이 아니다.

로컬 `.local/osaka-phase-live-20261111-02`와 `...-03`에 시각별 보고서·요청 trace·별도 원본·source snapshot·manifest를 보관한다.
validation JSON은 각 원본의 바이트 SHA·실행소스·결과/시각을 연결한다. raw env·Secret/DSN/token·provider 오류 본문은 저장하지 않았다.
다른 사용자의 재현에는 승인된 AWS 접속과 기존 인증/환경·명시적 시험창 및 별도 로컬 Evidence 전달이 필요하다.

## 독립 리뷰·실패/보안/수명주기·판정

/root/review_osaka_trial은 변경 helper/wrapper·고정 범위·부분 실패/정리 경계를 검토하고 offline5건을 직접 실행했다.
실제 mutation 전 검토를 받았으며 기존 실행/새 결과·source·원본 hash의 최종 대조 결과는 validation에 기록한다.
최종 독립 대조에서 inventory101개, RUN02 원본35개/RUN03 원본47개, 실행소스12개/텍스트 snapshot10개와
실제27GET·post10PASS/4NV·정리/기존 환경 결과가 일치했다. 검토 범위에서 추가로 확인된 결함은 없다.
RUN03의 Sync는 모두 첫 시도 성공했으며 보완된 재시도 분기는 Fake5건으로만 검증했다.
reviewer는 실제 클라우드/Secret에 접근하거나 파일을 수정하지 않았다.
입력/source 변경, 기존 App/Pod·외부 route 존재, IAM/네트워크 실패, UID/spec/operation 교체는 자동 수정하지 않고 중단한다.
부분 실패는 receipt를 남기고 실제 상태를 재조회하며, 정리는 소유 UID/plan·생성시각·추적 label/annotation 조건을 요구한다.
새 controller나 작업 잠금/승인/TTL·원격 보관을 구현하지 않았다. 운영용 자동 복구로 확대 적용하지 않는다.

판정: **보조 도구의 기동 전/후/정리 후 실조회 범위 검증. 전체 결과는 NOT_VERIFIED/HOLD 유지.**
기존 DELIVERY_CONFIG adapter/Lambda/공통 판정 계약과 연결한 것은 아니다.
그 통합 전에는 희철님과 단계별 필수 조건·보조 프로필·Evidence/Ref binding·미검증 항목 처리 방식을 협의한다.
메시지는 전송하지 않았으며, 전체 PR 준비·전체 DR 완료·운영 전환은 판정하지 않는다.
