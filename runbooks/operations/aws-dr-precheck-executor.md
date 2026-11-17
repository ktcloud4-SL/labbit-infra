# DR 사전점검 — Lambda 작업 함수와 Step Functions

기준: [희철님 계약 문서 60850179 v9](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179)
§11~15, [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749),
[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60).

**TARGET_IDENTITY와 OSAKA_REPLICA_METADATA의 읽기 조회 → 희철님 판정 → 공통 결과·Evidence → 최종 HOLD를 연결했다.**
사용자 제공 ZIP에서 판정 코드를 인수했다. [출처와 변경 내역](../../scripts/dr_preflight_contract/HANDOFF.md)을 참고한다.
기본 `SIMULATION`은 계속 합성 시험 전용이고, 명시적 `READ_ONLY`에서만 실제 조회 함수를 호출한다.
복제 조회는 명시적 `replica_policy`가 있어야 호출한다. 없으면 NOT_VERIFIED다.
DELIVERY_CONFIG는 같은 RUN의 보관 입력 → Adapter → 희철님 판정 → Evidence에 연결했다.
Lambda가 Argo/Kubernetes를 직접 조회하지는 않는다. 별도 기대 계획과 해시로 고정한 입력이 없으면 NOT_VERIFIED다.
신규 [공통 Trial·단계별 RUN 연계](aws-dr-trial-phases.md)는 phase별 v0.2 입력을 별도 Adapter로
연결한다. 같은 Trial의 prepared/active/prepared는 서로 다른 RUN이며, 네 필수 항목 NOT_VERIFIED와 HOLD를 유지한다.
`contract.py`는 실행기 측 Wire 검사, 희철님의 `judge_target_identity`는 리소스 조건 판정이다.
초기 오프라인 시험에서는 실제 AWS API·S3·Lambda·Step Functions를 호출/배포하지 않았다.
후속 실조회 범위는 아래 '현재 검증 경계'와 11월 11일 기록을 따른다.

## 구조와 실행 흐름

```text
Step Functions Standard                   Lambda Handler
  BeginRun ----------------------------> begin_handler
    요청/Target/실행 소유권 고정, S3 manifest에 HOLD 기록
  TargetIdentity ----------------------> check_handler(TARGET_IDENTITY)
  OsakaReplicaMetadata ----------------> check_handler(OSAKA_REPLICA_METADATA)
  DeliveryConfig ----------------------> check_handler(DELIVERY_CONFIG)
    READ_ONLY TARGET_IDENTITY: STS/RDS/EKS 조회 → Adapter → 희철님 판정
    READ_ONLY OSAKA_REPLICA_METADATA: STS/RDS/CloudWatch → 판정 → Evidence
    READ_ONLY DELIVERY_CONFIG: RUN별 보관 입력 → Adapter → 판정 → Evidence
    SIMULATION 각 점검: 합성 Probe
    결과/허용 필드만 남긴 관측 원본 → S3 생성·재조회
  FinalizeRun -------------------------> finalize_handler
    동일 RUN/Target·시각·Evidence 바이트/해시 재검증, 보고서 저장
    ├─ READY_FOR_HUMAN_REVIEW → 사람이 검토
    └─ HOLD → 미충족/미검증 사유 확인
  예상 밖 Task 오류 ------------------> hold_handler
```

모든 경우 `execution_gate=HOLD`, `recovery_authorized=false`, `cloud_verified=false`다.
`READY_FOR_HUMAN_REVIEW`도 실제 DR 승인/안전 PASS가 아니다. 세 점검이 모두 PASS인 합성 READ_ONLY 시험에서도 최종 HOLD를 유지한다.
`LOCAL_BYTES_MATCH_CLAIMS_ONLY`도 원본 진위·서명·실제 클라우드 조회를 증명하지 않는다.
이전 골격의 `PRECHECK_COMPLETE`는 이 구분으로 교체했다.

Lambda마다 실행 환경이 달라도 S3에 기록한 RUN을 다시 읽는다.
`/tmp`, 전역 dict, Lambda warm container에 상태를 보관하지 않는다.
반복문으로 전체 순서를 관리하는 코드는 로컬 시험 드라이버에만 있다.

## 파일과 연결 책임

