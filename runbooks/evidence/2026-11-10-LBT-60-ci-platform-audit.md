# LBT-60 · Terraform Linux provider lock 후속 Audit

2026-11-10, base `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`,
tested start HEAD `9d254a6c3caaea54dfc7f7fad9c0a47e64f5c8a0` + 후속 변경.
PRE_MERGE_AUDIT·CONTRIBUTING과 앞선 계약v9/Jira11179/D-24v13 검토 범위를 유지한다.
업무 계약·Lambda/ASL/판정·IAM 정책·프로비저닝 값은 변경하지 않았다.

## 수정 전 finding과 처리

**R7 / P2**, `aws/terraform/environments/osaka/dr-precheck/.terraform.lock.hcl:8`, HEAD 9d254a6.
[CI #42775662367](https://github.com/ktcloud4-SL/labbit-infra/actions/runs/42775662367), job129693464283에서
Linux Python177/138·예제4·SDK ZIP 빌드는 PASS였지만, Terraform readonly init 이후
validate가 cached provider checksum mismatch로 실패했다. lock에는 Windows extracted package의 h1만 있었다.
이는 로컬 Windows 검증만으로 Linux provider 재현성을 확인할 수 없었던 공백이다.
사용자에게 원인·파일·영향과 수정 방향을 보고한 뒤 공식 Terraform 명령으로 갱신했다.

```sh
terraform providers lock -platform=windows_amd64 -platform=linux_amd64
```

명령 exit0, Windows/Linux package 둘 다 HashiCorp 서명 확인 후 Linux h1 한 줄을 추가했다.
기존 provider 버전5.100.0·모든 기존 체크섬은 유지한다. 수동으로 검증을 무시하거나 lock을 삭제하지 않았다.
README에 플랫폼 해시 갱신 절차도 추가했다.

| 요구사항·영향 경계 | 변경 | 실제 검증 | 한계 |
| --- | --- | --- | --- |
| Windows/Linux 동일 provider version과 신뢰 해시 | lock h1 한 줄 및 README 두 줄 | 공식 providers lock 플랫폼2개 서명/추가 checksum, Windows fmt/validate/mock3 PASS | 최종 Linux 실행은 새 CI로 확인 |
| 실행기/HOLD/읽기 IAM·runtime 유지 | 코드·ASL·IAM·입력·테스트 변경 없음 | 이전 Windows177 및 Linux177/138/예제4의 source와 동일 대조 | 실제 AWS 미실행 유지 |
| 과거 실패/증거 보존 | 신규 Audit/validation만 추가 | 기존13개 역사 Evidence HEAD와 바이트 동일, 전체 누적75파일/해시74개 대조 | 과거 CI 실패는 소급 PASS 처리하지 않음 |

기존 expansion/CI-YAML 기록은 수정하지 않았다. 새 기록의 정확한 파일 목록·해시와
실행 로그·실패 URL·서명 관측은 동명 validation에 있다. 전체 diff 검토는 이전 두 Audit를 포함한다.
실제 적용되는 실패·보안·재시도·소유권·수명주기 경계는 앞선 Audit와 같으며 checksum 검증을 약화하지 않았다.
읽기 전용 프로필이나 AWS 자격 증명을 사용하지 않고 HashiCorp 공개 package 검증·Mock만 실행했다.
독립 reviewer `/root/review_target_identity`가 이전 실패 원문, 플랫폼 잠금과 현재 코드 불변성,
Windows 검증·새 산출물 해시를 별도 확인한다. 새 Linux CI는 push 후 별도로 확인한다.

이 범위는 기존 Draft PR의 CI 재현성 보완이다. 운영 배포·실제 AWS/RDS/CloudWatch/Argo/S3/IAM/ASL/DR
검증 및 LBT-60 전체 완료 판정은 아니다. 모든 결과가 PASS여도 HOLD를 유지한다.
