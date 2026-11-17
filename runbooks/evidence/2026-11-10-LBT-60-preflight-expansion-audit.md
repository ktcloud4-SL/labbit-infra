# LBT-60 · 복제 조회 / Delivery 입력 / Lambda 배포 준비 Audit

2026-11-10, Windows 작업 PC. 사용자의 최신 범위는 **실제 AWS 조회 제외**다.
기존 Draft PR #51을 유지하며 배포·복구·merge·외부 메시지 전송은 하지 않는다.
1번 실제 TARGET_IDENTITY 시험은 세션 만료와 사용자 보류로 미실행이다.
이번 산출물은 2번 조회 코드, 3번 입력 준비, 4번 배포 구성의 오프라인 구현·검증이다.
세 항목의 구현과 실환경 운영 검증을 구분하며 LBT-60 전체 완료로 판정하지 않는다.

## 검토 기준과 전체 변경

- repository: `ktcloud4-SL/labbit-infra`
- branch: `codex/feat/LBT-60-dr-precheck-executor`
- fetched origin/main/base: `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`
- tested start HEAD: `2ae1e2d70567205d80f64fc9c6a2b2421e0c546b` + 미커밋 변경
- 현재 source/모든 staged·unstaged·untracked 파일의 식별은 동명 validation의 파일별 SHA256을 따른다.
  Audit/validation은 최종 코드 시험 후 작성했다. 같은 바이트를 커밋하며 문서 변경을 코드 시험으로 주장하지 않는다.
- `C:/Users/user/Documents/ChatGPT/3차 2/PRE_MERGE_AUDIT.md` 전체와 CONTRIBUTING을 읽었다.
  적용 하위 AGENTS/TESTING은 없다. 기존 사용자 승인 범위에서 같은 Draft를 갱신한다.

누적 PR 전체를 검토했다. 파일별 목록·목적·해시와 역사 Evidence 보존 여부는 validation에 있다.

| 범위 | 변경 목적과 검토 경계 |
| --- | --- |
| `.gitattributes`, CI | 정확한 LF/역사 Evidence 바이트, SDK fixture·누적 시험·Terraform mock 전용 CI |
| Lambda 8모듈 전체 | canonical Target/TTL, 소유권, 저장·실패·재시도·재판정·HOLD, 수집기/판정기 consumer |
| `replica_metadata.py` | 신규 STS scope guard, RDS source/engine/state, CloudWatch 최신 lag, 판정·Evidence 연결 |
| 인수 `dr_preflight_contract/` 전체 | 원본 28파일+인수 내역, 실행용 순수 판정 2개와 오프라인 helper 경계 |
| `replica_verdict.py` | 독립 지표 정책 위반이 다른 조회 누락으로 숨겨지지 않게 수정 |
| `dr_delivery_inputs.py` | 고정 Git 소스+선택적 GET 조회 입력 준비, 미연결/미검증 표시 |
| package/requirements | 11개 코드 모듈+고정 SDK, 정확한 ZIP member 해시·순수 Python·생성 전용 출력 |
| Terraform 4파일 | 독립 state 경계, 오사카/대상 ARN/prefix, 최소 읽기 IAM·로그·timeout·동시성·Standard |
| scripts/tests 전체 | 기존 consumer와 신규 Replica16·Delivery7·package3; full176 |
| runbook/ASL/입력 | 두 조회 연결, Delivery 미연결, 정책 예시의 비운영성, 단계 시간 제한과 HOLD |
| Evidence 전체 | 기존 9개 이력 바이트 보존, 이번 Audit/validation만 추가 |

ignored 의존성은 `.local/test-dependencies`, `.local/lambda-sdk`, GitOps clone과 시험 ZIP/log다.
requirements·고정 Git SHA·커밋한 시험 코드로 재구성할 수 있다. 개인 첨부 ZIP은 재시험 필수 입력이 아니다.
현재 코드의 HTTP/WSS/Connector/DB migration/runtime API 변경은 없고 해당 owning 파일은 이 infra 저장소에 없다.
제품 기능 검증·OpenStack mutation·DB 연결을 이 사전점검 시험으로 대체하지 않았다.

## 최신 원문과 요구사항 추적

직접 확인: [공통 계약 60850179 v9](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179)
(2026-11-10T05:46:27.622Z), [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749),
[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) updated 2026-11-10T16:02:28.530+0900,
최신 댓글 [11179](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11179).
공통 계약은 협의 초안이다. 개인 최신156 suite를 팀 시험 수에 합산하지 않았다.
D-24의 Warm Standby 전략 확정과 실제 현재 용량/동작의 실증을 구분한다.

