# 공통 시험 ID와 단계별 RUN 인수

이 문서는 TRIAL_ID 확장의 팀 연계안이다. 기존 인수 판정기·Target의 7개 필드와
기존 Delivery Adapter 계약을 변경하지 않고, 새 Phase 보고서용 Adapter를 추가한다.
복구 실행·승인·배포·Slack 실제 전송은 포함하지 않는다.

## 식별자와 계획

하나의 시험은 공통 `trial.trial_id`와 세 개의 **서로 다른** RUN_ID를 사용한다.
한 RUN의 `target.stage`를 수정하거나 이전 RUN의 PASS를 새 단계에 복사하지 않는다.

| phase | target.stage | profile | 기대 상태 |
| --- | --- | --- | --- |
| pre-activation | prepared | git-source | Application/Deployment 미등록 또는 고정 Git의 replica 0, 앱 Pod 0 |
| post-activation | active | pinned-replica-override | 명시한 replica 계획, 고정 Git Revision의 Argo/Deployment/Ready Pod 메타데이터 |
| post-cleanup | prepared | git-source | 새 조회로 최소 대기 상태 재확인. 삭제 행위·시험 소유권 자체를 증명하지 않음 |

세 단계에 동일한 trial 객체를 사용하되 `phase`만 바꾼다. 합성 예시:

```json
{
  "trial_id": "trial04",
  "phase": "pre-activation",
  "run_ids": {
    "pre-activation": "trial04-pre",
    "post-activation": "trial04-active",
    "post-cleanup": "trial04-cleanup"
  },
  "activation_replicas": {"backend": 1, "web": 1}
}
```

이 객체는 수집 요청의 `trial` 필드와 실행기 READ_ONLY 요청의 `trial` 필드에 넣는다.
수집 요청은 `run_id`, `target`, `plan_ref`, `trial` 네 필드다. `run_id`는 phase의 run_ids 항목,
stage는 위 표를 따른다. 다른 Target 필드·plan_ref·TTL·run_ids·replica 계획은 시험 전체에서 고정한다.
수집 CLI는 기존 `scripts/dr_delivery_phases.py`를 사용한다. active 수집에는
`--activation-profile pinned-replica-override`와 `--activation-replicas` 파일을 명시한다.
pre/cleanup에는 해당 override를 지정하지 않는다. 수집기는 GET/로컬 Git 읽기만 수행한다.

## 실행기에 연결하는 순서

1. 각 단계에서 새 RUN_ID로 수집하여 `labbit.dr.delivery-phase-report.v0.2-proposal` JSON을 만든다.
2. 동일 RUN의 `RUN_ID/inputs/delivery.json`에 그 **원본 바이트**를 생성 전용으로 보관한다.
   저장소의 bucket/prefix는 기존 실행기 설정을 사용하며 임의 URI를 따라 조회하지 않는다.
3. READ_ONLY 실행 요청에 기존 `run_id,target,plan_ref,max_age_seconds`와 `trial`,
   `delivery_input: {ref,sha256}`를 전달한다. ref는 설정된 저장소의 해당 RUN 입력 경로,
   sha256은 업로드한 바이트의 해시다. 필요하면 기존 `replica_policy`도 별도로 전달한다.
   새 Phase 경로에 legacy `delivery_plan`을 함께 넣으면 거부한다.
4. Begin은 `trials/TRIAL_ID/trial.json`을 생성 전용으로 고정한다. 계정/리전/DB/EKS/SourceDB/
   Git Revision·plan_ref·TTL·RUN 매핑·replica 계획이 다른 재사용은 거부한다.
   RUN manifest는 별도 실행 owner·stage·입력 해시를 고정한다.
5. DELIVERY_CONFIG는 Phase 입력의 schema·RUN/Target/Trial·profile·14개 check·9개 query·Git 4개
   해시·관측 시각을 확인한 뒤 정규화한 Evidence를 기존 `RUN/evidence/DELIVERY_CONFIG.json`에 보관한다.
6. Finalize는 기존 check/원본 Evidence 바이트·해시·TTL을 재검토하고, 입력과 trial anchor도 다시 읽는다.
   보고서 `phase_evidence`에는 trial, 원본 참조/해시, 관측·수집 시각, 재검토 상태와 네 미검증 항목을 남긴다.
   원본이 변경되면 FAIL, 사라지거나 조회 불가이면 NOT_VERIFIED로 닫는다. 이미 기록된 FAIL은 보존한다.

입력과 anchor 등록 후 RUN manifest 기록에 실패하면 앞서 예약한 객체는 남을 수 있다.
자동 삭제·계획 덮어쓰기는 하지 않는다. 같은 계획/owner로 재시도하며 계획을 바꾸려면 새 시험 ID와 새 RUN_ID를 사용한다.
각 phase는 별도 Step Functions 실행으로 시작할 수 있다. **세 실행의 순서와 이전 단계 완료 여부는 자동 승인하지 않는다.**
운영자가 수동 기동·정리 순서와 소유 리소스를 확인해야 한다. trial의 생성 전용 anchor는 그룹/계획 귀속을 보장하는
장치이며, 복구 실행 잠금·분산 fencing·외부 발행자 서명이 아니다.