| 파일 | 책임 |
| --- | --- |
| `aws/lambda/dr_precheck/handlers.py` | 실제 Lambda Handler 네 개, 입력 크기 제한·예외 원문 비노출 |
| `workflow.py` | 실행 예약, 단일 점검, Evidence 기록/재조회, 최종 검토·HOLD |
| `contract.py` | 공통 Target·RUN·세 점검·UTC/TTL·Evidence 형식 검사, 안전한 사유 코드 |
| `storage.py` | S3 생성 전용 저장/재조회, 로컬 시험용 FileStore |
| `target_identity.py` | STS·RDS·EKS 읽기 전용 관측값과 안전한 조회 오류. 판정 전 입력 |
| `identity_adapter.py` | 조회 문맥·허용 필드·시각 검사, 희철님 판정 입력 매핑, 공통 7필드 결과 생성·최종 재판정 |
| `replica_metadata.py` | 오사카 RDS/CloudWatch 조회·정책/문맥 검사, 순수 Replica 판정과 원본 재검토 |
| `scripts/dr_delivery_inputs.py` | 고정 GitOps commit + 선택적 kubectl GET 입력 준비, 런타임 조회와 분리 |
| `delivery_adapter.py` | RUN별 입력 해시·기대 계획·조회 문맥/시각 검사, Delivery 판정·Evidence·최종 재검토 |
| `scripts/dr_preflight_contract/read_only_verdict.py` | 인수한 순수 TARGET_IDENTITY 업무 조건 판정 |
| `runbooks/automation/dr-precheck.asl.json` | 순서·timeout·예외 분기. Worker ARN 치환 필요 |
| `scripts/dr_precheck_executor.py` | 같은 Lambda 작업 코드를 호출하는 로컬 시험 드라이버 |
| `scripts/package_dr_precheck.py` | 배포 ZIP 생성만 수행. 업로드/배포 API 호출 없음 |

연결 위치는 `workflow.check_and_record`의 READ_ONLY/TARGET_IDENTITY 분기다.
Adapter가 관측값의 RUN/Plan/Target·조회 operation/리전/인자를 확인하고, STS/RDS/EKS 응답 형태로 매핑해
`judge_target_identity`를 호출한다. 판정 함수에는 식별용 4필드만 전달하고 공통 결과에는 manifest의 7필드를 보존한다.
4필드 Target을 만드는 기존 인계 helper나 오프라인 종합 reviewer를 배포 경로에 사용하지 않는다.
확인된 불일치는 다른 조회 실패·메타데이터 부족이 있어도 FAIL로 유지한다. 나머지 조회 불가·시각 미검증은 NOT_VERIFIED다.
허용 필드만 남긴 관측 원본을 저장하고, Finalize에서 원본 해시뿐 아니라 판정과 TTL을 다시 확인한다.
최초 PASS도 Finalize 시점에 만료되면 NOT_VERIFIED다. 세 API 중 가장 오래된 유효 응답 시각을 공통 observed_at으로 쓴다.
이 검사는 저장 바이트의 문맥·정합성 검사이며 AWS 서명/Seal·운영 계획 승인·Single Writer 입증은 아니다.

## 문서 형식과의 대응

[정확한 §11 입력 예시](../inputs/dr-precheck-wire.example.json)는 문서 v8에서 그대로 추출했다.
아래는 공통 Target 구조 발췌이며, 세 Check가 포함된 완전한 입력은 위 파일을 사용한다.

```json
{
  "run_id": "synthetic-contract-01",
  "target": {
    "account_id": "000000000000",
    "region": "ap-northeast-3",
    "db_instance_id": "synthetic-osaka-replica",
    "eks_cluster_name": "synthetic-osaka-eks",
    "source_db_arn": "arn:aws:rds:ap-northeast-2:000000000000:db:synthetic-seoul-source",
    "gitops_revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "stage": "prepared"
  },
  "checks": []
}
```

모든 Check의 target은 위 Target과 동일하다. `evidence`는 `{ref, sha256}` 중첩 객체다.
`reason_code`는 계약 검사 사유, `probe_reason_code`는 제한된 대문자/숫자/밑줄의 Probe 사유다.
확인된 FAIL은 RUN/Target 충돌이나 다른 증거 누락 때문에 NOT_VERIFIED로 덮어쓰지 않는다.
Evidence 해시 불일치는 FAIL, 원본 조회 불가는 NOT_VERIFIED로 구분한다.

§3/§11.2의 추가 필드는 삭제하지 않고 실행 manifest/report의 `extensions`에
`schema_version`, `plan_ref`, `policy_version`을 보존했다. 기록 시각 `collected_at_utc`는 Check 기록에 있다.
운영 정책 확정 전이므로 만료 시각을 운영 계약처럼 만들지 않고 명시적 `max_age_seconds`로 검사한다.
TTL이 없으면 NOT_VERIFIED다. 샘플 300초·코드 상한·합성 source 값은 운영 합의가 아니다.

## 로컬 실행·Lambda 패키징

Python 3.12를 사용한다. 합성 실행기에는 표준 라이브러리만 필요하며 로컬 EKS/DB나 AWS 로그인은 불필요하다.
전체 시험 전 테스트 의존성과 `.local/lambda-sdk`를 준비한다. [배포 준비 문서](../../aws/terraform/environments/osaka/dr-precheck/README.md)의 명령을 따른다.
로컬 드라이버는 **Lambda에서 사용할 같은 작업 코드**를 시험한다.

