# LBT-60 · CI YAML 후속 Audit

2026-11-10. base `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`,
tested start HEAD `bfd6bdec7650bd0383a01fc2cccc5a423fb5dd9e` + 후속 변경.
기존 expansion Audit/validation은 당시 기록으로 그대로 보존한다.
`PRE_MERGE_AUDIT.md`·CONTRIBUTING의 절차를 동일하게 적용한다.
최신 SSOT는 앞선 Audit의 계약v9/Jira11179/D-24v13이며 변경된 업무 계약이 없다.
전체 누적 diff는 기존71파일 + 이 후속 Audit/validation 2개다. 파일별 해시는 동명 validation을 따른다.

## 수정 전 finding과 처리

**R6 / P2**, `.github/workflows/dr-preflight-contract-offline.yml:34`, HEAD bfd6bdec.
`run: python ... --only-binary=:all: --no-compile ...`의 colon+space가 YAML plain scalar와 충돌한다.
로컬 PyYAML `safe_load`에서 `ScannerError: mapping values are not allowed here`를 재현했다.
[GitHub Actions #42775350309](https://github.com/ktcloud4-SL/labbit-infra/actions/runs/42775350309)는
job 시작 전에 failure였다. 로컬 unit/Mock PASS와 workflow 구성 유효성은 별개였으며 이 구문 확인을 놓쳤다.
사용자에게 파일·라인·영향·회귀 방향을 보고한 뒤 block scalar `run: |`로 수정했다.

| 요구사항 | 구현/영향 경계 | 회귀와 실제 결과 | 남은 경계 |
| --- | --- | --- | --- |
| clean CI에서 고정 SDK 설치 후 기존 검증 수행 | workflow SDK 설치 step을 block scalar로 변경; 명령 자체는 동일 | `PackageTests.test_ci_workflow_parses_and_run_commands_are_strings`, 전체177 PASS/skip0 | 실제 GitHub runner 결과는 push 후 별도 확인 |
| 실패 재현·증거 보존 | 기존 expansion audit/validation와 runtime bytes 유지 | 신규2파일 제외 모든 runtime/Terraform/기존11개 Evidence 변경 없음 대조 | 176 PASS는 이전 기록, 현행177과 구분 |
| 모든 PASS도 HOLD, 실제 AWS 제외 | runtime/ASL/IAM 변경 없음 | 기존 Fake/Stubber/HOLD·138 판정·예제4·Terraform3 결과와 source 동일 | 실제 AWS/Argo/배포/DR 미실행 유지 |

검토 변경은 workflow 3줄과 package 테스트 7줄, 후속 Evidence 두 파일뿐이다.
파서 시험은 workflow를 실제 YAML로 읽어 jobs/steps/run 문자열을 확인한다.
기존 176개 시험에 새 구문 회귀 1개를 추가했고 전체177개를 실행했다.
인수138·예제4·Terraform3은 원문 결과를 앞선 validation에서 대조했다. 해당 소스는 바뀌지 않아 반복하지 않았다.
Lambda 배포 ZIP의 runtime/member 해시도 이전 검증과 동일하다. 실행기·재시도·소유권·보안·자원 수명주기에는 변경이 없다.

독립 reviewer `/root/review_target_identity`에게 재현·수정 diff와 누적 기준을 전달해
workflow parse와 새 package suite 및 소스/기록 대조를 별도 검토받는다.
관련 code/config의 실제 AWS·Linux Lambda·IAM/S3/ASL/Argo/전체DR 미검증은 이전과 동일하다.
이 후속 수정은 같은 Draft PR의 오프라인 검증 경로 복구이며 운영 배포나 LBT-60 전체 완료가 아니다.
