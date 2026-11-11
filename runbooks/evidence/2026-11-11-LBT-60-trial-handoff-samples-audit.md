# LBT-60 · Trial v0.2 독립 QA 인수 샘플 audit

2026-11-11 Windows/PowerShell. 사용자 요청은 정상·부정 JSON/기대 결과 작성·시험과 기존 Draft PR51 반영이다.
팀원 메시지는 작성만 한다. 실제 AWS 조회·Slack 송신·배포·설정 변경·DR 실행·merge는 수행하지 않았다.

## 고정 소스·전체 검토 범위

Repo `ktcloud4-SL/labbit-infra`, branch `codex/feat/LBT-60-dr-precheck-executor`.
PR base `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`, 직전 HEAD/remote
`83bb52eda86ed02c032fd733d09100ef66fd3526`, latest main
`960470ebbe8221fb8152df10a0f26a7bc5439f42`를 확인했다. base→HEAD와 staged/unstaged/untracked 전체를 대조한다.
최종 후보 파일별 목적·SHA256·바이트 수는 [validation inventory](2026-11-11-LBT-60-trial-handoff-samples.validation.json)에 기록한다.
자기 JSON만 순환 해시를 피하려고 inventory에서 제외하고 commit/index/새 checkout에서 별도 바이트 대조한다.

직전 누적127파일 중124파일은 HEAD와 바이트가 같다. 변경된 기존3파일은 Git 속성·CI 경로·Trial runbook이다.
새 verifier·테스트·합성 JSON/README·본 audit/validation을 검토한다. 기존127파일을 새로 전부 줄 단위 재검토했다고 주장하지 않는다.
동일 바이트 영역의 요구사항·호출자·consumer·설정·실패 검토는
[직전 누적 audit](2026-11-11-LBT-60-trial-phases-audit.md)와
[publication audit](2026-11-11-LBT-60-trial-slack-publication-audit.md)를 재사용한다.
Lambda·ASL·Terraform·기존 판정기·과거 실제 Evidence는 변경하지 않았다.

사용자 PRE_MERGE_AUDIT.md와 저장소 CONTRIBUTING.md를 읽었다. HTTP/Connector/Realtime/DB migration/
Application Runtime은 이 샘플로 제품 계약을 바꾸지 않으며, 기존 collector가 선별한 메타데이터와 Phase 소비 계약을 따른다.
서비스 기능·Secret mount·owner chain·digest·Single Writer를 추가로 증명하는 변경은 아니다.

## 최신 SSOT·추적성

