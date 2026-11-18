# DR 사전점검 배포 구성

Step Functions Standard와 Lambda 4개(begin/check/finalize/hold)를 위한 독립 Terraform root다.
오사카 고정, Python 3.12, 메모리 256MB, 함수별 동시 실행 1개로 제한한다.
DB 승격·DNS 변경·Fencing·SSM 실행 권한이나 복구 단계는 없다. 모두 PASS여도 HOLD다.
공통 Trial 아래 단계별 RUN과 Phase 입력을 연결하는 방법은
[Trial·Phase 인수](../../../../../runbooks/operations/aws-dr-trial-phases.md)를 따른다.

## 로컬 검증

저장소 루트에서 SDK와 테스트 의존성을 준비한다. Python 3.12/Terraform 1.15.8을 사용한다.

```sh
python -m pip install -r scripts/requirements-dr-precheck.txt -r scripts/requirements-capacity.txt
python -m pip install --only-binary=:all: --no-compile -r scripts/requirements-dr-lambda.txt --target .local/lambda-sdk
python scripts/package_dr_precheck.py --sdk-dir .local/lambda-sdk --output .local/deployment-sdk.zip
python scripts/package_dr_precheck.py --output .local/deployment-code-only.zip
python -m unittest discover -s scripts/tests -p 'test_*.py' -v
cd aws/terraform/environments/osaka/dr-precheck
export TF_DATA_DIR="$(pwd)/../../../../../.local/dr-precheck-offline-tfdata"
terraform init -backend=false -input=false -lockfile=readonly
terraform fmt -check -recursive
terraform validate
terraform test -no-color
```

PowerShell에서는 root 디렉터리로 이동한 뒤 init 전에
`$env:TF_DATA_DIR = [IO.Path]::GetFullPath((Join-Path (Get-Location) '../../../../../.local/dr-precheck-offline-tfdata'))`를 설정한다.
기존 배포용 `.terraform` 대신 이 오프라인 전용 디렉터리만 사용한다.

패키지는 생성 전용이다. 같은 파일명을 재사용하면 거부하므로 새 이름을 사용한다.
Mock 테스트는 기존 6가지(정상 구성, 선택적 종료 알림 감시, SDK 없는 ZIP 거부, 서울 Evidence bucket 거부,
선택적 Slack sender 권한·설정, 다른 계정/리전 Secret 거부)에 더해 Task 4개 역할의 중첩 Prefix 제한,
선택 KMS 경계 보존, Prefix wildcard·traversal 거부를 검사한다(총 10개 run).
`terraform test`는 mock provider만 사용하며 실제 AWS 리소스를 생성하거나 조회하지 않는다.
provider lock은 Windows/Linux amd64 양쪽 해시를 유지한다. 버전 갱신 시
`terraform providers lock -platform=windows_amd64 -platform=linux_amd64`로 서명된 플랫폼 패키지를 함께 검증한다.
ZIP sidecar는 ZIP 해시·각 member 해시·SDK 버전을 기록한다. 서명/승인 증명은 아니다.
테스트 ZIP의 Windows import 성공은 Lambda Linux 실환경 검증을 대신하지 않는다.

선택적 `slack_delivery_enabled=false`는 기본 자원을 만들지 않는다. true 계획에서 필요한
정확한 Osaka Secret ARN·추가 IAM·별도 Lambda와 명시적 호출 범위는
[Slack sender](../../../../../runbooks/operations/aws-dr-slack-delivery.md)를 따른다.
이 설정은 bucket notification·자동 trigger·ASL을 변경하지 않는다. 실제 apply/Slack 전송은 수행하지 않았다.

## 배포 전 입력·경계

입력/읽기 IAM·Kubernetes Role/SDK ZIP/tfvars를 함께 준비하는 오프라인 도구는
[첫 조회 준비](../../../../../runbooks/operations/aws-dr-first-read.md)를 따른다. 생성은 적용/승인이 아니다.

아래 오프라인 검증 명령은 배포를 수행하지 않는다. 실제 배포·변경 전 기존 state/backend와 운영 승인, 아래 입력을 확인해야 한다.
민감값이 포함될 수 있는 tfvars와 state는 커밋하지 않는다. AWS 자격 증명은 역할/기존 profile에서 공급한다.