## 판정 경계

- 메타데이터 10개 PASS여도 `REQUIRED_SETTINGS`, `RUNTIME_PROVENANCE`, `SERVICE_FUNCTIONS`,
  `SINGLE_WRITER`는 항상 NOT_VERIFIED다. 입력이 이 네 항목을 PASS로 바꾸면 형식 부적합으로 인수하지 않는다.
- 새 DELIVERY_CONFIG는 PASS로 승격하지 않는다. 확인된 metadata FAIL/해시 불일치는 FAIL, 나머지는 NOT_VERIFIED다.
  관측값 누락·미조회·미래 시각·TTL 만료는 미검증이며, 기존 FAIL 주장은 관측 불충분과 별도로 보존한다.
- `execution_gate=HOLD`, `recovery_authorized=false`, `cloud_verified=false`를 유지한다.
  S3 바이트 일치는 클라우드 원본의 진위·실제 기능·Single Writer·DR 승인 증명이 아니다.
- 입력은 선별된 메타데이터 판정 보고서다. Lambda가 실제 Kubernetes 원본을 다시 조회해 10개 판정을
  독립 재계산하는 구현은 아니다. Finalize의 `provider_provenance_verified`, `cleanup_ownership_verified`,
  `cross_phase_order_verified`는 false다.
- 과거 RUN03의 v0.1 보조 보고서는 자동 변환하거나 소급하여 통합 검증 완료로 표기하지 않는다.
  기존 legacy DELIVERY_CONFIG 경로는 기존 계약대로 동작한다.
- Slack outbox/전송 코드는 별도이며 알림 전송 성공은 위 판정을 바꾸지 않는다.

## 검증과 후속

`test_trial_phase_delivery.py`는 실제 로컬 Git fixture·FileStore/FakeS3·실제 handler와 ASL의
in-process interpreter·격리 ZIP 실행으로 연계 경계를 확인한다. 외부 AWS/Kubernetes/Slack은 호출하지 않는다.
실제 S3/KMS/Lambda/Step Functions 실행, 새 형식의 실환경 phase 수집 및 source provenance는 후속 시험 대상이다.
기존 RUN03 실측은 그 당시 source/범위의 역사 Evidence로 보존한다.

희철님과 연결할 경계는 새 Phase schema/필수 14개 항목·profile·공통 Trial 계획,
DELIVERY_CONFIG에 남는 NOT_VERIFIED/FAIL 및 Finalize.phase_evidence다. 기존 순수 판정기의
TARGET_IDENTITY/REPLICA 판정 코드는 이 변경으로 교체하지 않는다.

독립 QA 인수용 [정상·부정 입력/기대 결과 JSON](../inputs/dr-trial-handoff/README.md)은
고정 합성 시각의 정상3개·부정10개·순서 비교용1개의 실제 실행기 replay 결과를 제공한다.
관측 순서 역전의 series 인수 기대값은 별도 QA 자료이며 실행기의 순서 검증 구현은 아니다.
`python scripts/dr_trial_handoff_samples.py`로 네트워크 없이 고정 기대 결과와 비교한다.

## 1단계 최종 인수 — 2026-11-11 제한 시험 합의

사용자가 공유한 희철님 회신 기준으로 아래 범위를 합의했다. 상태는 **기준·범위 합의 및 구현/시험 정리,
최종 PR HEAD의 희철님 독립 QA·인수 대기**다. PR 반영이나 CI 성공을 최종 인수로 대신하지 않는다.

[제한 시험 Plan](../inputs/dr-stage1-limited-trial.plan.json)은 기존 정상 세 Phase fixture를 재생하는
**합성 오프라인 계획**이다. Lambda event나 실환경 실행 승인이 아니다. 별도 이름의 실제 Plan은 새 Trial/RUN,
정확한 Target·Revision·원본 ref/SHA를 고정하고 별도 승인 후 준비한다. 이 문서 작업에서 실제 조회/배포/전송은 하지 않는다.

| 정책 | 이번 제한 시험 기준 | 미충족 시 |
| --- | --- | --- |
| ReplicaLag | 0 이상 15초 이하 | 신선하고 대상/지표가 일치한 값의 15초 초과는 시험 정책 FAIL. 실제 복제 장애·데이터 손실 확정이 아님 |
| 복제 지표 TTL | 지표 자체 관측 시각부터 180초까지 포함 | 181초·누락·음수·미래 시각·조회 실패는 NOT_VERIFIED. 유휴로 추정해 0으로 보정하지 않음 |
| 공통 TTL | 점검 관측 시각부터 300초까지 포함 | 301초부터 NOT_VERIFIED. Finalize에서도 재검토하며 지표 TTL을 연장하지 않음 |
| 기존 FAIL | 이미 확인된 FAIL은 보존 | 다른 조회 실패·만료 때문에 NOT_VERIFIED로 덮어쓰지 않음 |

