# DR Trial v0.2 독립 QA용 합성 입출력

시작 파일은 [manifest.json](manifest.json)이다. **실제 AWS·Argo·Pod·S3·Lambda·Step Functions·Slack 실행 결과가 아니다.**
팀 실행기 기준 commit은 `83bb52eda86ed02c032fd733d09100ef66fd3526`이며 그 런타임을 변경하지 않고 샘플을 추가했다.
공통 계약·운영 정책 확정이나 DR 승인 자료가 아니다. 계정000000000000·synthetic 리소스·저장소 URI·고정 시각·TTL/lag 정책은 모두 합성 값이다.

## 구성과 실행

- 정상3쌍: `normal-pre`, `normal-active`, `normal-cleanup`.
- 부정10쌍: RUN 중복, Target 불일치, 입력 Ref/해시 불일치, 저장 Claim Ref/해시 변조,
  관측값 만료/미래 시각, metadata FAIL, 필수 안전 점검의 잘못된 PASS.
- `qa-active-before-pre` 1쌍: 단일 RUN 자체는 정상 입력이지만 active 관측이 pre보다 이른 별도 가정.
- `qa-order-reversed` 1쌍: 위 가정과 정상 pre/cleanup을 조합한 **독립 QA 기대사항**.
  팀 실행기가 Phase 순서를 강제하거나 희철님 개인 검사기를 실행했다는 뜻이 아니다.

총 **실행기 재현14쌍 + 독립 QA 순서 기대1쌍**이다. 각 `*.input.json`에 대응하는 `*.expected.json`을 비교한다.
Python·테스트 의존성 설치는 저장소 CI/실행기 runbook을 따른다. 샘플 검증 자체에는 AWS 인증·SDK client·GitOps 저장소가 필요 없다.

```sh
python scripts/dr_trial_handoff_samples.py
python -m unittest discover -s scripts/tests -p test_dr_trial_handoff_samples.py -v
```

검증기는 기대 결과를 덮어쓰거나 갱신하지 않는다. 고정 시각으로 replay하므로 실제 현재 시각으로 실행하여 TTL을 완화하지 않는다.
정상과 부정은 **서로 독립된 대안 시나리오**다. 같은 RUN의 여러 변형을 하나의 실제 실행 이력으로 합치지 않는다.
정상3개는 공통 계획/anchor와 서로 다른 RUN으로 연결된다. 역사 RUN03은 변환하거나 포함하지 않았다.

## 입력 JSON을 읽는 방법

`*.input.json`은 **fixture 포장 형식이며 Lambda event가 아니다.**

| 필드 | 의미 |
| --- | --- |
| `request` | 실제 `workflow.begin()`/Step Functions에 전달할 READ_ONLY 요청 형태. 샘플은 업로드/실행하지 않음 |
| `phase_report` | 실제 v0.2 Phase 보고서 형식. 선언된 고정 Git의 로컬 fixture·Fake Kubernetes 관측으로 만든 합성 메타데이터 |
| `identity_observation`, `replica_observation` | 해당 RUN/Target의 합성 조회 결과. 실행기 collector 입력으로 주입하며 실제 클라우드를 호출하지 않음 |
| `reviewed_at_utc` | Begin·Check·Finalize에 사용하는 고정 UTC 시각 |
| `after_check` | `none`, `claim_ref`, `claim_hash`. 후자의 두 개는 Check 저장 후 bytes를 고의로 손상시키는 **메모리 시험 전용** 동작 |

입력의 `phase_report`를 `dr_precheck.contract.encoded()`로 직렬화한 바이트가
`RUN/inputs/delivery.json`의 원본이다. **fixture 포장 파일 전체의 SHA와 혼동하지 않는다.**
직렬화는 UTF-8·키 정렬·indent2·LF·끝 LF이며 manifest에 명시했다.
부정 `negative-input-hash`는 이 바이트와 request의 해시가 의도적으로 다르다.
S3 URI는 인메모리 store의 라벨일 뿐 실제 bucket 존재나 접근을 주장하지 않는다.