```sh
python scripts/dr_precheck_executor.py
python scripts/dr_precheck_executor.py --scenario all-pass
python scripts/dr_precheck_executor.py --scenario fail
python scripts/dr_precheck_executor.py --scenario timeout
python scripts/dr_precheck_executor.py --scenario permission-denied
python -m unittest discover -s scripts/tests -p test_dr_precheck_executor.py -v
python scripts/package_dr_precheck.py
```

Windows에서 `python` App Alias만 있다면 설치한 Python의 실제 경로나 `py -3`으로 실행한다.
결과는 ignored `.local/dr-executor/<RUN_ID>/` 아래 manifest/checks/evidence/reports에 저장된다.
CLI exit0도 복구 승인이 아니라 합성 검토 준비를 뜻한다. 미통과 exit1, 입력/저장 오류 exit2다.
고정 RUN_ID로 새 CLI 실행을 요청하면 충돌로 거절한다. 기본값은 매번 새 UUID다.

ZIP 기본 위치는 `.local/dr-precheck-lambda.zip`이다. 이미 있으면 덮어쓰지 않는다.
새 파일이 필요하면 `--output .local/dr-precheck-lambda-r2.zip`처럼 지정한다.
코드 ZIP은 `dr_precheck/` 10개 모듈과 `dr_preflight_contract/` 4개 모듈을 넣는다.
배포 ZIP은 여기에 `--sdk-dir .local/lambda-sdk`로 고정 SDK와 순수 Python 의존성을 포함한다.
오프라인 CLI·다른 판정기·테스트·fixture·인증정보는 넣지 않는다.
압축 ZIP 자체를 별도 프로세스에서 import하고 Handler를 호출하는 회귀 테스트가 있다.

## Lambda 실행 시 필요한 설정 — 이번에 배포하지 않음

네 Lambda에 같은 ZIP을 사용하고 다음 Handler를 각각 지정한다.

| ASL ARN 자리 | Python Handler |
| --- | --- |
| `${BeginRunArn}` | `dr_precheck.handlers.begin_handler` |
| `${CheckAndRecordArn}` | `dr_precheck.handlers.check_handler` |
| `${FinalizeRunArn}` | `dr_precheck.handlers.finalize_handler` |
| `${RecordHoldArn}` | `dr_precheck.handlers.hold_handler` |

환경 변수 `DR_EVIDENCE_BUCKET`, `DR_EVIDENCE_PREFIX`를 승인된 버킷/전용 prefix로 지정한다.
미설정이면 오류로 종료하며 로컬 디스크로 대체하지 않는다. S3 bucket/prefix 생성은 자동으로 하지 않는다.
S3 연결은 Lambda 런타임의 Boto3/Botocore를 지연 import한다.
배포 구성은 고정 SDK를 포함한 ZIP과 해시 sidecar가 일치해야 허용한다. SDK 없는 ZIP은 로컬 시험 전용이다.
권장 시험 런타임은 로컬 시험과 같은 Python 3.12다. AWS 런타임에서의 실제 실행은 아직 미검증이다.

Step Functions에는 해당 네 Lambda의 `lambda:InvokeFunction`, Lambda에는 전용 prefix의
`s3:GetObject`·`s3:PutObject`가 필요하다. 로깅 및 선택한 KMS 설정의 권한은 별도 구성한다.
READ_ONLY Check Lambda에는 대상 RDS DescribeDBInstances·EKS DescribeCluster·CloudWatch GetMetricStatistics와 Osaka endpoint 접근도 필요하다.
리소스 승격/삭제/DNS/SSM/OpenStack 변경 권한은 사용하지 않는다.
S3 쓰기는 `IfNoneMatch="*"`로 기존 객체를 덮어쓰지 않으며 같은 바이트의 재전달만 허용한다.
삭제 마커/관리자 삭제 이후 재사용까지 막는 WORM/Seal/서명 보장은 없으므로 bucket 정책·보존은 별도 설계한다.
S3 Read timeout 10초/connect 5초, SDK 자동 재시도 없음. ASL Task timeout은 임시값이며
실제 SDK 다중 호출 시간·Lambda timeout·늦은 응답에 대한 운영 시험 후 조정해야 한다.
TARGET_IDENTITY ASL timeout은 180초다. 연결 시험 시 Check Lambda timeout은 150초를 출발점으로 검토한다.
이는 SDK·S3 호출 시간을 고려한 미배포 시험값이며 RTO 목표나 엄격한 전체 API 제한시간 보장은 아니다.

Step Functions 시작 입력은 아래와 같다. 개인 Token이나 원시 Provider 응답을 입력하지 않는다.
Step Functions 실행 이력에도 입력이 남을 수 있으므로 전달할 필드는 비민감 메타데이터로 한정한다.

