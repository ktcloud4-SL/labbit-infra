# 이번 시험 종료 후 AWS 종료 시 보존 항목

사용자가 직접 환경을 내릴 예정이며, 여기서는 추가 AWS 조회·변경·삭제를 수행하지 않는다. 실제 종료 명령이나 core 인프라 종료 승인서는 아니다.

## 일괄 destroy 대상에서 분리

- **2B Evidence 저장소 전체와 접근 경로:** `labbit-osaka-dr-evidence-299311846289-trial01`, 버전·암호화·공개 차단·소유권·버킷 정책 및 관련 Writer/QA 역할. 최소 원본 보존과 admin5 독립 QA에 필요하다. 현재 16개 관리 자원은 이번 종료에서 유지하는 안이다. IAM 역할 자체의 상시 실행료는 없으며 저장·요청료 정산은 별도다.
- 별도 Terraform root `aws/terraform/environments/osaka/dr-evidence-storage`, backend `labbit-tfstate-ktcloud4-sl` / `osaka/dr-evidence-storage/terraform.tfstate`와 버전은 보존한다. `enable_archive=false`·trial/collection ID 변경·trust 변경·destroy는 시험 정지 스위치가 아니다.
- **기존 2A 원본:** `labbit-osaka-dr-slack-299311846289-trial01` 및 보호 설정과 `/aws/lambda/labbit-dr-slack-trial-sender` 로그 그룹은 기존 KEEP 제안대로 유지한다. Sender Lambda 등4개 DELETE_PROPOSAL, Webhook Secret HOLD_FOR_QA는 최종 승인 전 상태이며 이 문서로 삭제 승인하지 않는다. Secret 삭제와 Slack Webhook 폐기는 별개다.
- **Terraform backend 공용 버킷** 자체와 다른 팀 state를 삭제하지 않는다. core 서비스 종료 여부는 이번 합성 시험과 별도다.

## 로컬 보존

- `.local/stage2b-live-20261113-admin5/` 실제 Archive/배포/권한 Evidence와 원본 Manifest.
- `.local/stage2b-synthetic-live-20261113-01/` 이번 합성 시험 원본·개별 INTENT/RESULT·SHA.
- `C:/Users/user/AppData/Local/LabbitDrEvidence/cw-20261113-01-collector` 및 `cw-20261113-01-writer` DPAPI Journal. Windows 현재 사용자 보호이므로 폴더 복사만으로 다른 PC에서 복호화가 보장되지 않는다. 원격 S3 원본과 현재 Windows 사용자 환경을 유지한다.
- 이 QA 인계 패킷에는 원본 CloudWatch 내용·credentials가 없다. 원본 로그/평문 package/credential을 Git에 추가하지 않는다.

## 종료 시점 상태

Archive Collector/Writer와 합성 보관 시험은 제한 범위 PASS_SCOPED, admin5 독립 원격 조회와 2A-06 비용·보존 인수는 미완료. 2C Lambda/SFN 통합과 반자동 DR 실환경 실행은 다음 기동 이후다. 기존4개 NOT_VERIFIED와 전체 HOLD 유지.

현재 최종 관측에서 Sender 전송 false, CloudWatch retention30이었다. 이 문서 작성 중 추가 AWS Readback은 하지 않았다. 최종 실제 자원 상태와 종료된 자원 목록은 실제 종료 작업에서 별도 확인해야 한다.

Archive 보존 하한 2026-12-13T07:45:20Z, 합성 보존 하한 2026-12-13T08:02:44.869184Z. 이는 수동 보존 조건이며 자동 만료·관리자 삭제 방지/WORM은 아니다. QA 미완료이면 정리하지 않고7일 단위 재검토한다.
