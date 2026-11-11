# LBT-60 · 1단계 제한 시험 Plan·TTL·참고 Evidence 인수 준비 audit

2026-11-11 Windows/PowerShell. 사용자 요청은 합의한 제한 시험 기준을 Plan·경계 시험·참고 Evidence에 반영하고,
스터디 문서 보완 후 기존 Draft PR #51에 반영하는 것이다. 실제 AWS 조회/변경·Slack 전송은 수행하지 않는다.
1단계 최종 인수는 정확한 최종 PR HEAD에 대한 희철님 독립 QA 이후다.

## 고정 범위와 최신 원문

- 저장소 ktcloud4-SL/labbit-infra, branch codex/feat/LBT-60-dr-precheck-executor.
- 누적 base f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd, 시험 parent HEAD f159eb02978e072ab41a956d24d804a259805c66.
- 확인한 main 960470ebbe8221fb8152df10a0f26a7bc5439f42. 이 audit는 미커밋 후보 시점이며 파일별 해시를 receipt로 고정한다.
- PRE_MERGE_AUDIT.md와 CONTRIBUTING.md, staged/unstaged/untracked 전체를 대조했다.
- 새로 조회한 SSOT: 공통 계약 [60850179 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
  인계 [61276178 v12](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/61276178),
  [LBT-60 최신 댓글 11201](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11201),
  인수표 [63275012 v1](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/63275012),
  스터디 [63045633 v5](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/63045633).
- 이번 15/180/300 및 인수 역할·범위의 직접 근거는 사용자가 이번 세션에서 공유한 희철님 합의 회신이다.
  운영 정책·공식 RPO 목표나 모든 SSOT의 이미 반영된 확정값으로 확대하지 않는다.
- 개인 QA 230/230 CI 성공은 최신 Jira의 담당자 보고다. 개인 저장소 CI를 이 작성자가 실행/검증한 결과가 아니다.

이전 누적 172파일 중 170파일은 parent 및 이전 receipt SHA와 동일하다. 기존 수정은 .gitattributes와
aws-dr-trial-phases.md 두 개뿐이다. 새 Plan·테스트·참고 기록·audit·receipt와 그 consumer 경계를 직접 검토했다.
전체 179파일의 목적/바이트/SHA/검토 재사용 여부는 validation.json inventory에 기록한다(receipt 자기 자신은 제외).
같은 바이트의 과거 런타임·TF·계약·샘플·Evidence는 이전 누적 audit를 재사용했으며 전부 새 줄 단위 검토했다고 주장하지 않는다.

HTTP/Connector/Realtime/DB migration/Application Runtime은 실제 제품 경로 변경이 없어 새 계약 변경은 해당 없음이다.
기존 DR consumer인 workflow.begin/check_and_record/finalize, phase_delivery.anchor_value/review_bytes,
replica_metadata.verdict 및 순수 replica_verdict, handoff replay와 생성 전용 저장 경계를 재확인했다.

## 요구사항 → 구현 → 시험 → 실제 근거

| 요구사항·원문 | 구현 위치 | 실제 자동 시험 | 실환경·공백 |
| --- | --- | --- | --- |
| 합의: 제한 시험 15/180/300, 운영/RPO와 분리 | inputs/dr-stage1-limited-trial.plan.json:1, operations/aws-dr-trial-phases.md:95 | test_stage1_acceptance.py:48 세 Phase 요청과 정책·RUN·Target·profile·고정 기대 결과 비교 | 합성 입력만. 실제 Plan/승인 아님 |
| 공통 TTL 이전에 metric TTL 만료, Finalize 재검토 | 기존 workflow.py:235, replica_metadata.py:183, replica_verdict.py | metric179/180 PASS·181 NV, common299/300 PASS·301 NV; 실제 workflow 호출 | Mock/MemoryStore, 실제 CloudWatch clock/지연 미측정 |
| lag15 포함·초과 정책 FAIL, 누락/미래/실패 NV | 기존 replica_verdict.py, 새 경계 테스트 | 14.999/15/15.001, 누락/음수/미래/오래됨/조회 실패 | 실제 장애/손실 판정 아님 |
| 알려진 FAIL 보존·4NV/HOLD 유지 | 기존 workflow.finalize, Phase Adapter | FAIL의181/301 재검토와 모든 경계의 HOLD/recoveryfalse/cloudfalse·4NV 확인 | Single Writer/업무 기능/DR 승인 미검증 |
| 참고 Evidence는 출처·회차 구분, 현재 PASS에 합산 금지 | stage1-reference/manifest.json:1 및 정확한 기존 사본2개 | bytes/SHA/크기·Pod UID 연결·RUN01 격리·현재 Finalize 미주입 확인 | 기존 기록 사본. raw provider/출처 인증·새 측정 아님 |
| 세 점검→Evidence→DELIVERY_CONFIG→Finalize 연결 | 기존 workflow/identity_adapter/replica_metadata/phase_delivery 및 정상3·부정10 fixture | 전체 scripts322 PASS, 판정138 PASS, 기존예제4쌍 PASS | 새 v0.2 실제 AWS/S3/Argo 통합 인수 아님 |
| 스터디 현재 상태·1단계 완료 범위 정정 | Confluence63045633 §6.3~7 교체 초안 | 독립 reviewer 초안 대조; 게시 후 재조회 예정 | 최종 HEAD QA·인수 대기 명시 |

행 번호는 이 후보 기준이며 실제 소비 코드는 parent와 바이트 동일하다. 스터디 게시 결과와 원격 CI는
push 이후 별도 확인한다. 이 정적 receipt는 게시·원격 CI를 미리 성공으로 기록하지 않는다.

## 수정 전 finding 및 알려진 한계

| ID·심각도 | 당시 위치·재현·근거 | 영향·조치·확인 |
| --- | --- | --- |
| S1-DOC/P3 | 스터디63045633 v5 §6.3의 DELIVERY_CONFIG/Finalize 미연결 문장·264/TF4 수치, §7 미합의 표현 | 최신 기존 구현·합의와 불일치. 수정 전 사용자에게 보고 후 해당 구간 초안 정정, 다른 구간 보존 및 게시 후 대조 |

코드 결함으로 확인된 추가 finding은 없다. 아래는 명시적 한계이며 구현 완료로 은폐하지 않는다.

- RUN manifest는 자기 replica_policy를 고정하지만 공통 trial anchor는 replica_policy를 고정하지 않는다.
  새 Plan/시험은 세 입력의 정책을 대조한다. 실행기가 cross-Phase 복제 정책 변경을 자동 거부한다고 주장하지 않는다.
  실제 사용 전 세 요청의 사전 대조가 필요하고 자동 강제는 계약·호환성 검토 후 후속 작업이다.
- Phase 순서는 수동 절차·독립 QA로만 확인한다. anchor는 분산 fencing/승인/발행자 서명이 아니다.
- RUN01의 bool/UID 중심 owner/digest·CSI 관측은 raw provider 응답이 아니다. 참고 자료를 서명된 공급망·현재 런타임·
  전체 필수 설정·DB pool·업무 E2E 증거로 격상하지 않는다. Secret 값은 포함하지 않는다.

## 실패·보안·수명주기 검토

- 15/180/300을 전역 기본값으로 바꾸지 않았다. 누락 정책은 기존 NV이며 미검증/유휴를 임의 0으로 바꾸지 않는다.
- 새 Plan은 OFFLINE_FIXTURE_REPLAY_NOT_LAMBDA_EVENT, 합성 계정/리소스, 실행 승인 false다.
  실환경에는 새 Trial/RUN 및 정확한 대상/Revision/참조를 별도로 준비한다. 합성 ID를 실제 Evidence로 재사용하지 않는다.
- 저장/재시도/owner/target/SHA/TTL/FAIL 보존 코드는 변경하지 않았다. 전체 기존 회귀에서 충돌·응답 유실·잘못된 대상·
  duplicate RUN·변조·누락·허위 PASS·부분 begin 및 FakeS3 경계를 다시 실행했다. 실제 분산/재시작/권한 입증은 아니다.
- 참고 사본은 .gitattributes에서 변환을 막아 기존 CRLF 바이트를 보존한다. 입력 wrapper나 현 Phase Evidence에 주입하지 않는다.
  해시는 로컬 파일 식별만 보장하며 발행자 인증/불변 보관과는 다르다. 원본 RUN03는 수정하지 않았다.
- 원격 배포/네트워크/VM/DB/소켓/리소스 생성 경로를 추가하지 않았다. 이번 작업의 자원 Cleanup은 해당 없음이다.
- 원문 기록과 새 사본을 대조하고 자격증명·Webhook·Secret 값·개인키가 없는지 확인했다. raw provider error를 새로 저장하지 않는다.
- Confluence legacy 읽기 도구는 html+snapshot 요청에도 snapshotToken/localId를 반환하지 않았다. Markdown 원문에서
  §6.3~7만 교체하며 최신 version/body 대조 및 비대상 구간 보존·게시 후 재독출로 보완한다. HTML roundtrip 검증은 수행하지 못했다.

## 실행 및 독립 리뷰

작성자 새 실행: targeted7 PASS, full scripts322 PASS(78.006s), 판정138 PASS, 예제4쌍 PASS; 모두 skip0/실패0.
7개는322개에 포함되며 독립 reviewer 재실행과 중복 합산하지 않는다. 외부 경계는 Fake/MemoryStore/SDK Stubber·로컬 Git·
in-process ASL 및 ZIP subprocess다. 실제 AWS 조회·변경·Slack HTTP는 0이다. 시험 중 초기 실패는 없었다.
기존 TF mock6+Slack mock8은 소스 동일하므로 parent CI42976044803의 과거 결과를 재사용한다. 로컬에서 이번에 TF를 다시 실행하지 않았다.
새 PR CI는 별도 exact HEAD와 merge ref를 확인한다. 실제 운영 통합/E2E·S3/KMS·최소권한·timeout·수신 시험은 2단계다.

독립 reviewer /root/review_stage1_acceptance는 별도 agent로 기존 ReplicaTests16 및 새7개를 직접 실행해 모두 PASS/skip0을 확인했다.
새 Plan·테스트·runbook·참고 사본·스터디 초안을 직접 대조하고 기존170파일 해시/parent 바이트 일치도 독립 확인했다.
trial 정책 anchor 한계를 지적했으며 Plan/문서에 한계를 명시한 현재 범위에 동의했다. 추가 confirmed finding 없음.
최종 inventory/receipt는 추가 독립 확인 후 게시한다. 이 리뷰는 희철님의 독립 QA 인수를 대신하지 않는다.

요청한 **1단계 인수 자료·오프라인 검증의 Draft PR 반영 범위**에서 미해결 차단 결함은 없다.
실제 AWS/권한/전송 승인은 없으며 전체 LBT-60·1단계 최종 인수·DR 복구·RTO/RPO 완료를 의미하지 않는다.
최종 희철님 QA와 2단계 실환경 검증이 남아 있다.