| 요구사항·AC | 원문·구현 위치 | 실제 실행한 자동 시험 | 실환경 근거·공백·판정 |
| --- | --- | --- | --- |
| 7필드 Target/RUN/Plan 고정·다른 RUN의 PASS 금지 | 계약§10.2/11, workflow:35/100, contract/identity_adapter | 기존 전체 회귀, replica `test_context_or_query_parameters_cannot_be_rebound`, 정책 불변성 | Fake 충족, 인증된 Plan 공급/권한은 미검증 |
| STS 계정/ARN 이후 정확한 리소스 읽기 | 계약§8/9, target_identity + replica_metadata:97 | scope guard, 부분 실패, SDK exact parameters, 모든 client 닫힘 | 실제 STS 재인증 전 보류, RDS/EKS 실조회 NOT RUN |
| 오사카 Replica source/state/engine/명시 lag·시각 | 계약§9.1/9.2/12, replica_metadata:40/148/183, replica_verdict:129 | Replica16: 정상/부분 오류/lag FAIL/누락/음수/NaN/중복/미래/만료/시간대 미상 | SDK Stubber/Fake만; 실제 source 형식·지표 발행·권한 미검증 |
| 확인된 FAIL 보존, 미확인은 NV | 계약§9.2/15, 두 Adapter + workflow:198 | RDS 오류+lag60>15 FAIL, source 불일치+metric 오류 FAIL, 오류 원문 비노출 | Mock 충족. 숫자15/180/300은 합성값, 운영 임계값 미정 |
| 바이트·RUN 귀속·TTL 재검증·HOLD | 계약§11~15, workflow:100/198, storage | 원본 손상/누락/교차 문맥, false claim·만료 재판정, S3 Fake 생성 전용/재조회 | 실제 S3/Seal/불변성·서울 장애 접근은 NOT VERIFIED |
| 모든 PASS도 HOLD; Task 성공≠DR 승인 | 사용자/계약§15, ASL + contract/handlers | 기존 allPASS simulation, 두 실제 수집코드 Fake 연결→PASS/PASS/NV→Held | 제한된 ASL interpreter; AWS ASL runtime NOT RUN |
| prepared0/active 기동 기준 구분·고정 Revision | 계약§10, dr_delivery_inputs:51 | Delivery7: dirty working tree 무시/잘못된 commit·Helm override 거부/active0 거부/GET 실패/정보 제한 | 실제 고정 Git4파일 조회. Live Argo/K8s/RBAC 미실행, Delivery runtime Adapter 후속 |
| Lambda SDK/패키징·배포 설정 준비 | 사용자 순서4, package:36/requirements/terraform main:97~181 | package3: 해시 TOCTOU/핀 누락/`-I` SDK import; Terraform validate+mock3 | Windows ZIP import만. 실제 Lambda Linux/IAM/네트워크/배포 미실행 |
| D-24 Reconciliation·운영자 판단, 전체 DR AC | D-24/LBT-60 | mutation 경로/권한 없음 검토 | Fencing/Writer/Promote/DNS/Connector/VM/Failback/공식 RTO·RPO 미실행 |

## 수정 전 findings와 해결

사용자에게 재현/영향·회귀 방향을 보고한 뒤 수정했다.

| ID·심각도 | 당시 파일·라인, 재현/영향 | 수정·회귀·결과 |
| --- | --- | --- |
| R1 / P2 | `replica_verdict.py:133` 수정 전: RDS 누락+신선한 lag60/정책15 → NV. 계약§9.2의 확인된 정책 위반을 숨김 | 완전한 metric 메타데이터의 임계값 위반을 missing 분기 전 FAIL 처리. `test_rds_failure_still_reads_cloudwatch_and_verified_lag_failure_is_not_hidden` PASS |
| R2 / P2 | `target_identity.py` aws_client의 CloudWatch 지원 추가 당시: cloudwatch 호스트 사용, 실제 서비스는 monitoring endpoint라 실조회 실패 가능 | monitoring 오사카 endpoint 명시. `test_production_cloudwatch_factory_uses_monitoring_endpoint_and_pinned_limits` PASS; 실제 연결 미실행 |
| R3 / P2 | `package_dr_precheck.py:57–63` 수정 전: archive write 뒤 source를 다시 읽어 해시. 두 번째 read 값 변경 harness에서 ZIP member/manifest 불일치 재현 | 동일 raw bytes를 쓰고 해시. `test_manifest_hashes_exact_zip_bytes_even_if_source_changes` PASS |
| R5 / P2 | `replica_metadata.py:47` 수정 전: naive 2026-11-10 14:59:30을 Windows KST로 추정해 05:59:30Z로 변환 | datetime timezone 확인, 불명확하면 missing/NV. `test_naive_or_string_metric_time_is_not_assumed_to_be_local_or_utc` PASS |

R4는 reviewer가 동시 편집 전 CI를 읽고 발견한 SDK fixture 누락이다. 최종 workflow는 SDK 설치 후 테스트하므로 해소됐고 추가 수정은 없었다.
기존 인수 Audit의 A1~A3는 이력 그대로 보존했다. 원본28파일 중 현재24개 동일, 의도적4개
(CI/EKS규칙2개/replica FAIL보존) 차이는 validation에서 대조한다. 인수 원본 manifest는 변경하지 않았다.

초기 실패·중간 상태도 구분한다. Terraform 첫 mock run은 plan에서 ARN이 unknown이라 1fail/2skip였다.
mock 값을 plan 시점에 공급하도록 테스트 설정을 고친 뒤 3/3 PASS, 최종 skip0이다.
시간대 재현 첫 scratch 명령은 scripts import path 누락으로 실패했으며 수정한 harness에서 현상을 확인했다.
운영 runbook에도 필요한 두 import 경로를 명시했다. 이전164/171/174/175 PASS는 중간 범위이며 최종176과 구분한다.

