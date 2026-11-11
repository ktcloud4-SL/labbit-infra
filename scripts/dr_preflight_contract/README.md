# DR 사전점검 판정기 — 실행기 연결용 인계

2026-11-10 / LBT-60 / 팀 검토용 Draft. Python 3.10+ 표준 라이브러리만 사용합니다.
개인 저장소 접근 없이 이 폴더에서 코드·테스트·호출 예제·기대 출력을 확인할 수 있습니다.

## 바로 실행

저장소 루트에서:

```bash
cd scripts/dr_preflight_contract
python3 -m unittest discover -s . -p 'test_*.py' -v
python3 offline_runner.py --input examples/prepared.input.json --now-utc 2026-11-10T05:05:00Z --max-age-seconds 300
python3 verify_examples.py
```

예제의 시각·계정·리소스·SHA·TTL·Lag 기준은 모두 합성 시험값입니다. 재현 시 위 고정 시각을 사용하며 운영 기준으로 채택하지 않습니다. 기존 합성 테스트 138개와 입출력 예제 4쌍을 별도로 확인합니다.

## 함수 호출

이 폴더를 작업 디렉터리 또는 Python import path로 둡니다. Lambda 패키징 시 이 폴더의 Python 모듈을 import 가능하게 배치해야 합니다. 실행기 이벤트 전체를 그대로 전달하지 말고 명시된 입력으로 매핑합니다.

```python
from pathlib import Path
from offline_runner import load_input, evaluate

payload = load_input(Path('examples/prepared.input.json'))
result = evaluate(payload, now_utc='2026-11-10T05:05:00Z', max_age_seconds=300)
assert result['execution_gate'] == 'HOLD'
assert result['dr_approved'] is False
```

`load_input()`은 파일 크기(1 MiB), UTF-8/JSON, 중복 키, NaN/Infinity 및 최상위 키 집합을 검사합니다. `evaluate()`는 Python dict를 받으므로 파일 파서 검증을 자동 수행하지 않습니다. 실제 실행기의 이벤트 검증·예외 처리·원본 인증은 별도로 연결해야 합니다. 현재 코드에는 배포용 Lambda handler나 AWS SDK 호출이 없습니다.

| 모듈 / 함수 | 입력 | 반환 |
| --- | --- | --- |
| read_only_verdict.judge_target_identity(plan, observations) | identity_plan, observations.identity | TARGET_IDENTITY 단일 판정 |
| replica_verdict.judge_osaka_replica(plan, observations, now_utc=...) | replica_plan, observations.replica | OSAKA_REPLICA_METADATA 단일 판정 |
| delivery_verdict.judge_osaka_delivery(plan, observations) | delivery_plan, observations.delivery | DELIVERY_CONFIG 단일 판정 |
| assemble_preflight.assemble_preflight(**payload, now_utc=...) | 아래 7개 최상위 필드 | run_id / canonical target / checks |
| preflight_contract.review(record, now_utc=..., max_age_seconds=...) | assemble 결과 | check_results / contract_review / execution_gate |
| offline_runner.evaluate(payload, now_utc=..., max_age_seconds=...) | 원본 입력 dict | assemble 후 review를 호출한 요약 |
| evidence_bundle.inspect_evidence_bundle(record, evidence_bytes, now_utc=..., max_age_seconds=...) | assemble 결과, check_id→bytes | 별도 Evidence 바이트 비교 결과 |

## 입력의 세 계층

1. **판정기 입력**: `run_id`, `identity_plan`, `replica_plan`, `delivery_plan`, `observations`, `observed_at_utc`, `evidence` — 최상위 7개 필드입니다. 마지막 두 필드는 Check ID를 키로 갖습니다. 완전한 JSON은 [prepared.input.json](examples/prepared.input.json)에 있습니다.
2. **공통 Check 기록**: assemble의 `run_id / target / checks` 형태입니다. Confluence 11장의 최소 Wire 예시는 이 계층이므로 evaluate에 직접 넣지 않습니다.
3. **실행기용 요약**: `schema_version / check_results / contract_review / execution_gate` 및 안전 플래그. 완전한 결과는 [prepared.expected.json](examples/prepared.expected.json)에 있습니다.

Canonical target은 account_id, region, db_instance_id, eks_cluster_name, source_db_arn, gitops_revision, stage 7개입니다. RUN과 Target 불일치는 PASS로 처리하지 않습니다. 이미 확인된 다른 Check의 FAIL은 보존합니다.