```json
{
  "run_id": "synthetic-run-01",
  "plan_ref": "synthetic-plan-r1",
  "max_age_seconds": 300,
  "scenario": "not-verified",
  "target": {
    "account_id": "000000000000", "region": "ap-northeast-3",
    "db_instance_id": "synthetic-osaka-replica", "eks_cluster_name": "synthetic-osaka-eks",
    "source_db_arn": "arn:aws:rds:ap-northeast-2:000000000000:db:synthetic-seoul-source",
    "gitops_revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "stage": "prepared"
  }
}
```

실제 조회를 연결한 시작 입력은 [READ_ONLY 예시](../inputs/dr-precheck-read-only.example.json)를 따른다.
예시 자체는 가상값이다. 승인된 실제 계획으로 교체하고 새 RUN_ID를 사용한다.
`mode="READ_ONLY"`, `plan_ref`, 양수 `max_age_seconds`가 필요하며 `scenario`는 허용하지 않는다.
TTL 300초는 시험 예시이며 팀 운영 기준으로 확정한 값이 아니다. mode 생략 시 SIMULATION이다.

BeginRun은 `$$.Execution.Id`의 해시와 Plan을 변경하지 않는 manifest에 연결한다.
같은 실행의 begin 재전달은 같은 handle을 반환하고, 다른 실행이나 변경된 Plan의 RUN_ID 재사용은 거절한다.
이는 문자열/저장 내용의 결속이며 호출자 인증이나 승인된 Plan의 증명이 아니다. IAM 경계는 별도로 필요하다.
각 작업은 저장된 manifest의 Target을 사용한다. 다른 소유권 handle은 거부한다.
단일 Check 재전달은 기존 기록을 반환하지만 최종 검토에서 시각·원본을 다시 확인한다.
원본만 저장되고 Check 기록이 실패한 경우 재전달이 원본을 덮어쓰지 않고 충돌/HOLD로 끝날 수 있다.
자동 복구·resume·강제 재조회는 아직 없으며 운영자가 증거를 확인한 뒤 새 RUN_ID로 다시 시험한다.
보고서는 호출마다 새 경로에 저장하며 과거 보고서의 PASS를 최신 결과로 반환하지 않는다.

ASL의 Succeed는 작업 흐름 종료일 뿐 DR 성공이 아니다. BeginRun 실패는 타 실행의 기록을
수정하지 않고 Fail로 끝낸다. 이후 Task 실패는 HOLD 기록을 시도하고 저장 불가면 Fail이다.
상위 timeout/States.Runtime/payload 한도 등은 Catch되지 않을 수 있으므로 실행 감시·사후 재조정이 필요하다.
RUN별 artifact는 담당자가 보존 정책에 따라 관리한다. 자동 삭제·운영 보존 기간은 아직 구현하지 않았다.

## 검증 범위와 다음 작업

이번 시험은 실제 Handler 호출, Fake S3 재조회·조건부 쓰기, ASL의 Parameters/ResultPath/Catch를
제한된 테스트 실행기로 연결한 통합, ZIP import까지다. AWS 서비스의 ASL validation/runtime을 대체하지 않는다.
이 절의 초기 오프라인 시험에서는 실제 AWS/RDS/Argo/EKS/CloudWatch 조회·S3 접근·Step Functions 배포·Lambda Linux 런타임 시험을 실행하지 않았다.

후속 읽기 전용 조회의 범위는 '현재 검증 경계'를 따른다. 원본 보관/인증·실제 S3/Lambda/ASL 통합 시험과 active 배포 증명 수집은 별도다.
Fencing/Single Writer·승격/DNS/Connector/VM·Failback/재보호·공식 RTO/RPO는 이번 범위가 아니다.
기존 `...dr-precheck-executor-audit.md`/`.validation.json`은 이전 로컬 골격 시점 기록이다.
위 Lambda Audit는 조회 함수 추가 전의 역사 기록이다. 이번 조회 함수와 전체 변경 재검토는
`2026-11-10-LBT-60-target-identity-audit.md`와 `.validation.json`은 조회 함수 단독 구현 시점 기록이다.
인수·identity Adapter 연결 시점 기록은 `2026-11-10-LBT-60-identity-adapter-audit.md`와 `.validation.json`이다.
복제/배포 준비 확장은 `2026-11-10-LBT-60-preflight-expansion-audit.md`와 `.validation.json`을 따른다.
현재 Delivery 연결 검토는 `2026-11-10-LBT-60-delivery-adapter-audit.md`와 `.validation.json`을 따른다.

## TARGET_IDENTITY 조회 함수와 독립 진입점

`collect_target_identity(request)`와 `dr_precheck.handlers.target_identity_handler`는
`run_id`, `target`(공통 7필드), `plan_ref`만 받는다.
[비민감 요청 예시](../inputs/target-identity-request.example.json)는 가상값이므로 실제 호출에 그대로 쓰지 않는다.
승인된 실행 계획의 실계정·리소스·고정 GitOps Revision으로 교체한 입력을 ignored `.local`에 준비한다.
입력 문자열/plan_ref는 운영 승인이나 호출자 인증을 증명하지 않는다. Lambda Invoke IAM/Plan 승인은 별도다.