11/18 인계 기준 main의 [PR #60](https://github.com/ktcloud4-SL/labbit-infra/pull/60)에 S3 Backend 선언과
`backend.hcl.example`이 반영됐다. 전달받은 원격 State 위치는
`s3://labbit-tfstate-ktcloud4-sl/osaka/dr-precheck/terraform.tfstate`(backend region `ap-northeast-2`),
`encrypt=true`, `use_lockfile=true`다. 리소스/Evidence 대상 리전은 계속 오사카다.
이는 인계받은 위치와 Git 설정의 대조이며 실제 State 객체·lineage·serial·잠금·이관 완료 재조회는 아니다.
기존 배포를 관리할 때 새 State를 만들지 말고 원래 State를 확인한다. 이 오프라인 검증에서는
별도 로컬 `TF_DATA_DIR`와 `terraform init -backend=false`를 사용하고,
원격 backend 연결·이관·apply·원격 State 잠금은 수행하지 않는다.
State backend가 서울에 있는 것과 오사카 Evidence 원본의 독립 접근성은 구분한다.

| 입력 | 의미 |
| --- | --- |
| account_id | 실제 12자리 계정, provider allowed_account_ids에도 적용 |
| deployment_name | 별도 `labbit-dr-` 이름, 기존 서비스와 분리 |
| evidence_bucket / evidence_prefix | 기존 오사카 bucket의 전용 prefix, 객체 GET/PUT 및 Prefix 조건부 ListBucket Allow |
| evidence_kms_key_arn | SSE-KMS일 때 선택, 키 정책과 실제 사용 권한도 확인 |
| db_instance_id / eks_cluster_name | 정확한 오사카 대상, IAM 리소스 제한 |
| lambda_zip_path | SDK를 포함한 ZIP과 같은 경로의 `.manifest.json` |
| log_retention_days | 명시적 1~90일 허용 목록 |

읽기 권한은 RDS DescribeDBInstances·EKS DescribeCluster의 정확한 ARN,
CloudWatch GetMetricStatistics(리소스 수준 제한 미지원, RequestedRegion=오사카)다.
Evidence 객체 GET/PUT, Task 4개 역할의 Prefix 조건부 ListBucket, 해당 함수 로그 쓰기는 별도 허용한다. STS GetCallerIdentity는 추가 Allow가 필요 없다.
S3 bucket 정책·KMS 정책·차단/보존/버전 관리와 서울 장애 중 접근성은 운영 검증이 필요하다.
지역이 오사카라는 사실만으로 독립 접근성이나 불변 Evidence가 입증되지는 않는다.

### 11/17 인계 ListBucket 변경의 코드 반영

전달받은 미커밋 diff는 이후 main의 PR #60에 반영됐다. PR #56은 해당 main을 통합하고 회귀 테스트를 추가한다. begin/check/finalize/hold 역할에만
지정 bucket ARN의 `s3:ListBucket` Allow를 추가하며, `StringLike s3:prefix`는
`${evidence_prefix}/*` 하나로 제한한다. 버킷 전체 목록·형제 Prefix·삭제·버전 목록 권한을
이 문장으로 부여하지 않는다. 선택적 Slack Sender·종료 알림 Monitor·2B Reader 권한은 확대하지 않는다.
다른 정책까지 포함한 실제 허용/거부는 별도 AWS 검증 대상이다.

`S3Store.get()`은 GetObject만 호출한다. 명시적 `NoSuchKey`/`404`만 부재로 처리하고,
`AccessDenied`/`403`은 계속 실패로 처리한다. Prefix 조건부 ListBucket의 추가만으로
없는 객체 GET이 404로 바뀌거나 실제 첫 RUN이 성공한다고 입증한 것은 아니다.
실제 IAM 조건 평가·배포 코드/정책·첫 manifest 조회 결과는 별도 읽기 검증/승인된 시험에서 확인한다.
이번 반영에서는 AWS 조회·apply·실행·Slack 전송을 하지 않는다.

VPC/NAT, 상시 EC2, SSM은 만들지 않는다. 현재 함수는 공개 AWS API만 조회하고 DB에 접속하지 않는다.
Argo/Kubernetes 조회 도구는 로컬 별도 도구이며 이 Lambda의 네트워크/RBAC 연결은 아직 없다.
Delivery Adapter는 전용 Evidence prefix 안의 RUN별 보관 입력만 읽는다. 추가 Kubernetes 권한은 부여하지 않는다.
입력 등록·별도 기대 계획·hash/TTL과 active 제한은 [운영 문서](../../../../../runbooks/operations/aws-dr-precheck-executor.md)의 Delivery 연결 절을 따른다.
비용은 호출 수·Standard 상태 전이·Lambda 실행시간·S3/로그 저장량에 따라 발생한다.
예산·알람·Evidence 보존 기간은 배포 전에 합의한다. 이 구성은 비용 견적이나 운영 승인 문서가 아니다.

Lambda timeout 45/150/75/45초, ASL task 60/180/90/60초(각 check 180초), 전체 900초다.
운영 RTO 목표가 아니며 실제 API 지연·권한·오류 복구와 Lambda Linux 런타임을 시험한 뒤 조정한다.
IAM 배포 권한, Lambda Invoke/StartExecution 권한과 승인된 Plan 공급 경로는 별도로 통제해야 한다.
검증 결과 PASS는 Plan 승인이나 DR 전환 승인으로 사용하지 않는다.

## 알림 (선택 구성)

기본 notification_terminal_monitor=false. true이면 이 Standard 머신의 FAILED/TIMED_OUT/ABORTED를 전용 outbox Lambda에 연결하는 계획을 만든다. 실제 Slack Secret/송신기/consumer/DR 승인은 구성하지 않는다. [구현 범위와 후속 작업](../../../../../runbooks/operations/aws-dr-notifications.md)을 먼저 확인한다.