직접 확인한 원문: [공통 계약60850179 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
[인수 문서61276178 v12 §14](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/61276178),
[LBT-60 최신 댓글11198](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11198).
검토 도중 v11→v12 갱신을 확인하고 새 §14를 읽었다. v12는83bb52e의 v0.2/Finalize 구현을 확인하며 §13의 구현 전 상태를 갱신한다.
개인 QA22개 함수 작성/신규 CI 미확인과 팀 fixture 대기를 구분한다. 개인203 PASS나 운영 계약 확정으로 확대하지 않는다.
현재 Trial 필드·profile·TTL/정책값은 검토안이며 Owner merge/배포·운영 GO 승인은 아니다.

| 요구사항·원문 | 구현·검토 위치 | 자동 시험·실제 결과 | 실환경 Evidence·공백 |
| --- | --- | --- | --- |
| 사용자: 정상·부정 입력과 기대 JSON | inputs/dr-trial-handoff/manifest.json·README·14쌍, 별도 QA 기대1쌍 | verifier 실제 workflow.begin/check_and_record/finalize replay14쌍, 고정 기대 JSON 비교 | 전부 합성; AWS/S3의 실제 원본이 아님 |
| v12 §14: 공통 시험·3RUN·pre/active/cleanup | manifest.trial_plan, normal-pre/active/cleanup, verifier.verify_plan_binding | 정상3개 서로 다른 RUN·같은 anchor·단계별 stage/시각, manifest Target 변조 거부 | 새 v0.2의 실제3RUN 수집/배포 연계 미실행 |
| Ref/SHA/관측·판정 경계 | negative-input/claim-ref/hash, expired/future, metadata-fail | Begin 거부와 Check NV/FAIL·Finalize NV/FAIL 구분, 원본 encoded(body) SHA 검증 | S3/KMS 접근·발행자 인증·서울 장애 중 보관소 접근 미검증 |
| 4NV/HOLD·metadata PASS≠GO | negative-safety-pass·normal 기대 결과·실제 phase_delivery/workflow 소비 | 정상 앞2점검 PASS·Delivery NV, 모든 인수 RUN execution_gate HOLD/false; 4NV 유지 | 설정·provenance·기능·Single Writer 미검증 |
| 독립 QA 순서 비교, runtime 순서 보장 아님 | qa-active-before-pre, qa-order-reversed, README | 단일 RUN replay와 별도 QA 기대 구분, 중복/다른 Phase 참조 거부 | 희철님 개인 QA 실제 호출 안 함; team cross_phase_order_verified=false |
| 기존 Draft PR 반영·메시지는 사용자 전달 | 동일 branch·PR51, 작성한 PR 설명·최종 메시지 초안 | index/commit/새 Windows checkout 바이트 및 원격 HEAD/Draft/CI를 별도 확인 | merge/배포/팀원 메시지 전송 안 함 |

## Findings — 수정 전 보고와 해결

| ID·심각도 | 파일·당시 라인·재현 | 영향·필요한 회귀 | 처리 |
| --- | --- | --- | --- |
| S-01/P2 | ignored .local/build_trial_handoff_samples.py:46, identity 전용 Fake로 CloudWatch 호출 | 정상 복제 관측도 QUERY_FAILED/NV가 되어 정상2PASS 주장을 충족하지 못함 | 사용자 보고 후4서비스 allowlist Fake 수정·fixture 재생성. 정상 점검 상태의 독립 의미 assertion으로 재검증 |
| S-02/P3 시험 오류 | scripts/tests/test_dr_trial_handoff_samples.py:33, report.target.stage 참조 | Finalize에 없는 필드로 KeyError. 계약 변경이 아니라 RUN manifest의 Target을 확인해야 함 | 수정 전에 설명 후 test만 수정. 초기11개 중1ERROR 로그 보존, 최종 회귀 PASS |
| S-03/P2 독립 리뷰 | scripts/dr_trial_handoff_samples.py:96-132, manifest Target만 변경하거나 cleanup→pre 결과 참조 | 실제 replay JSON이 같다는 이유로 모순된 별도 계획/Phase 매핑도 검증 성공. 독립 인수 기대값 신뢰 경계 누락 | 사용자 보고 후 정상/QAsetup의 요청·RUN manifest·trial anchor를 manifest 계획과 대조. QA Phase/RUN/trial·중복 참조 검증, 회귀2개 추가. 독립 reviewer 재현→수정 확인 |
| S-04/P3 문구 | ignored .local/trial-handoff-pr-body.md의 최신 검증 bullet, replay13개 표기 | 테스트13개와 샘플14쌍 수량 혼동 | 사용자 보고 후 회귀13개·replay14쌍으로 분리. reviewer는 두 SDK factory 차단 아래 두 범위를 함께 재실행 |

수정 후 검토한 샘플 범위에서 추가 차단 결함은 확인하지 못했다. runtime 결함을 발견하거나 수정한 것으로 기록하지 않는다.
S-01의 초기 fixture 초안은 공유/commit 전 폐기했다. 역사 RUN03이나 과거 audit 원본은 다시 생성하지 않았다.
expected JSON의 최초 값은 실제 현 runtime 실행으로 만들었으므로, roundtrip만으로 정확성을 주장하지 않는다.
별도 의미 assertion으로2PASS/Delivery NV·10metadataPASS·4NV/HOLD·거부 reason·hash·시각·그룹 계획·Phase 매핑을 확인한다.

## 실패·보안·수명주기

- 입력/포장: fixture는 Lambda event가 아니다. JSON파일별512000바이트 한도, 파일명 allowlist·중복/추가 파일 거부.
  container 전체 hash와 원본 phase_report의 encoded 바이트 hash를 구분한다. 잘못된 원본 Ref는 Begin에서 거부하며 가짜 Finalize를 만들지 않는다.
- 상태·시각: 고정 UTC/TTL로 정상/만료/미래 관측을 비교한다. 정상3Phase와 역전된 active 사례는 대안 시나리오로, 같은 RUN의 실제 이력으로 합치지 않는다.
  Phase 간 순서/선행 완료를 team runtime이 강제한다고 주장하지 않는다. QA 기대1쌍은 별도 자료다.
- 변조: 입력 SHA 불일치, 저장 Claim Ref/SHA 변조의 경계를 나눴다. MemoryStore.objects 직접 변경은 시험 전용 손상 재현이다.
  production put_once를 우회하는 기능이나 uploader는 추가하지 않았다.
- 소유권/재시작/중복: 매 replay는 새 인메모리 store이며 외부 자원을 만들지 않는다. 동일 RUN/계획 대안 fixture를 실제 trial 이력으로 합치지 않는다.
  durable lock·retry·실제 분산 실행 보장은 기존 runtime 범위로, 이 harness의 역할이 아니다.
- 비밀/네트워크: account000000000000·합성 리소스·로컬 fixture Git SHA·S3 URI 라벨만 사용한다. collector는 주입된 관측 객체를 반환한다.
  reviewer는 두 SDK client factory를 차단해13회귀+replay를 실행했다. 실제 AWS/Slack/HTTP/S3 호출0, credentials/helper/SDK ZIP 원격 추가0.
- Git/CI: JSON은 clean/smudge/filter/ident 변환을 막고 새 verifier/test/docs는 LF 고정. CI path가 새 JSON/verifier 변화를 포착하며 기존 scripts/tests에서 검증한다.
  운영 IAM/RBAC/환경 변수·의존 SDK·배포 설정·애플리케이션 상태는 변경하지 않는다.

## 실행·두 번째 리뷰·한계

최종 명령·tested source의 SHA와 로그 receipt는 validation에 기록한다.
Windows CPython에서 scripts315/315, 공통 판정기138/138, 기존 예제4쌍, 신규 subset13/13,
실행기 replay14쌍+별도 QA 기대1쌍을 확인한다. skip0. subset13과 독립 reviewer13은 전체315에 포함되어 합산하지 않는다.
수정 전 full313 PASS 및 초기 subset 오류·리뷰 재현 로그를 보존하며 최종315와 구분한다.

Terraform/ASL/runtime 바이트가83bb52e와 같아 로컬 TF mock6·SDK ZIP의 이전 결과를 재사용한다.
현재 full315에는 패키징·readiness·ASL in-process 경계가 포함된다. 원격 최신 HEAD CI는 별도로 TF/패키징까지 다시 실행한다.
로컬 Mock/Fake·메모리·격리 ZIP 검증은 실제 Linux Lambda/SFN/S3/KMS/Kubernetes/Slack 통합이 아니다.

구현을 하지 않은 reviewer `/root/review_handoff_samples`가 최신 SSOT·전체 누적 범위와 새 모든 JSON/해시/문서·실제 consumer를 검토했다.
직접13개 회귀·14쌍 replay+별도 QA 기대를 실행하고 S-03을 보고/수정 재검증했다. 기존127파일 중 동일124바이트는 이전 audit 재사용이다.
실제 AWS·개인 QA 코드 실행 및 역사 전체 파일의 새 줄 단위 검토를 수행하지 않았다는 한계를 명시했다.

판정은 **이번 합성 샘플 인수 자료의 Draft 반영 범위**에 한정한다. 전체 LBT-60 완료·개인 QA 인수 완료·DR 안전 승인으로 확대하지 않는다.
잔여: 실제 원본 인증/보관소, 새3RUN 실제 수집→S3/KMS→Lambda/SFN, Slack 수신, 자동 Phase 순서·cleanup ownership,
필수4NV·Fencing·DB 승격/DNS·서비스 기능·Failback/재보호·공식 RTO/시간형 RPO는 미검증이다.