1. Osaka 리전을 고정한 STS `GetCallerIdentity`로 `Account`, `Arn`만 수집한다.
2. STS Account 및 ARN account가 계획과 일치한 경우에만 다음 두 읽기를 수행한다.
   다르거나 조회/필드 검증이 불가능하면 STS 관측값은 보존하고 RDS/EKS는 `NOT_QUERIED`로 남긴다.
   이는 기존 `osaka_prepare.py`의 다른 계정 조회 방지와 같은 실행 범위 가드이며 최종 FAIL 판정이 아니다.
3. RDS `DescribeDBInstances(DBInstanceIdentifier=...)`에서 ID·ARN,
   EKS `DescribeCluster(name=...)`에서 name·ARN을 수집한다. 전체 목록 조회·Mutation은 없다.
   RDS 한 건 실패가 EKS 조회까지 막지 않으며, RDS 0건/여러 건은 대상 확인으로 간주하지 않는다.

반환값 `observations.sts/rds/eks`에는 operation·요청 리전·정확한 입력 인자·조회 시작/응답 수신/종료 UTC,
선별된 `data`, `missing_fields`, `query_state`, 안전한 `reason_code`, 재시도 가능성 힌트가 들어간다.
`OBSERVED`는 필수 필드 수집 성공, `INVALID_RESPONSE`는 필수 필드 부족/형식 이상,
`QUERY_FAILED`는 권한/인증/시간 초과/리소스 없음 등의 조회 실패, `NOT_QUERIED`는 STS 가드로 미호출이다.
부분 응답의 유효한 필드는 남기며, ARN의 계정·리전·이름 불일치는 판정기가 판단하도록 원래 사실을 보존한다.

`collection_complete=true`여도 계획과 다른 리소스일 수 있다. **수집 완료는 PASS나 DR GO가 아니다.**
PASS/FAIL/NOT_VERIFIED `status`를 만들지 않고 항상 `execution_gate=HOLD`, `recovery_authorized=false`를 반환한다.
이 관측 schema는 §11의 판정 후 Wire와 다르며 현재 Adapter가 두 형태를 연결한다.

```text
실제 조회 함수 → identity_adapter → 희철님 judge_target_identity
              → §11 결과 + 비민감 관측 원본 → check_and_record/Evidence → 최종 HOLD
```

ASL/`check_handler`의 명시적 READ_ONLY 모드에서는 위 연결과 S3 저장·manifest 소유권 검사를 사용한다.
독립 `target_identity_handler`는 계속 관측값만 반환하며 판정·Evidence 저장을 하지 않는다.
SIMULATION의 합성 원본 비교는 유지하며 READ_ONLY 결과와 섞지 않는다.

로컬 SDK 준비와 오프라인 시험:

```sh
python -m pip install -r scripts/requirements-dr-precheck.txt
python -m unittest discover -s scripts/tests -p test_target_identity.py -v
python -m unittest discover -s scripts/tests -p test_identity_adapter.py -v
```

실제 조회를 호출할 때는 `PYTHONPATH`에 `aws/lambda`와 `scripts`를 추가한 Python에서 다음처럼 호출한다.
Windows PowerShell은 `$env:PYTHONPATH = (Resolve-Path aws/lambda).Path + ';' + (Resolve-Path scripts).Path`로 설정한다.
SDK를 별도 경로에 설치했다면 해당 경로도 추가한다. macOS/Linux의 경로 구분자는 `:`다.
로컬 named profile은 필요한 경우 `$env:AWS_PROFILE = '<기존 프로필>'`로 지정하며 Lambda에서는 실행 역할을 사용한다.
Secret/프로필/endpoint를 이벤트에 전달하지 않는다.

```python
import json
from pathlib import Path
from dr_precheck.target_identity import collect_target_identity
request = json.loads(Path('.local/target-identity-request.json').read_text(encoding='utf-8'))
observation = collect_target_identity(request)
# observation은 판정 전 관측값이다. 실행기 경로의 Adapter와 check_and_record가 Evidence를 저장한다.
```

새 독립 Lambda는 동일 ZIP의 `dr_precheck.handlers.target_identity_handler`를 사용한다.
SDK는 Boto3/Botocore 1.43.127로 고정하며 배포 ZIP에 포함한다.
배포 환경에서도 Invoke IAM, 읽기 권한·네트워크·timeout을 확인해야 한다.
RDS `rds:DescribeDBInstances`와 EKS `eks:DescribeCluster`를 대상 범위로 제한한다.
STS GetCallerIdentity는 명시적 Allow 권한 없이도 호출 가능한 API이므로 일반적인 추가 IAM Allow를 요구하지 않는다.
STS identity 가드만으로 IAM 권한이나 Single Writer 안전성을 보장하지 않는다.

