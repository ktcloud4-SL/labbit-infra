# Stage 2A 최종 QA 준비 — 실제 읽기 전용 확인

**희철 최종 QA 대기 / 2A-06 BLOCKED / 전체 DR HOLD.** 최종 인수 완료 기록이 아니다.

- tested source `a0d6b6628c0d8561cc4c113f463ef7a81010f6e8`, PR [#56](https://github.com/ktcloud4-SL/labbit-infra/pull/56).
- 관측 2026-11-18 05:30~05:35 UTC, Windows / Terraform 1.15.8 / `admin3`, 계정 `299311846289`.
- 운영 기준 [보존 절차](../../operations/aws-dr-slack-retention.md), [Jira11231](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11231), [Confluence v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813).

## 실제 전체 계획

`raw/plan.log`, `raw/plan-summary.json`, `raw/source.json`을 대조한다. 기존 State의 **관리 8개 모두 no-op**, create/update/delete/read action 0개, Sender 4개 미포함이다. `plan -detailed-exitcode`는 **2**이지만 리소스 변경 때문이 아니라 `trial_resources` 출력의 `lambda_name`을 null로, `sender_provisioned`를 false로 갱신하기 때문이다. 출력 변경도 무변경이라고 표현하지 않는다.

원격 State는 `labbit-tfstate-ktcloud4-sl / osaka/dr-slack-trial/terraform.tfstate / ap-northeast-2`다. 고정 VersionId `G4G65_ZiBV9ldvjnATjfS1zjMbhxk9T2`를 메모리로 조회하여 lineage `ea5d14ba-c37e-b2f4-a681-6c7304acb08d`, serial `6`, 관리 8개 및 원문 SHA256을 확인했다. 계획 전·후·최종 HEAD가 동일하다. 잠금 객체는 전후 명시적 404이며 `-lock=false`로 새 잠금을 만들지 않았다.

**apply·State 쓰기·import/mv/rm·권한/보존 변경·삭제·Secret 값 조회·Slack 전송은 수행하지 않았다.** 분산 잠금 없이 진행했으므로 버전 전후 비교가 모든 동시성을 배제하지는 않는다. 이 계획을 향후 적용하지 않는다.

## 관리 권한·보존·비용

- `slack-app-observation.json`: Samsung Lions `T0BQZ1USPJ7`, Labbit DR Trial `A0CGY10UD7G`의 Collaborators에서 백서빈 등록과 앱 수정·삭제 가능 역할을 직접 읽었다. AWS 운영자 역할로 추정한 정보가 아니다. 개별 Webhook 폐기·URL 대조·전송은 미실행이다. Incoming Webhooks 추가 조회는 확장프로그램 UI로 차단됐으므로 개별 폐기 기능 실측을 주장하지 않는다.
- `retention-decision.json`: 기존 PM 진행 동의/팀 조건을 바탕으로 S3 12/18 09Z, 로그 이벤트 기준 30일, Secret 11/20 재검토·11/27 임시 보존 경계, 담당·비용 재확인을 연결한다. 현재 보존은 유지하고 처분은 별도 승인이다.
- `cost-summary.json`, `raw/cost-*.json`: 11/12~11/18 exclusive UTC, 오사카 3개 서비스의 Estimated UnblendedCost를 서비스·UsageType으로 조회했다. **서비스 전체 합계는 2A 비용이 아니다.** Purpose/Jira Inactive를 재확인했다. 자원별 실제 비용 배부는 NOT_VERIFIED이며 그 한계·담당·11/20 재확인 조건을 QA에 제시한다.
- 로그 30일/1,848 storedBytes, Secret 삭제 예약 없음·AWSCURRENT 동일을 새로 확인했다. 기존 원본 4건의 VersionId/크기/SHA 근거는 [이전 closure](../2026-11-18-LBT-60-stage2a-closure/README.md)를 참조한다. 이번에 원본 바이트를 다시 다운로드하거나 2B 독립 Reader를 대신 수행하지 않았다.

## 최종 QA 요청 범위

1. 검토 HEAD에서 Terraform main.tf가 tested source SHA와 같은지, 전체 8개 no-op/출력만 변경/고정 State 버전이 일치하는지 확인.
2. 기존 12개 KEEP7/HOLD1/삭제4 처리, 보존 UTC·담당·PM 근거 및 Secret 보존/재사용 검토 방침을 대조.
3. 서비스별 비용과 2A 비용을 분리한 배부 한계·USD 1 관리 목표·재확인 일정의 수용 여부를 기록. 조회를 확정 청구액 또는 실제 하드캡으로 해석하지 않음.
4. 수용 후 희철이 2A-06 최종 인수 여부 기록. 2B 지정 VersionId 독립 Reader와 2C 통합 인수는 각각 별도.

`REQUIRED_SETTINGS / RUNTIME_PROVENANCE / SERVICE_FUNCTIONS / SINGLE_WRITER = NOT_VERIFIED`, `execution_gate=HOLD`, `recovery_authorized=false` 유지.

## 재현과 자료 제한

소스/정확한 비민감 입력은 `raw/source.json`, 명령·시각·exit code는 `raw/*-receipt.json`에 있다. 사용자 전용 ignored 작업 폴더의 절대 경로는 재현 시 새 경로로 바꾼다. backend에는 위 bucket/key/region, `encrypt=true`, `use_lockfile=true`를 사용한다. 실제 실행 시 별도 새 작업창과 인증·동시 작업 확인이 필요하다.

실행 순서: STS → State/lock HEAD → 별도 TF_DATA_DIR에서 `terraform init -input=false -lockfile=readonly -backend-config=<backend.hcl>` → 정확한 보존 입력으로 **전체** `terraform plan -input=false -lock=false -refresh=true -detailed-exitcode -var-file=<input.json> -out=<private.plan>` → `terraform show -json <private.plan>`에서 자원 actions만 추출 → State/lock 재조회 → 고정 State VersionId GET을 메모리에서 파싱해 lineage/serial/주소/SHA만 기록.

전체 State 원문·전체 plan JSON·plan 바이너리·인증정보는 Git에 포함하지 않는다. 이 자료의 SHA는 제한된 로컬 원본과의 연결이며 독립 재실행 증명이 아니다. `validate.py`는 게시 자료의 해시·actions·비용 합계·안전 경계를 **오프라인** 검사한다. 기존 a0d6b66 CI의 Mock 15개와 이번 실제 refresh plan을 구분하며 문서 변경에 새로운 AWS 변경 시험을 요구하지 않는다.
