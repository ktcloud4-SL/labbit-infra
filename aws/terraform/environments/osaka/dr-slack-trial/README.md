# Slack 단독 시험 — Stage 2A 보존 구성

## 2026-11-18 현재 기준

11/13 삭제한 Sender Lambda·Event Invoke Config·IAM Role·Inline Policy 4개를 기본 입력으로 다시 생성하지 않는다.
기존 S3 및 보호 설정 6개·CloudWatch LogGroup·Secret의 **8개 주소는 그대로 유지**한다.
[보존·정리 절차](../../../../../runbooks/operations/aws-dr-slack-retention.md)의 적용 전 Gate를 우선한다.

| 모드 | 입력 | 선언되는 자원 |
| --- | --- | --- |
| 미생성 기본값 | `provision_trial=false`, `provision_sender=false`, `enable_delivery=false` | 0개. 기존 자원 정리 스위치가 아님 |
| 기존 2A 보존 | `provision_trial=true`, `provision_sender=false`, `enable_delivery=false`, `log_retention_days=30` | 보존 8개. ZIP 불필요, Sender 4개 없음 |
| 별도 승인 후 Sender 재배포 | `provision_trial=true`, `provision_sender=true`, `enable_delivery=false` | 기존 보존 8개 + Sender 4개. 검증된 SDK ZIP 필수 |
| 별도 전송 활성화 | 위 Sender 모드에서 `enable_delivery=true` | 실제 호출·전송 승인은 별도. 자동 trigger 없음 |

`provision_sender=false`는 IAM·Lambda 생성/삭제 계획에 영향을 주는 인프라 설정이다.
Sender가 존재하는 다른 State에 적용하면 삭제 계획이 생길 수 있으므로 자동 적용하지 않는다.
과거 tfvars에 새 옵션이 없어도 기본 false가 적용되며, 과거 7일 로그 입력은 보존 모드에서 거부한다.
기존 버킷 `force_destroy=false`·`prevent_destroy=true`, Secret `recovery_window_in_days=30`·`prevent_destroy=true`를 유지한다.
7일 Secret 삭제 예약은 확정하거나 구현하지 않았다. 값/버전은 Terraform으로 조회·입력·출력하지 않는다.
보존 모드 출력은 `lambda_name=null`, `sender_provisioned=false`이며 다른 출력 키는 유지한다.

이번 시험은 **Mock만 사용**하며 원격 State/AWS 조회·실제 plan/apply·Slack 전송은 하지 않는다.
별도 승인 작업창에서 최신 State와 정확한 입력으로 전체 실제 계획의 **리소스 0추가/0변경/0삭제**를 확인해야 한다.
출력의 Lambda null/새 플래그 갱신은 자원 변경과 구분한다. 그 전까지 apply 동결을 유지한다.
**2A-06 BLOCKED / 4 NOT_VERIFIED / DR HOLD** 유지.

## 11/11~11/12 배포 이력

아래는 당시 생성용 절차다. 현재 실행안은 위 모드 표와 최신 보존 절차를 따른다.

2026-11-12 후속 사용자 승인으로 배포·단독 Slack 시험을 수행하고 전송을 다시 비활성화했다.
[실행 결과·Evidence 및 인수 대기 항목](../../../../../runbooks/evidence/2026-11-12-LBT-60-slack-live-trial/README.md)을 확인한다.
아래는 2026-11-11 배포 전 검토 기준이며 현재 기본값과 구분한다.

작성 당시 실제 생성/apply/권한 변경/Secret 값 등록/전송은 수행하지 않았다.
이 root는 기존 `dr-precheck` root와 다른 state를 사용한다. Step Functions나 사전점검 Lambda4개를 생성하지 않는다.

- 기본 `provision_trial=false`: managed resource0개.
- 생성안 `provision_trial=true, enable_delivery=false`: 전송 비활성 상태의 새12개 리소스.
- 후속 `enable_delivery=true`: 별도 승인 후 전송 기능만 활성화. 이 설정 자체가 메시지를 전송하지 않는다.
- URL은 Terraform 입력/출력/state에 넣지 않는다. Secret 메타데이터만 생성하며 값은 별도로 등록한다.

[변경 리소스·권한·실제 입력 후보·시험/정리 절차](../../../../../runbooks/operations/aws-dr-slack-trial.md)를 먼저 확인한다.
`terraform.tfvars.example`은 합성 계정의 예시다. `backend.hcl.example`은 별도 state 키 제안이며 운영 승인/접근 확인이 아니다.
기존 서울 Secret/IAM/GitOps와 기존 DR root의 state는 인수하거나 수정하지 않는다.

## 오프라인 재현

저장소 루트에서 pinned SDK를 준비하고 **새 파일명**으로 SDK/코드 ZIP을 만든다.
표준 CI는 `scripts/package_dr_precheck.py`로 `.local/deployment-sdk.zip`과 코드 전용 ZIP을 생성한 다음 아래를 실행한다.
로컬에 같은 이름의 과거 ZIP이 있으면 덮어쓰지 말고 새 ZIP과 test fixture의 경로를 사용한다.
packager는 `--output` 중복 생성을 거부한다. tests의 코드 전용 ZIP 부정 사례도 유지한다.

```sh
terraform -chdir=aws/terraform/environments/osaka/dr-slack-trial init -backend=false -input=false -lockfile=readonly
terraform -chdir=aws/terraform/environments/osaka/dr-slack-trial fmt -check -recursive
terraform -chdir=aws/terraform/environments/osaka/dr-slack-trial validate
terraform -chdir=aws/terraform/environments/osaka/dr-slack-trial test -no-color
```

`offline.tftest.hcl`은 `command=plan`과 `mock_provider "aws"`만 사용한다.
추가 `retention.tftest.hcl`은 합성 Mock State에 보존8개를 생성한 뒤 동일 입력의 계획을 확인한다.
Mock apply는 실제 AWS apply가 아니며 backend도 연결하지 않는다.
init은 로컬 provider 패키지 준비이며 backend를 비활성화한다. 실제 AWS plan/apply가 아니다.
기본0개/ZIP 없는 보존8개/명시 Sender/전송 guard/보존·암호화·공개차단/최소권한과 잘못된 입력·코드ZIP 거부를 확인한다.

`provision_trial=false`는 생성 후 정리 스위치가 아니다. 이미 생성했다면 버킷/Secret의 prevent_destroy가 삭제를 막는다.
시험 중지는 `enable_delivery=false`로 하고, compute 정리와 데이터/Secret 보존·폐기는 별도 변경으로 검토한다.