SDK 연결 3초/읽기 5초, API별 총 시도 1회다. HTTPS Osaka endpoint를 명시해 전역 STS나
환경 변수/공유 설정의 커스텀 endpoint로 바뀌지 않게 한다. client는 각 조회 후 닫는다.
자격 증명 provider 갱신·DNS·SDK 내부 처리까지 포함한 엄격한 총 제한시간은 아니므로
독립 Lambda timeout은 60초부터 시험하고 Cloud 관측 후 조정한다. 이는 운영 RTO 목표가 아니다.
상위 timeout이면 부분 반환값도 유실될 수 있으며 후속 실행기는 이를 미검증/HOLD로 처리해야 한다.
관측 시각은 응답 수신 시각이며 세 서비스의 원자적 snapshot이 아니다. 매 호출 새로 조회하며 캐시/자동 재시도는 없다.
원본 응답/오류 메시지/Endpoint/CA/UserId/Username/Secret은 반환·로그하지 않는다.
필요한 식별 ARN·ID는 의도적으로 남으므로 Evidence 저장소의 읽기 권한은 별도로 제한한다.

이 절의 초기 오프라인 시험에서는 실환경 API 호출·Lambda 배포·실제 IAM/네트워크 검증을 실행하지 않았다. 후속 제한된 조회 성공을 전체 IAM/네트워크 검증으로 확대하지 않는다.
로컬 AWS 프로필 존재만으로 실행 계획의 승인·현재 세션 유효성·대상 리소스 존재를 확인한 것으로 간주하지 않는다.

## OSAKA_REPLICA_METADATA — 조회와 최종 재검토

READ_ONLY 실행 입력에 `replica_policy.max_lag_seconds`와 `max_observation_age_seconds`를 명시한다.
[예시](../inputs/dr-precheck-read-only.example.json)의 15초/180초/공통 TTL 300초는 합성 시험값이며 운영 목표가 아니다.
정책은 RUN manifest에 고정되고 누락되면 `REPLICA_POLICY_REQUIRED`/NOT_VERIFIED다.

1. 오사카 STS에서 계정·ARN을 확인한 뒤에만 RDS/CloudWatch를 조회한다.
2. 정확한 DB ID로 DescribeDBInstances를 호출해 대상 ID/ARN, 원본 ARN, 엔진, 상태만 남긴다.
3. AWS/RDS ReplicaLag를 DBInstanceIdentifier dimension, Seconds, 60초 Maximum으로 조회한다.
   조회 창은 관측 TTL+120초(최대 1시간)다. 최신 timestamp의 point만 사용한다.
   최신값이 잘못됐다고 이전 정상값으로 대체하지 않는다. 중복 최신 시각은 미검증이다.
4. 희철님 `judge_osaka_replica`에 매핑하고, 응답/지표 시각을 구분해 공통 TTL과 지표 TTL을 검사한다.
   source/state/engine/metric 불일치나 신선한 값의 명시적 lag 초과는 다른 조회 실패가 있어도 FAIL을 보존한다.
   조회 실패·누락·음수/NaN·만료/미래 시각은 NOT_VERIFIED다. Finalize에서 원본 바이트로 재판정한다.

CloudWatch endpoint는 `https://monitoring.ap-northeast-3.amazonaws.com`이다.
리전·입력 인자·RUN/Plan/7필드 Target/정책이 원본과 맞아야 한다. 응답은 원자적 snapshot이 아니다.
초기 오프라인 시험에서는 RDS 원본 필드의 실제 형태·지표 발행·필요 권한·실환경 지연을 확인하지 못했다. 후속 조회 기록은 '현재 검증 경계'를 따르며 지연 관측은 시간형 RPO를 증명하지 않는다.
Source 필드가 다른 형태면 추정해 PASS하지 않고 계약을 합의한 뒤 Adapter를 보완한다.
Lag=0이나 available은 Single Writer/Fencing/WAL/Client ACK/RPO 증명이 아니다.

## DELIVERY_CONFIG — 고정 소스와 조회 입력 준비

현재 앱을 DR 때 등록·기동하는 최소 대기 구성의 **기동 전·후 보조 검증**은
[단계별 읽기 검증](aws-dr-delivery-phases.md)을 따른다. 아래 기존 Adapter는 Live Application/Deployment
관측값을 요구하며, 새 보조 보고서를 기존 DELIVERY_CONFIG PASS로 받아들이지는 않는다.

```sh
python scripts/dr_delivery_inputs.py --repo .local/delivery-gitops --request .local/delivery-request.json --output .local/delivery-inputs.json
```

요청은 identity 독립 요청과 같은 `run_id/target/plan_ref`다. GitOps 저장소는 사전에 읽기 전용으로 준비한다.
`git show <target.gitops_revision>:<고정 경로>`로 Backend/Web의 values/Application 4개를 읽는다.
working tree나 움직이는 main을 기대값으로 읽지 않는다. 값/파일 해시·image tag/repository·replicas·Secret 참조 이름만 남긴다.
prepared=0, active>=1을 구분하며 다른 프로필이나 Helm overrides는 명시적 계획 검토를 요구한다.

