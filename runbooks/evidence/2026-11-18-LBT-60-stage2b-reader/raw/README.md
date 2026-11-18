# LBT-60 Stage 2B · 독립 Reader QA Evidence (2026-11-18)

- 판정: `PASS_SCOPED_READER_2_OF_2` (Archive/Synthetic 지정 원본 두 건 한정)
- 운영자 수행: Windows 11, PowerShell 5.1, AWS CLI 2.40.2, `labbit-admin5`, 계정 `299311846289`, 리전 `ap-northeast-3`
- 사용자 제출 실행 결과 시각: `2026-11-18T09:16:47Z`~`2026-11-18T09:16:56Z` (18:16 KST)
- 핵심 검증: QA Reader assumed-role, IAM RoleId와 STS UserId 일치, VersionId, 실제 다운로드한 바이트 SHA256·크기, SSE-S3 AES256 (각 2/2 PASS)
- **원본 결과 파일 SHA256:** `0501bac6ca3d48b49ae2559056eb0c9e4fef51d0ed708fe911e9c780f335e40e`; 3955 bytes
- 비교 근거: 2026-11-13 인계 ZIP 내 8개 파일 해시/바이트 검증 및 Archive Manifest, Synthetic Receipt와 일치
- Jira: https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11237
- PR: https://github.com/ktcloud4-SL/labbit-infra/pull/56#issuecomment-6974465526

## 인수 경계

- 운영자가 제공한 로컬 AWS CLI 실행 보고 JSON을 확인한 증거다. 작성 보조자가 별도로 AWS를 재조회하거나 AWS 공식 서명으로 진위를 입증한 것은 아니다.
- PM 승인 자체는 운영자 보고에 근거하며 승인 원문 링크/실제 UTC 승인작업창, AWS S3 RequestId는 포함되지 않았다.
- 이 ZIP에는 원본 S3 객체 바이트, AWS 자격증명/세션토큰, CloudWatch 로그 원문이 없다.
- **전체 Stage 2B 완료가 아니다.** `completeStage2bAccepted=false`; DR 4 Gate NOT_VERIFIED, `drExecutionGate=HOLD`, `recoveryAuthorized=false` 유지.
- 원본 JSON 바이트를 그대로 보관했다. 편집/수정 시 SHA256 검증은 별도로 해야 한다.
