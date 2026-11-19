# DR 사전점검 — AWS 첫 조회 전 준비와 인수

**2026-11-19 현재 인수:** [Stage 2 최종 범위 한정 인수표](../evidence/2026-11-19-LBT-60-stage2-scoped-acceptance/README.md)를 우선한다. 2A·2B·2C의 합의된 제한 시험·Evidence QA 인수를 반영했으며, 전체 운영·실제 DR 복구 인수가 아니다. completeStage2bAccepted=false, ReplicaLag 정책 FAIL, 필수 네 NOT_VERIFIED와 DR HOLD/false는 유지한다. 아래 첫 조회·준비·QA 대기 설명은 각 준비 시점의 기록이며 현재 인수 상태를 덮어쓰지 않는다.

기준: [계약 협의 초안 v9](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
[D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749),
[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60). 실제 복구 작업은 수동이며 모든 결과도 HOLD다.
이 문서는 읽기 시험 준비다. AWS 인증·조회, S3 업로드, IAM/RBAC 적용·배포·승격·DNS 변경을 자동 실행하지 않는다.

## 이번에 준비하는 범위

2B의 별도 [보관 도구 모의 시험](aws-dr-evidence-storage-tool.md)은 로그인 없이 실행할 수 있다.
이 도구의 PASS는 실제 저장소·통합 Finalize·DR 승인 판정에 합산하지 않는다.

| 항목 | 오프라인에서 가능한 작업 | 실조회 이후 확인할 사항 |
| --- | --- | --- |
| 실행 입력 | 공통 RUN/Target7필드·prepared·TTL·복제 정책·별도 Delivery 계획 검증 | 실제 계정/자원 일치, 운영 Plan 검토/승인 |
| 조회 권한 | 정확한 RDS/EKS ARN 및 Osaka CloudWatch 읽기 정책 생성 | 실제 IAM/SCP/permission boundary·세션과 endpoint 접근 |
| Delivery 권한 | 두 Application/Deployment GET, labbit Pod LIST Role 선언 생성 | 실제 접근 주체/RoleBinding, EKS 인증/RBAC·조회 응답 |
| 배포 | SDK-vendored ZIP·실제 SDK metadata/version·원본 소스·해시 검사, tfvars 생성 | 별도 state/backend, IAM 배포 권한·Lambda Linux·ASL runtime |
| Evidence | create-only·재조회·문맥/hash/TTL·오류/부분 저장/HOLD 테스트 | 실제 S3/KMS/보존/삭제 정책·서울 장애 중 접근성·원본 진위 |
| 결과 | 준비 묶음 내부 일관성 확인 | 실제 3종 Check 결과, 공식 RTO/RPO는 별도 Drill |

## 1. 네트워크 없이 준비 묶음 생성

Python3.12와 SDK는 [배포 준비 문서](../../aws/terraform/environments/osaka/dr-precheck/README.md)대로 설치한다.
실행기/SDK를 로컬에서 시험하는 것으로 로컬 Kubernetes/DB는 필요 없다.
실제 계정·자원 값은 저장소 예시에서 추측하지 않는다. 합성 예시를 ignored `.local`에 복사해 담당자가 계획과 대조한다.
TTL300초/lag15초/지표180초는 합성 예시이며 운영 기준 합의가 아니다.

```sh
python scripts/dr_precheck_readiness.py prepare --plan runbooks/inputs/dr-precheck-plan.example.json --sdk-dir .local/lambda-sdk --output .local/dr-readiness-example
python scripts/dr_precheck_readiness.py verify --bundle .local/dr-readiness-example
```

위 명령은 합성 식별자만 사용하고 AWS 세션/credential chain을 조회하지 않는다.
Exit0/`OFFLINE_BYTES_VERIFIED_ONLY`는 로컬 구성·바이트 일치만 의미한다. cloud_verified는 항상 false다.
`prepare`는 새 디렉터리만 허용하고 `readiness.json`을 마지막에 쓴다. 중간 실패한 폴더를 ready로 취급하거나 덮어쓰지 않는다.
원인을 확인하고 새 출력 경로로 다시 준비한다. 기존 Evidence를 자동 삭제하지 않는다.
`verify`는 runtime 소스/SDK/입력/생성 파일 해시·내용을 다시 확인한다. 소스 수정·다른 경로로 이동한 묶음은 새로 생성한다.
이 해시는 서명이나 다운로드된 의존성의 공급망 진위 인증은 아니다.

출력은 아래 10파일이며 `.local`은 Git에 올리지 않는다.

| 파일 | 용도 |
| --- | --- |
| plan.json | 준비 시 검토한 비민감 계획. 승인 증명 아님 |
| identity-request.json / replica-request.json | 같은 RUN/Target/plan_ref의 독립 수집기 요청 |
| precheck-request.json | 실행기 READ_ONLY 입력. live Delivery가 없으므로 Delivery는 NOT_VERIFIED |
| aws-read-policy.json | 읽기 전용 Probe 권한 초안. S3 쓰기/배포/승격/DB 연결 권한 없음 |
| kubernetes-read-roles.json | namespace별 Role 선언만. 사용자/ServiceAccount·RoleBinding 생성 안 함 |
| deployment.auto.tfvars.json | SDK ZIP 경로와 Terraform 배포 입력. 운영 state/backend는 별도 |
| lambda.zip / lambda.zip.manifest.json | SDK 포함 배포 ZIP과 바이트 목록 |
| readiness.json | 생성 완료 표시와 파일 해시/미검증 항목. DR 승인·실환경 PASS 아님 |

실제 사용 전에는 예시의 account/DB/EKS/Revision/image/bucket·prefix/deployment를 모두 실제 검토 값으로 바꾸고 새 RUN_ID로 준비한다.
Secret/Token/키/비밀번호/kubeconfig/endpoint를 Plan이나 Step Functions 이벤트에 넣지 않는다.

## 2. 권한·실행 환경 확인 항목

- 읽기 Probe는 STS GetCallerIdentity→오사카 RDS DescribeDBInstances/EKS DescribeCluster 및 CloudWatch GetMetricStatistics만 쓴다.
  STS 계정/ARN이 대상과 다르면 뒤의 리소스 조회를 하지 않는다. 원본 서울 DB에 직접 접속/조회하지 않는다.
- 생성 IAM policy는 정확한 대상 ARN, CloudWatch는 Osaka RequestedRegion 조건이다.
  STS 호출에는 별도 Allow를 생성하지 않는다. 실제 SCP/Boundary/SessionPolicy/인증은 이 JSON만으로 검증되지 않는다.
- Kubernetes Role의 Pod LIST는 `labbit` namespace의 전체 Pod 응답(spec/status·평문 env 포함 가능)을 읽을 수 있다.
  입력 준비 도구는 응답 중 선별 필드만 Evidence에 남기지만 조회 권한 자체가 그 필드로 제한되는 것은 아니다.
  label selector는 권한 경계가 아니므로 전용 주체·namespace 데이터 접근 범위를 운영자가 검토해야 한다.
  Secret GET, exec, apply, Argo Sync 권한은 생성하지 않는다. kubeconfig context ARN의 실제 cluster 결속도 실환경에서 확인한다.
- 저장소는 오사카 bucket/전용 prefix, KMS를 쓰면 오사카 동일 계정 키를 이 준비 도구에서 요구한다.
  기존 Terraform은 전용 Prefix의 객체 GET/PUT·Task 4개 역할의 Prefix 조건부 ListBucket·선택 KMS 권한을 선언한다.
  이 도구는 실제 IAM 조건 평가, 없는 객체 GET의 403/404 구분, 존재·정책·가용성·서명·불변성을 입증하지 않는다.
- Windows에서 조회하면 Windows의 profile/세션이 필요하다. Mac 인증은 Windows 세션을 갱신하지 않는다.
  region은 Osaka `ap-northeast-3`이며 로그인 자체의 region/방법은 사용하는 인증 방식에 따른다.

[AWS RDS 권한 표](https://docs.aws.amazon.com/service-authorization/latest/reference/list_rds.html),
[CloudWatch 권한 표](https://docs.aws.amazon.com/service-authorization/latest/reference/list_cloudwatch.html),
[Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/),
[조회 권한과 반환 데이터 범위](https://kubernetes.io/docs/reference/access-authn-authz/authorization/)를 대조했다.
JSON 선언 생성과 권한 적용/실제 접근 성공은 구분한다.

## 3. 실제 조회 진행 순서

이 절차의 초기 오프라인 작성 시점에는 실제 조회를 실행하지 않았다. 이후 사용자 승인하에
로컬 AWS 읽기 전용 조회와 오사카 앱의 제한된 수동 기동·조회·정리를 수행했다.
최신 범위와 남은 공백은 [기동 전·후 검증](aws-dr-delivery-phases.md) 및
[11월 11일 공개 검증 기록](../evidence/2026-11-11-LBT-60-publication-audit.md)을 따른다.
아래 절차 전체, 특히 S3/KMS·Lambda/ASL 통합과 운영 인수 완료를 뜻하지 않는다.

| 순서 | 실행·확인 | 성공/중단 처리 |
| --- | --- | --- |
| 1 | 준비 묶음 재검증, 실제 Plan/현재 계정·세션/신뢰 시각 확인 | 실계정/Revision/의도한 RUN이 미확정이면 조회 보류 |
| 2 | TARGET_IDENTITY를 독립 호출해 STS/RDS/EKS 응답 형태·scope/오류 분류 확인 | 계정 불일치 FAIL, 권한/세션/시각 미검증 NOT_VERIFIED; 추측/자동 재로그인 안 함 |
| 3 | OSAKA_REPLICA_METADATA 독립 호출 | source 식별 형식과 CloudWatch 관측 시각/lag 확인. 미관측을 0으로 대체 안 함 |
| 4 | 새/같은 계획의 RUN으로 fresh Delivery 입력 수집 | GitOps4파일·실제 Argo/Deployment/Pod 조회6개를 결속, Secret 값 미수집 |
| 5 | configured store에 원본 입력 생성 전용 등록 후 별도 delivery_plan과 {ref,sha256} 연결 | [Delivery 연결 절](aws-dr-precheck-executor.md#delivery_config-보관-입력-연결) 적용. 오래된 RUN/PASS 재사용 안 함 |
| 6 | 실행기 check3종→Finalize, 실제 S3/KMS·Lambda/ASL은 별도 배포 시험 범위로 확인 | 실제 상태와 기록을 대조. 모든 PASS도 HOLD/false/false |
| 7 | 비민감 sample·오류 분류·실환경/미검증 항목을 검증 담당에게 인수 | 자동 전송하지 않음. 그 다음 Phase1 완료 여부를 팀이 판단 |

독립 수집기 호출 예시(실제 AWS 읽기를 하므로 지금 실행하지 않음):

```python
import sys
from pathlib import Path
sys.path[:0] = ['scripts', 'aws/lambda', '.local/lambda-sdk']
from dr_precheck_readiness import read_json, verify
from dr_precheck.target_identity import collect_target_identity
from dr_precheck.contract import encoded
bundle = Path('.local/actual-reviewed-bundle')
verify(bundle)
observations = collect_target_identity(read_json(bundle/'identity-request.json'))
with Path('.local/identity-observation-new-run.json').open('xb') as output:
    output.write(encoded(observations))
```

Replica 독립 함수는 `dr_precheck.replica_metadata.collect_replica_metadata`에 `replica-request.json`을 전달한다.
수집 완료 플래그는 업무 PASS가 아니다. `ReadReplicaSourceDBInstanceIdentifier`의 실제 형태가 현재 예상 ARN과 다르면
원본을 비민감하게 보존하고 확인된 매핑을 검토한 후 수정한다. 추측으로 리소스 존재/정합성을 통과시키지 않는다.

## 인수할 결과와 남는 작업

공유 sample은 Account/ARN/resource명을 일관된 합성 값으로 바꾸고 RUN/Plan·관측 시각·safe reason·결과의 연관을 보존한다.
원본 Evidence는 제한된 저장소에서 관리하며 Token/role session 정보/원본 provider 오류를 채팅에 붙이지 않는다.
첫 실조회 실패도 숨기지 않고 호출 환경·범위·safe reason·관측 유무·후속 판정과 함께 기록한다.

active Pod 소유권/digest/Secret mount 증명, 신뢰 Plan 공급, 실제 S3 불변 보관·독립 접근성, Lambda/ASL runtime은
이번 오프라인 준비로 검증되지 않는다. 알림/장애 판단·승인/복구 실행(Fencing/승격/DNS/Connector/Failback),
Single Writer·공식 RTO/RPO와 운영 비용 확정은 후속 회의/실환경 시험 범위다.
별도 예산·보존 기간·로그 수집량·SSM/상시 자원은 이 준비를 위해 자동 생성하지 않는다.

## 2단계 실환경 검증의 준비 순서 — 2026-11-11 추가

**2026-11-12 후속 기록:** 2A 독립 sender의 제한 Slack 시험을 수행하고 전송을 다시 비활성화했다.
[실행 Evidence와 QA 대기 항목](../evidence/2026-11-12-LBT-60-slack-live-trial/README.md)을 확인한다.
이후 [종료 상태·보관·비용 읽기 조회](../evidence/2026-11-12-LBT-60-slack-closure-readonly/README.md)와
[2B 저장소 시험 준비](aws-dr-evidence-storage-trial.md)를 추가했다. 독립 QA 인수는 대기 상태다.
이후 [2B 배포안](aws-dr-evidence-storage-deployment.md)에 전용 S3/SSE-S3·최소30일·월5 USD 기준을 선택했다.
별도 [storage IaC](../../aws/terraform/environments/osaka/dr-evidence-storage/README.md)와 오프라인 Mock22개를 후속 구현했다.
정확한 Principal·팀 담당 수락/실행 승인·실환경 시험은 남아 있다.
아래는 준비 시점의 범위·미확정값이며, 2B/2C 및 실제 DR 승인을 완료로 변경하지 않는다.

[LBT-60 댓글11209](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11209)는
팀 HEAD5e1adf5의 **1단계 오프라인 인수 PASS_SCOPED**를 기록한다. 기존 본문의 초창기 준비/실조회 기록과
구분하며 실제 AWS·Slack·S3/KMS·Lambda/Step Functions 및 DR 승인은 계속 미검증이다.
15/180/300은 현재 합의한 제한 시험 정책이고 운영 기본값·공식 RPO가 아니다.

| 순서 | 준비할 계획·입력 | 실행 전 별도 확정 | 실제 인수 근거 |
| --- | --- | --- | --- |
| 2A Slack 단독 | [단독 시험 준비](aws-dr-slack-trial.md#2단계-첫-시험-준비--승인-검토용-입력과-수신-확인), 기본false 입력·권한표·수신 receipt | 채널/Webhook 관리자·Principal·state/이름·작업창/비용·보존·생성/전송 승인 | 비활성 readback·새 SIMULATION notice·실채널1건·중복 결과·전송 비활성화·잔여자원 기록 |
| 2B Evidence 저장 | 기존 dr-precheck root의 bucket/prefix·선택 Osaka KMS·수집/검증 주체·보존 계획 | 실제 버킷/키 소유자·key policy·최소권한·불변 보관 수준·서울 의존성·시험/정리 승인 | 생성 전용/재조회/SHA·거부/부분실패·기록보존·독립접근. 버전관리만으로 불변성 PASS 금지 |
| 2C 실행기 통합 | 기존 handler4개·ASL·SDK·실제 Plan/Target·새 Phase별 RUN/입력 | 배포 state/role·실조회 주체/접근·Git revision·수집 시각·제한 정책·실행 승인 | 실제 SFN/Lambda 이력과 원본 Evidence/Finalize 대조. Task 성공과 점검 판정 구분·4NV/HOLD |

2A는2B/2C 통과의 대체물이 아니다. 2C의 prepared 경로만 먼저 시험할 수 있으며 active/cleanup은
별도 앱 기동·설정/정리 변경 범위가 있으므로 그 작업까지 자동 승인하지 않는다.
기존 dr_precheck_readiness.py는 legacy 단일 READ_ONLY 준비 묶음을 만든다. 새 Trial/Phase v0.2와
실제 Argo 입력을 자동 생성하는 도구로 해석하지 않는다. 최신 Phase 입력은 별도 수집·검토가 필요하다.

2단계 준비 Plan의 미확정값은 [검토용 JSON](../inputs/dr-stage2-preparation.plan.json)에 null로 남긴다.
실제 AWS 조회·plan/apply·권한 변경·Slack 전송 없이 로컬 준비/리허설까지만 수행한다.