세 숫자는 **제한 시험용 후보 정책**이며 운영 SLA·정식 RPO·복구 허가 기준이 아니다.
정책을 지정하지 않은 실조회 경로는 기존처럼 NOT_VERIFIED다. 일반 실행기의 정책 입력값을 15/180/300으로
하드코딩하거나 모든 사용자에게 운영 기본값으로 적용하지 않는다.
RUN manifest는 자기 replica_policy를 고정하지만 현재 공통 trial anchor는 replica_policy를 포함하지 않는다.
이번 Plan/오프라인 시험은 세 요청의 15/180/300 일치를 확인한다. 실행기가 Trial 전체 복제 정책 변경을 자동 차단한다고
주장하지 않으며 실제 회차에서는 세 입력을 사전 대조해야 한다. 자동 강제는 별도 계약·호환성 검토 사항이다.

`test_stage1_acceptance.py`는 실제 workflow/Adapter/판정/Finalize와 기존 합성 원본을 사용해 다음을 검증한다.

- 공통 TTL이 유효한 동안 복제 지표가 179/180초에는 유효하고 181초에는 NOT_VERIFIED로 재판정되는지.
- 공통 TTL 299/300/301초 경계, lag 14.999/15/15.001초 경계, 지표 누락/음수/미래/오래됨/조회 실패.
- 최초 FAIL이 지표·공통 TTL 만료 후에도 보존되는지, 모든 경로에서 네 미검증 항목·HOLD가 유지되는지.
- Plan의 세 Phase/RUN/Target/profile/정책이 기존 입력·기대 JSON과 일치하고, 참고 자료가 현재 보고서에 들어가지 않는지.

기동 전·정리 후는 prepared/git-source, 기동 후는 active/pinned-replica-override다. 각 Phase는 독립 RUN이다.
순서는 수동 절차와 독립 QA로 확인하며 이번에 자동 순서 강제 기능을 추가하지 않는다.

### 참고 Evidence와 현재 판정의 분리

[기존 기동 시험 01 참고 manifest](../evidence/2026-11-11-LBT-60-stage1-reference/manifest.json)는
`osaka-app-trial-20261111-01`의 02:08 UTC대 owner chain/digest 관측 요약·Backend CSI mounted 기록과
localhost port-forward Health 기록의 기존 바이트 사본 두 개를 연결한다. Secret 원문은 포함하지 않는다.
bool/UID 중심의 기존 관측 기록이지 raw provider 응답이나 이번 독립 재계산·재측정 결과가 아니다.
CSI mounted만으로 필수 설정 전체·앱 DB pool 반영을 입증하지 않으며 내부 Health200도 업무 E2E 증거가 아니다.

별도 [RUN03 manifest](../evidence/2026-11-11-LBT-60-delivery-phase-live/manifest.json)는
`osaka-phase-live-20261111-03`의 02:33~02:35 UTC대 v0.1 기동 전·후·정리 기록이다.
두 회차를 합치거나 새 세 RUN의 실제 v0.2 결과로 소급 변환하지 않는다. 참고 사본은 실행기 입력으로 주입하지 않는다.
두 기록 모두 SHA는 바이트 식별만 지원하며 원본 발행자/서명·S3/KMS 보관 불변성을 인증하지 않는다.
공통 판정의 REQUIRED_SETTINGS/RUNTIME_PROVENANCE/SERVICE_FUNCTIONS/SINGLE_WRITER는 NOT_VERIFIED로 유지한다.

### 1단계 완료 및 후속 인수

| 항목 | 1단계 인수 범위 |
| --- | --- |
| 판정·Evidence 연결 | 세 점검 → Evidence → DELIVERY_CONFIG → Finalize, RUN/Target/Plan·SHA·UTC/TTL 재검토 |
| 경계·부정 시험 | 합의한 정책 경계와 누락/변조/만료/불일치의 기대 결과, FAIL 보존·HOLD 확인 |
| 기존 실측 | 시험01·RUN03을 출처·회차가 분리된 참고 링크로 연결. 공통 PASS 합산 없음 |
| 작성자 확인 | 실행기·Adapter·계획 입력·Evidence 연결 및 팀 자동 테스트 |
| 희철님 최종 확인 | 정확한 최종 PR HEAD로 판정 기준·독립 QA·기대 결과 비교 후 인수 여부 판단 |

실제 Step Functions/Lambda/S3/KMS 배포·최소권한·오류/timeout/부분 실패·보관·Slack 수신 시험은 **2단계**다.
감지·승인·Fencing/승격/앱/DNS 실행은 3단계, 기능·Single Writer·공식 RTO/RPO·Failback/재보호는 4단계다.
현재 단계 마감 자료를 갖춰도 최종 인수 전 1단계 전체 완료로 기록하지 않는다.