## 실패·보안·수명주기

- 입력: Target/plan/정책 유효성·64KiB, READ_ONLY와 합성 모드 분리. 정책 누락은 조회하지 않고 NV.
- 외부 사실: 최신 metric이 잘못됐다고 오래된 정상값으로 대체하지 않는다. 중복·미래·만료·시간대 미상은 미확인이다.
  DB/CloudWatch/STS는 비원자 조회다. lag0/available은 Writer·데이터 정합성/RPO를 증명하지 않는다.
- 소유권·재시도: immutable manifest/Execution.Id hash, create-only Evidence, 충돌시 덮어쓰기 없음.
  같은 Check 재전달은 기존 claim을 읽지만 Finalize가 실제 저장 bytes/TTL을 재판정한다.
  원본 저장 후 claim 쓰기 실패는 원본을 보존하고 HOLD/새 RUN으로 재조회한다. 자동 resume/mutation 없음.
- 동시성: 중복 읽기는 가능하나 서로 다른 원본이 같은 키에 쓰이면 conflict. warm process state에 의존하지 않는다.
  Lambda 예약 동시성은 비용/부하 제한이며 인증/분산락의 대체가 아니다.
- 리소스: 수집기 SDK client/S3 streaming body/임시 subprocess 파일을 닫는다. configured_store의 S3 client 자체는 명시 close하지 않는 기존 구조다. API retry1/연결·읽기 timeout,
  kubectl 요청15초/process25초/출력1MiB, Lambda/ASL 상위 제한. 상위 timeout·Runtime 오류는 별도 감시/사후 확인 필요.
- 정보: ARN/ID·참조 이름만 허용, provider error/Secret/env/CA/endpoint/user/password는 기록하지 않는다.
  Git 입력은 고정 commit, kubectl은 명시적 context GET뿐이며 Secret 값/exec/sync/apply는 없다.
- IAM: RDS/EKS 대상 ARN, CloudWatch 지역 제한, Evidence 전용 prefix GET/PUT와 로그/KMS만 허용.
  Terraform mock은 실제 IAM 권한·bucket 정책·SSE/서울 장애 접근성을 증명하지 않는다.
- 저장/비용: 별도 Terraform state, 기존 bucket만 참조, 로그 보존 명시, 함수를 호출할 때 비용 발생.
  Evidence 자동 만료/삭제/보존기간은 미확정이다. VPC/NAT·상시 EC2·SSM 리소스 추가 없음.
  package output은 ignored .local의 생성 전용 경로, 기존 ZIP은 덮지 않는다. 서명/배포 승인은 별도다.
- 제품 작업 수명주기와 VM Cleanup은 변경하지 않았다. D-24에 따라 Reconciliation 없이 mutation 재실행하지 않는다.

## 검증·독립 리뷰·판정

최종 로컬: repository **176 PASS**, 인수 **138 PASS**, 예제 **4쌍 PASS**,
Terraform fmt/validate 및 mock **3 PASS**, skip0. 신규26개=Replica16+Delivery7+package3.
정확한 명령·UTC·stdout/stderr·소스 해시·SDK ZIP 해시는 동명 validation에 담았다.
실제 GitOps SHA `d73cf9a3d251dace10a6befc18147d4ccfc79ce0`의 4파일 읽기는 실행했고
대상 계정/DB/EKS는 합성값을 사용했다. 실제 Git 조회를 실제 AWS/Live 배포 증거로 표시하지 않는다.

독립 reviewer `/root/review_target_identity`는 구현 수정 없이 누적 범위와 최신 SSOT·consumer를 검토했다.
R2/R3를 독립 확인했고, R4 동시 편집 해소를 확인했다. 초기174/138/examples4 및 Terraform3 직접 PASS,
최종 R5/ASL 추가 후 독립176 PASS와 문서·설정 대조를 확인했다. 누적71파일·inventory70개 해시·역사9개 보존·원본28파일 출처·ZIP 전체 member·새 checkout 바이트도 독립 대조했다.
인증된 AWS 원본·실제 IAM/S3/Lambda/ASL·클러스터 접근/전체 DR E2E는 검토/시험할 수 없었다.

**판정: 이 오프라인 구현·배포 준비 범위는 PR 가능이며 기존 Draft 리뷰 대상으로 제출한다.**
운영 배포 가능·사전점검 1차 전체 완료·LBT-60 완료 판정은 아니다.
실제 TARGET_IDENTITY 읽기 시험, Replica 응답 형식·지표 실증, Delivery 판정 Adapter/RBAC/Pod소유권·digest·Secret결속,
Plan 승인·S3 보존/Seal/접근성, Lambda Linux와 AWS Step Functions 통합 검증이 남아 있다.
기존9개 역사 Evidence는 수정하지 않았고, 기존 G6 공식 RTO NOT MEASURED / 시간형 RPO NOT VERIFIED를 유지한다.
