# Slack 단독 시험 — 배포 구성과 검토 기록

2026-11-12 후속 사용자 승인으로 배포·단독 Slack 시험을 수행하고 전송을 다시 비활성화했다.
[실행 결과·Evidence 및 인수 대기 항목](../../../../../runbooks/evidence/2026-11-12-LBT-60-slack-live-trial/README.md)을 확인한다.
아래는 2026-11-11 배포 전 검토 기준이다. 기본값과 Terraform 구현은 변경하지 않았다.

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

시험 파일은 모든 run에서 `command=plan`과 `mock_provider "aws"`만 사용한다.
init은 로컬 provider 패키지 준비이며 backend를 비활성화한다. 실제 AWS plan/apply가 아니다.
기본0개/전송비활성/보존·암호화·공개차단/단일Secret3등급/최소권한과 잘못된 입력·코드ZIP 거부를8개 run으로 확인한다.

`provision_trial=false`는 생성 후 정리 스위치가 아니다. 이미 생성했다면 버킷/Secret의 prevent_destroy가 삭제를 막는다.
시험 중지는 `enable_delivery=false`로 하고, compute 정리와 데이터/Secret 보존·폐기는 별도 변경으로 검토한다.
