# Stage 2B 독립 Reader 2건 인수 결과

[희철 QA #11237](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11237)의 **PASS_SCOPED_READER_2_OF_2**를 반영한다. 희철의 Windows/admin5에서 2026-11-18 09:16:47~09:16:56 UTC에 실행한 지정 버전 읽기 결과다. 이번 게시 작업은 기존 Jira 첨부를 내려받아 오프라인으로 비교했으며 AWS를 호출하지 않았다.

| 대상 | 지정 VersionId | 크기 | SHA256 | 결과 |
| --- | --- | --- | --- | --- |
| CloudWatch Archive | `DioUjQ7yeoa0oKMI2PrOnHIYgX1kkUBk` | 26,449B | `4c86b4c04fd5ff6fe718e181727dc5a26588eb86480aceefd01ee43888107f76` | 역할·버전·크기·SHA256·AES256 일치 |
| Synthetic Evidence | `4x.NNaLbAyvV.pSbL93_1frJywTF4xtI` | 299B | `f6653ed09ac89fbfd2fb72c566e9343524699f40ce38fa5c6b32f376dc4c0d2c` | 역할·버전·크기·SHA256·AES256 일치 |

Bucket·Key·Reader ARN·관측 UTC는 [원본 JSON](raw/LBT60_Stage2B_QA_Result.json)에 있다. 원본 3개 파일은 Jira 첨부10067의 ZIP 내부 바이트 그대로이며 재직렬화하지 않았다. [sources.json](sources.json)은 다운로드 ZIP 해시와 로컬 역사 자료의 출처를 구분한다. 역사 자료의 `independent_qa_verified=false` 등 당시 값도 바꾸지 않았다.

## 빠진 추적 정보

| 항목 | 기존 기록 확인 결과 | 다음 처리 |
| --- | --- | --- |
| 11/18 Archive/Synthetic Reader S3 RequestId | 두 건 모두 찾지 못함 | 희철이 보유한 당시 CLI 응답 메타데이터/제한된 실행 기록에서 확인 가능하면 별도 보완 |
| 해당 실행의 PM 승인 원문 링크·승인 UTC 작업창 | 사용자 보고만 있음; 원문 확인 못함 | 희철/승인자가 보유한 원문 permalink·작업창 확인. 실제 실행 시각이나 로컬 제한시간을 승인 작업창으로 대체하지 않음 |

[traceability.json](traceability.json)에 검색 범위·한계와 null 필드를 남겼다. `#11237`은 QA 결과 링크이며 승인 원문이 아니다. `#11231`의 2A 정책 동의와 `#11234`의 역할 분담도 이번 2B 실행 승인으로 대체하지 않는다. 11/13 Writer의 S3 RequestId는 별도 역사 자료로만 보관하며 11/18 Reader의 요청 ID로 쓰지 않는다. STS 요청 ID와 S3 요청 ID도 구분한다. 빠진 ID를 얻기 위한 AWS 재조회는 하지 않는다.

## 인수 범위와 재현

이번 인수는 지정 원본 2건 Reader Readback에 한정된다. `completeStage2bAccepted=false`, 기존 ReplicaLag 정책 FAIL, 필수 네 가지 NOT_VERIFIED, 전체 HOLD 및 복구 미승인을 유지한다. 비서울 접근은 운영자 Windows PC 경로라고 보고된 것이며 실제 서울 장애 실험은 아니다. 원본 실행 PowerShell 코드는 첨부되지 않았고, 이번 검사는 그 코드나 AWS 결과의 독립 재실행을 대신하지 않는다.

서빈은 자료·추적 정보 보완을, 희철은 인수 기준 대조와 최종 scoped QA를 담당한다. 전체 2B 운영 인수는 합의된 보관·권한·보존 기준과 남은 추적성 항목을 대조한 최종 판단이며 새 개발 단계를 의미하지 않는다.

Python 표준 라이브러리만 사용해 이 폴더에서 `python verify.py`를 실행한다. manifest는 전송/바이트 변화 검출용이며 서명이나 독립 보관 인증이 아니다. 원본 JSON의 PASS 플래그와 역사적 VersionId·크기·SHA256를 비교하고, 미확인 필드를 거짓 완료로 바꾸지 않았는지 확인한다. 실제 AWS·Slack 검증은 실행하지 않는다.

입력 경계 회귀는 같은 폴더에서 `python -m unittest -v test_verify.py`로 실행한다. 실제 symlink 검사는 호스트 권한이 없으면 SKIP하며, 세 입력 경로의 외부 읽기 차단은 Mock으로도 별도 확인한다.
