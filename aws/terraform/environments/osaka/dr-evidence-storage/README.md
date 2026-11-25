# Stage 2B · 전용 DR Evidence 저장소

독립 S3/IAM root다. 기본 `provision_storage=false`에서 관리 리소스는 0개다.
코드 구현·오프라인 Mock 검증 범위이며 실제 AWS 배포/쓰기·2B 인수·DR 승인을 뜻하지 않는다.
[설계/배포안](../../../../../runbooks/operations/aws-dr-evidence-storage-deployment.md)과
[정적 시험 Plan](../../../../../runbooks/inputs/dr-stage2b-storage.plan.json)을 함께 검토한다.

[보관 시험 도구](../../../../../runbooks/operations/aws-dr-evidence-storage-tool.md)는 별도 메모리 모의 CLI다.
writer의 현재 버전 조회와 QA의 VersionId 고정 조회를 분리했으며 실제 AWS 호출/업로드는 제공하지 않는다.

## 생성 범위

Archive 후속 구성은 [전용 실행안](../../../../../runbooks/operations/aws-dr-cloudwatch-archive-execution.md)과
[비실행 제안 입력](../../../../../runbooks/inputs/dr-cloudwatch-archive-execution.proposal.json)을 따른다.
`enable_archive=false`가 기본이며, 별도 opt-in하면 같은 새 전용 버킷에 Collector/Writer/QA의 역할·정책 **6개**를 추가한다.
따라서 저장소만10개, 저장소+Archive16개다. Archive는 `cloudwatch-archive/<archive_id>/<collection_id>/`로 분리하며
합성 역할·기존 Slack Sender 권한을 확대하지 않는다. 실제 수집·업로드·retention 변경 기능은 만들지 않는다.
Archive QA는 지정 버전 읽기만, 선택 inventory는 정확한 prefix만 허용한다. 일반 역할의 삭제/범위 밖 권한은 명시적 Deny다.
정확한 trust·승인 참조는 별도 입력하며 QA와 실행자 trust는 겹칠 수 없다. 승인 문자열은 진짜 승인 확인을 대신하지 않는다.
archive ID/collection 변경·opt-out은 역할/접근 경로 제거를 유발할 수 있어 보존 중 종료 절차로 사용하지 않는다.

명시적 생성 입력과 승인 참조를 채운 경우 S3 6개와 IAM 4개를 계획한다.

- S3: 새 전용 bucket, 공개차단4종, BucketOwnerEnforced, Versioning, SSE-S3/AES256, TLS/조건부 생성 bucket policy.
- IAM: 정확한 같은 계정 IAM user/role만 trust하는 writer/QA reader와 각각의 inline policy.
  서로 겹치는 trust 집합·account root·STS session·wildcard·타 계정은 입력 검증에서 거부한다.
- writer는 고정 Trial prefix의 조건부 PutObject 및 GetObject 재확인만, QA는 GetObject/GetObjectVersion만 허용한다.
  `enable_qa_inventory=true`일 때만 정확한 prefix 조건의 ListBucketVersions를 추가한다.
- KMS/Secret/Lambda/SFN/CloudWatch/Budgets/Lifecycle/Object Lock·업로드·삭제 도구·자동 배포는 없다.
  기존 2A/consumer root와 state를 합치거나 기존 AWS 설정을 참조/변경하지 않는다.

`safety` 출력은 4개 NOT_VERIFIED/HOLD를 유지하는 설계 설명이다. 월5 USD와 최소30일은 운영 절차의
기준이며 청구 차단·시간 기반 삭제 방지 기능이 아니다. IAM role trust 분리는 동일 사용자가 상위 관리자 권한으로
두 역할에 접근하는 상황까지 막지 않는다. 실제 승인은 사람과 원본 근거로 확인한다.

## 오프라인 재현

Terraform1.15.x, AWS provider5.100.0 lock을 사용한다. 아래 `test`의 모든 run은 `command=plan`,
`mock_provider "aws"`다. AWS 자격증명·STS·S3 backend·실제 AWS 계정 API를 사용하지 않는다.
최초 init은 provider registry 다운로드가 필요할 수 있다.