선택적 `--kubectl <경로>`는 실행 환경에 인증된 kubeconfig와 GET RBAC가 준비된 때만 사용한다.
Target의 account/cluster로 만든 명시적 EKS context에서 Application, Deployment, Pod만 GET한다.
Secret 값 조회·kubeconfig 변경·sync/apply/exec는 없다. 실패는 안전한 조회 오류/미수집 필드로 남긴다.
Secret 참조는 존재/마운트 증명이 아니며, 수집한 Pod digest도 소유 Deployment/ReplicaSet/Ready와 결속한 검증 전이다.
SecretProviderClass 실존·마운트/주입, 기대 digest 공급·소유 Pod 검증과 승인된 배포 계획 공급 경로는 후속이다.
입력 준비 도구 자체의 출력은 항상 HOLD/adapter 미연결 표시다. 런타임 연결 여부나 판정 결과를 미리 주장하지 않는다.

고정 GitOps `d73cf9a3d251dace10a6befc18147d4ccfc79ce0`의 입력 준비는 실제 Git bytes로 시험했다.
Backend/Web 선언 replica 0, 이미지 `sha-5e4147a`/`sha-2d8f000`, 참조 이름을 확인했다.
계정/DB/EKS는 합성 식별자를 사용했으며 live 조회는 요청하지 않았다. 이 소스 선언은 실제 Pod 수를 증명하지 않는다.

## DELIVERY_CONFIG 보관 입력 연결

Lambda는 Git/kubectl을 실행하지 않고 구성된 저장소의 `<RUN_ID>/inputs/delivery.json`만 읽는다.
입력은 준비 도구의 `labbit.dr.delivery-input-preparation.v0.2-proposal` 형식이며,
`requested_context`에 대상 account/cluster의 오사카 EKS ARN이 있어야 한다.
기존 v0.1 입력은 자동 변환하지 않는다. 새 RUN으로 다시 수집·등록한다.

연결 순서:

1. 운영자가 고정 Revision·이미지 repository/tag·replicas·필수 Secret 참조 이름을 포함한
   별도 `delivery_plan`을 검토한다. 준비 도구가 생성한 기대값만으로 운영 승인됐다고 판단하지 않는다.
2. 같은 RUN/Target/plan_ref로 입력을 수집한다. `--kubectl` 미사용이면 live 데이터가 없어 NOT_VERIFIED다.
   파일을 구성된 FileStore/S3Store의 `put_once`로 `<RUN_ID>/inputs/delivery.json`에 생성 전용 등록한다.
   초기 오프라인 시험에서는 실제 S3 업로드·kubectl 조회를 수행하지 않았다. 후속 phase 보조 수집기의 Kubernetes API 직접 조회는 이 S3→Adapter 경로의 실환경 통합 검증과 구분한다.
3. READ_ONLY 시작 요청에 검토한 `delivery_plan`과 `delivery_input={ref, sha256}`를 함께 넣는다.
   ref는 구성된 store의 위 RUN 경로와 정확히 일치하고 sha256은 업로드한 원본 바이트 해시여야 한다.
   입력 raw JSON·kubeconfig·인증정보는 Step Functions 입력에 넣지 않는다.
4. Adapter가 원본 해시, 공통 Target 7필드, plan_ref, 기대 계획, Git 파일 해시 4개,
   대상 context와 Application/Deployment/Pod 조회 6개의 문맥·시각·조회 상태를 확인한다.
   정규화한 허용 필드만 희철님 `judge_osaka_delivery`와 Evidence에 연결한다.
5. Finalize에서도 같은 원본을 재조회하고 해시·판정·TTL을 재검토한다.
   해시 불일치는 FAIL, 입력 소실/조회 실패/시각 미검증은 NOT_VERIFIED다. 확인된 FAIL을 낮추지 않는다.

시작 요청의 추가 필드 모양은 다음과 같다. 합성 예시이며 경로·해시·계획을 실제 값으로 바꿔야 한다.

```json
{
  "delivery_plan": {
    "account_id": "000000000000", "region": "ap-northeast-3",
    "gitops_revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "stage": "prepared",
    "workloads": {
      "backend": {"image_repository": "ghcr.io/ktcloud4-sl/labbit-backend", "image_tag": "sha-123abcd", "replicas": 0, "secret_refs": ["db-provider", "ghcr-secret"]},
      "web": {"image_repository": "ghcr.io/ktcloud4-sl/labbit-web", "image_tag": "sha-123abcd", "replicas": 0, "secret_refs": ["db-provider", "ghcr-secret"]}
    }
  },
  "delivery_input": {
    "ref": "s3://synthetic-dr-evidence/precheck/synthetic-run-01/inputs/delivery.json",
    "sha256": "0000000000000000000000000000000000000000000000000000000000000000"
  }
}
```