## 기대 결과 JSON을 읽는 방법

| 필드 | 의미 |
| --- | --- |
| `begin` | ACCEPTED 또는 실제 실행기 예외 타입/안전 reason의 REJECTED. 거부 시 Finalize report를 꾸며내지 않음 |
| `delivery_claim` | Check 직후 결과. 저장소 변조 시험 전 Claim |
| `stored_delivery_claim` | Finalize가 읽는 Claim. Ref/해시 변조 사례에서 위 값과 의도적으로 다름 |
| `finalize` | 실제 Finalize의 report·report_ref·report_sha256. UUID는 합성 재현을 위해 32자리0으로 고정 |
| `artifacts` | 실제 메모리 store의 manifest/check/evidence/input/trial/report body와 각각의 Ref/SHA256. 알림 객체는 제외 |

각 artifact의 **원본 바이트는 body를 위 encoded 형식으로 직렬화한 것**이다.
Ref·SHA를 결과 Claim 자체에서 기대값으로 복사하지 말고, 별도 manifest의 trial_plan과 실제 원본 바이트를 함께 확인한다.
artifact SHA 일치는 실제 AWS 원본 발행자·S3/KMS·서명·보관 불변성을 증명하지 않는다.

정상 샘플도 TARGET_IDENTITY/OSAKA_REPLICA_METADATA 합성 판정만 PASS다.
DELIVERY_CONFIG는 NOT_VERIFIED이며 Finalize 전체 HOLD/recovery_authorized=false/cloud_verified=false다.
`evidence_review=LOCAL_BYTES_MATCH_CLAIMS_ONLY`가 나와도 Claim/복구 승인 PASS로 바꾸지 않는다.
필수4개는 REQUIRED_SETTINGS/RUNTIME_PROVENANCE/SERVICE_FUNCTIONS/SINGLE_WRITER 모두 미검증이다.
원본 부정 입력에 SINGLE_WRITER=PASS가 있어도 인수된 Evidence snapshot에는 신뢰하지 않고 Finalize의 필수4개를 NV로 유지한다.

## 사례별 확인 지점

| 사례 | 현재 팀 코드의 기대 결과 |
| --- | --- |
| RUN 중복 | Begin REJECTED / INVALID_TRIAL_REQUEST, RUN manifest 없음. 미리 보관한 입력 artifact는 남음 |
| 입력 Ref 불일치 | Begin REJECTED / INVALID_DELIVERY_PLAN_OR_INPUT |
| Phase Target 불일치·필수 안전 PASS 주입 | DELIVERY_CONFIG NOT_VERIFIED / PHASE_INPUT_CONTEXT_OR_FORMAT_INVALID |
| 입력 해시 불일치 | DELIVERY_CONFIG FAIL / PHASE_INPUT_HASH_MISMATCH |
| 저장 Claim Ref 변조 | Finalize Evidence RUN binding 미검증 / EVIDENCE_RUN_BINDING_MISMATCH |
| 저장 Claim 해시 변조 | Finalize DELIVERY_CONFIG FAIL / EVIDENCE_HASH_MISMATCH |
| 만료·미래 관측 | DELIVERY_CONFIG NOT_VERIFIED / PHASE_OBSERVATION_NOT_FRESH_OR_INCOMPLETE |
| metadata FAIL | DELIVERY_CONFIG FAIL / PHASE_METADATA_FAILURE_RECORDED, HOLD 유지 |
| 관측 순서 역전 | 단일 RUN은 HOLD지만 `cross_phase_order_verified=false`다. 별도 QA가 series 수용을 HOLD할 기대사항이며 팀 runtime reason code가 아님 |

희철님 QA 연결 시 `trial`, phase명3개, `Finalize.phase_evidence`, 원본 바이트/Ref/SHA, 필수4NV와
provider/cleanup/order 미검증 플래그를 기준으로 비교한다. 개인 QA API·reason code는 이 fixture 포장 형식과 자동으로 동일해지지 않는다.