| observations 키 | 조회 함수가 제공할 형태 |
| --- | --- |
| identity | sts(Account/Arn), rds(DBInstances 1개), eks(cluster.name/arn) |
| replica | rds(DBInstances 1개), replica_lag(metric_name/namespace/db_instance_identifier/unit/timestamp_utc/value) |
| delivery | gitops.revision, apps.backend 및 apps.web의 정규화 상태 |

`delivery`와 `replica_lag`는 원시 Kubernetes/CloudWatch 응답을 그대로 쓰는 구조가 아닙니다. 실행기에서 예제 필드로 매핑해야 합니다. `prepared`와 `active` 조건은 구분하며 active 상세 입력은 `test_delivery_verdict.py`의 `active_plan()`/`active_observations()`를 참고합니다.

## 입출력 샘플 4쌍

| 사례 | 입력 | 기대 출력 | 핵심 결과 |
| --- | --- | --- | --- |
| 합성 prepared 정상 | [input](examples/prepared.input.json) | [expected](examples/prepared.expected.json) | 3개 PASS, 주장 검토 완료, 실행 HOLD |
| Replica 원본 불일치 | [input](examples/source_mismatch.input.json) | [expected](examples/source_mismatch.expected.json) | Replica FAIL, 계약 HOLD |
| identity 조회 결과 없음 | [input](examples/identity_unavailable.input.json) | [expected](examples/identity_unavailable.expected.json) | Identity NOT_VERIFIED, 계약 HOLD |
| Delivery 증거 참조 없음 | [input](examples/evidence_missing.input.json) | [expected](examples/evidence_missing.expected.json) | Delivery NOT_VERIFIED, 계약 HOLD |

조회 실패 예제는 STS 결과를 누락시킨 입력입니다. 실제 timeout 예외를 Lambda에서 발생시킨 시험은 아닙니다. 조회 오류 원문·토큰을 입력/로그에 복사하지 않고 조회 성공 데이터와 구분하는 연결 정책이 필요합니다.

## 실행기가 구분해야 하는 결과

- CLI 종료코드 **0은 판정 처리 성공**이며, Check FAIL/NOT_VERIFIED 또는 계약 HOLD일 때도 0입니다. 잘못된 입력은 안전한 오류 JSON과 종료코드 2를 반환합니다.
- Check PASS는 제공된 필드의 일치만 의미합니다. CLAIMS_COMPLETE_FOR_HUMAN_REVIEW도 운영 GO가 아닙니다.
- 이 버전은 항상 `execution_gate=HOLD`, `dr_approved=false`, `live_cloud_state_verified=false`입니다. Task Success/HTTP 200/exit 0을 Fencing·DB 승격·DNS 변경 승인으로 사용하지 않습니다.
- evaluate/review는 Evidence 참조·SHA 형식을 검사합니다. 실제 전달된 바이트 비교는 별도의 inspect_evidence_bundle()입니다. 둘 다 원본 저장소 진위·서명·RUN 귀속을 인증하지 않습니다.
- 단일 판정의 reason_code는 공통 검토 결과에서 probe_reason_code로 보존됩니다. 공통 reason_code는 시각·누락·형식·RUN 위반 등 계약 검사 이유입니다.

## 출처·이관 범위·남은 연결

원본: `wkfkeha784-pixel/KT-cloud-study` PR #24, commit `fd9532a3b082233f115c94e0d1bb83cf3c1231af`, `프로젝트 3차/02_Labbit_Virtual_Lab/03_도구/DR_Preflight_Contract_v0.1`.
기존 Python 코드 8개·테스트 8개·sample JSON 1개는 원본과 동일한 내용으로 이관했습니다. README는 팀 실행기 연결 중심으로 다시 작성했으며, 예제 4쌍과 재현 검사기를 추가했습니다.

관련: [공통 계약](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179), [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60).

실제 AWS/RDS/Argo 읽기 응답, Evidence 저장/인증, Step Functions HOLD 분기, Lambda 패키징과 이벤트 스키마는 아직 통합 검증하지 않았습니다. 확인한 Infra main/브랜치와 팀 코드 검색에서는 서빈님의 새 실행기 코드를 찾지 못했습니다. 실행기 브랜치·PR과 비민감 응답 샘플을 받으면 매핑을 확인할 수 있습니다. schema_version, plan_ref, policy_version, collected/expires 시각 확장도 공통 계약과 함께 합의해야 합니다.