로컬 등록에 사용하는 같은 API의 예시(네트워크 호출 없음):

```python
from pathlib import Path
from dr_precheck.contract import digest
from dr_precheck.storage import FileStore
store = FileStore('.local/delivery-check')
raw = Path('.local/delivery-input.json').read_bytes()
key = 'synthetic-run-01/inputs/delivery.json'
store.put_once(key, raw)
delivery_input = {'ref': store.uri(key), 'sha256': digest(raw)}
```

prepared 단계는 replica 0과 Secret **참조 선언**을 검사하며 실제 Secret 존재·mount·서비스 정상화를 증명하지 않는다.
Adapter는 Argo source 일치 여부와 전체 이미지 repository도 별도로 확인한다.
active 단계의 bare `secret_mount_verified`/digest 주장은 신뢰하지 않는다. 소유 Deployment/ReplicaSet/Ready Pod와
digest·mount 결속을 수집/검증하는 기능이 추가되기 전에는 active PASS를 내지 않는다.
현재 준비 도구가 만든 active 계획에는 기대 digest도 없으므로 그대로 시작 입력으로 사용할 수 없다.

원본 입력을 등록하기 전에도 민감값 포함 여부를 확인한다. Adapter는 추가 필드를 Evidence로 복사하지 않지만,
등록한 원본 자체를 수정·삭제하지 않는다. Git 파일 해시와 입력 sha256은 바이트 결속이며 진위/서명/승인 증명이 아니다.
신뢰할 수 있는 수집·등록 주체, 저장소 IAM/보존·서울 장애 중 접근성과 운영 Plan 승인은 별도 검증해야 한다.
모든 PASS에도 `execution_gate=HOLD`, `recovery_authorized=false`, `cloud_verified=false`를 유지한다.

오프라인 재현은 전체 테스트 설정 후 `python -m unittest discover -s scripts/tests -p test_delivery_adapter.py -v`다.
실제 고정 Git fixture, Fake AWS/S3, 제한 ASL 실행기 및 분리 ZIP Handler로 검증하며 실서비스 E2E를 대신하지 않는다.

## 현재 검증 경계

AWS 첫 조회 전 입력/권한/ZIP 준비와 인수 순서는 [첫 조회 준비 문서](aws-dr-first-read.md)를 따른다.
`scripts/dr_precheck_readiness.py`는 인증이나 조회 없이 준비 묶음만 생성·검증한다.

초기 세션 만료로 실제 조회를 보류했던 시점 이후 재인증 및 사용자 승인을 받아 제한된 AWS 조회와
오사카 Backend/Web 수동 기동·상태 조회·정리를 수행했다. 그 시점의 상세 범위와 원본 참조는
[11월 11일 공개 검증 기록](../evidence/2026-11-11-LBT-60-publication-audit.md) 및
[기동 전·후 검증](aws-dr-delivery-phases.md)을 따른다.

최신 phase 수집기는 API·namespace·App/Deployment/Pod metadata를 관측하며, RUN03에서
기동 전→기동 후→정리 후 각 9 GET을 수행했다. post 결과는 제한된 10개 PASS와 4개 NOT_VERIFIED다.
이는 별도 보조 보고서로 기존 DELIVERY_CONFIG Adapter의 실제 S3 입력이나 공통 최종 판정을 대체하지 않는다.
모든 보고서는 HOLD이며 복구 승인을 부여하지 않는다.

실제 S3/KMS 보관·Lambda Linux·Step Functions 배포/실행·Slack 전송·Single Writer·DR 전환·공식 RTO/RPO는 미검증이다.
로그인/권한/Connector/Terminal 업무 E2E도 이 metadata 조회로 확인하지 않았다.

공식 SDK 참고: [STS](https://docs.aws.amazon.com/boto3/latest/reference/services/sts/client/get_caller_identity.html),
[RDS](https://docs.aws.amazon.com/boto3/latest/reference/services/rds/client/describe_db_instances.html),
[EKS](https://docs.aws.amazon.com/boto3/latest/reference/services/eks/client/describe_cluster.html),
[timeout/retry 설정](https://docs.aws.amazon.com/botocore/latest/reference/config.html).

공식 참고: [Lambda Python Handler](https://docs.aws.amazon.com/lambda/latest/dg/python-handler.html),
[ZIP 구성](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html),
[Step Functions Lambda 호출](https://docs.aws.amazon.com/step-functions/latest/dg/connect-lambda.html),
[S3 조건부 쓰기](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html).

## 알림 대기 기록

Begin/Finalize/Hold는 결과를 보존한 뒤 알림 outbox를 기록한다. 전송 기본값은 DISABLED이고 실제 Slack/AWS 연계 검증은 수행하지 않았다. 사건 분류·중복·UNKNOWN·종료 감시 한계는 [DR 알림 구성](aws-dr-notifications.md)을 따른다.