```powershell
terraform -chdir=aws/terraform/environments/osaka/dr-evidence-storage fmt -check -recursive
terraform -chdir=aws/terraform/environments/osaka/dr-evidence-storage init -backend=false -input=false -lockfile=readonly
terraform -chdir=aws/terraform/environments/osaka/dr-evidence-storage validate
terraform -chdir=aws/terraform/environments/osaka/dr-evidence-storage test -no-color
```

실제 backend 초기화 이력이 없는 새 checkout에서 위 명령을 사용한다. CI도 별도 새 root에서 동일하게 실행한다.
`terraform plan/apply`를 직접 실행하는 것은 위 오프라인 시험 명령이 아니며, 기본false여도 real provider 초기화/조회를
시도할 수 있다. credentials 없이 호출하지 않는다는 보장은 **Mock test 경로**에 한정된다.

Mock42개(기존22+Archive20)는 생성 수/입력 거부·trust·prefix·IAM action/condition·보호 설정을 검사한다.
S3 실제 조건부 쓰기/복제/원본 무결성·IAM/SCP/Boundary의 실제 효과·버킷 이름 가용성·서울 비의존 접근은 미검증이다.

## 적용 전 별도 확정할 입력

`terraform.tfvars.example`은 자동 로딩되지 않는 비생성 예제다. 실제 값·실행 승인은 들어 있지 않다.

| 입력 | 조건 |
| --- | --- |
| account_id | 계정299311846289만 허용, 리전은 Osaka로 고정 |
| evidence_bucket_name | 새 전용 `labbit-osaka-dr-evidence-299311846289[-suffix]`, 가용성·소유권 확인 |
| trial_id | 새1~32자 lowercase ID. prefix는 `dr-precheck/storage-trial/ID`로 자동 제한 |
| writer/qa_reader_principal_arns | 실제 역할/사용자 ARN 및 양측 AssumeRole 권한·Owner 수락·SCP/Boundary 확인 |
| approval_references | 생성, 역할 담당 수락, 예산/보존 승인 참조. 비어 있으면 생성 계획 거부 |
| 독립 state/backend | 새 미사용 key와 승인된 backend·소유권·잠금 방식. 기존2A/2C state 재사용 금지 |

문자열을 채우는 것은 실제 승인을 검증하는 보안 장치가 아니다. trust는 정확한 Principal만 허용하지만
MFA/ExternalId/permissions boundary·세션 조건 요구는 실제 팀 환경을 확인해 별도 결정한다.
실제 정책 적용·합성 쓰기·부정 시험·2C consumer 연결은 각각 승인된 범위에서 수행한다.

## 보존·종료·변경 위험

S3 6개 자원에 prevent_destroy, bucket에 force_destroy=false를 적용했다. 자동 만료나 삭제 권한은 주지 않는다.
`provision_storage=false` 전환이나 `destroy`는 배포 후 중지/정리 수단이 아니며 destroy guard에 걸린다.
HCL 자체를 제거하거나 관리자 권한으로 직접 수정하는 것까지 막지 못하므로 WORM을 주장하지 않는다.

최신 버전 생성부터 최소30일, QA 인수·최종 정리 승인까지 원본을 보존하고 QA 대기는7일마다 검토한다.
필요한 기존 실행 로그는7일 만료 전에 별도로 내보낸다. 이 root는 로그 그룹을 만들지 않는다.
정리는 전체 닫힌 Trial 단위로 하며 claim/result 선삭제 금지·writer 경로 종료·전체 버전/삭제 마커 목록·비용을 확인한다.

이 root는 한 Trial의 권한 범위를 관리한다. **trial_id 변경은 역할 교체 및 prefix 권한 이동**이고
기존 Trial 원본 읽기 권한을 잃을 수 있다. QA/보존 인수 없이 재사용하거나 시험 ID를 회전시키지 않는다.
후속 Trial의 state/root 분리 또는 다중 Trial 지원은 별도 설계가 필요하다.
버킷 이름 변경·root 제거·보호 설정 삭제도 평상시 종료 절차로 사용하지 않는다.
