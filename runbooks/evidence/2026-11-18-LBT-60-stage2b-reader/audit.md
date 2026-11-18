# Reader 인수 결과 게시 감사

## 기준과 범위

LBT-60, 기존 Draft PR56, branch `codex/docs/LBT-60-dr-stage2-preparation`. 게시 전 HEAD `4223f1e654b8e9369d0f3be7fe6c03fc29365aed`, main `2f34902b2c805bd39429ff0e49fd8f725a4f83f5`, PR merge-base `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`을 고정했다. 게시 HEAD는 이 문서를 포함하는 커밋이다. `inventory.json`은 전체 PR 파일과 이번 증분을 구분하며, 전체 선행 구현의 심층 감사는 기존 stage2c-followup/publication-audit 및 그 선행 audit를 계승한다. 이번에는 바뀌지 않은 전체 제품 구현을 새로 독립 재감사/실환경 재실행했다는 주장을 하지 않는다.

개인 PRE_MERGE_AUDIT와 CONTRIBUTING 전체를 확인했다. Jira 본문·관련 최신 댓글11234~11237·첨부10067, Confluence63275012 v11 및 PR 댓글6974465526을 직접 조회했다. 이번 변경은 기록·오프라인 검증·CI뿐이며 HTTP/Connector/Realtime 계약·DB schema·runtime 동작·Terraform 선언은 변경하지 않는다. 기존 정책·개인 자료 접근·원본 작성자의 판정 경계를 따른다. AWS·Slack 호출이나 Jira/Confluence 쓰기는 하지 않는다. GitHub PR 게시만 사용자 지시에 포함된다.

## 수정 전 findings

| ID·심각도 | 수정 전 위치·조건 | 영향·수정·회귀 |
| --- | --- | --- |
| F-STATUS / P2 | HEAD4223f1e `runbooks/operations/aws-dr-stage2c-followup-qa.md` 11~14행과 마지막 문단, PR 본문 현재 인수 표 | Jira11236/11237 인수 후에도 2B/2C 대기로 표시. 현재 상태만 갱신하고 역사적 원본은 보존. 문서·PR을 최신 scoped 결과와 수동 대조 |
| F-BYTES / P2 | HEAD4223f1e `.gitattributes` 끝, 새 폴더 규칙 없음 | autocrlf=true에서 CRCRLF 원본 바이트 변경 가능. 새 폴더에 text/filter/encoding 변환 금지 후 Git index 바이트 및 원본 고정 해시 검사 |

독립 검토에서 F-S2BR-PATH-01/P2 (초안 verify.py19~23/30행의 manifest/semantic 파일 직접 읽기)와 F-S2BR-MANIFEST-01/P2 (23~29행의 completeness/unique 미검사)를 보고받아 사용자에게 수정 전에 알렸다. 모든 읽기에 공통 confined_path를 적용하고 실제 파일 집합과 manifest의 정확 일치·중복 검사를 추가했다. 경로 탈출은 외부 읽기0 Mock과 실제 symlink 가능 환경에서, 목록 누락·중복·미등록 파일은 부정 회귀로 확인한다.

승인 원문·Reader RequestId 누락은 이번에 재현한 제품 결함이 아니라 원본 작성자가 이미 명시한 추적성 공백이다. 원본 필드를 임의로 채우거나 역사적 Writer ID로 대체하지 않는다. 현 검색 범위에서 확인하지 못했다는 제한을 traceability에 남겼다.

## SSOT 추적성

| 요구사항·원문 | 구현·근거 | 오프라인 확인 | 실제 검증·공백 |
| --- | --- | --- | --- |
| Jira11237 Reader2/2 scoped 인수 | raw 결과·jira-11237·역사 manifest/receipt·README | verify.py가 원본 SHA/크기, Bucket/Key/VersionId/역할/크기/해시/AES256 비교 | 희철 Windows11/AWS CLI2.40.2 실행 보고. 이번 작업자는 AWS 재실행 안 함. Reader 실행 PS1 미첨부 |
| 원본 보존 및 추적성 | sources·manifest·.gitattributes | Jira ZIP3756B/SHA 대조, 내부3파일 원본 바이트 복사, index blob 대조 | 다운로드 서버 ZIP 바이트를 확인했으나 독립 S3 원본 다운로드는 아님 |
| 승인·RequestId 확인 | traceability·역사 Writer 기록 | 승인 url/window와 Reader ID null, Writer ID 비대체 확인 | 원문 승인 USER_REPORTED, Reader 호출 메타데이터 부재. Jira 결과 링크를 승인으로 취급하지 않음 |
| Jira11236 현재2C scoped QA | 운영 문서·PR 현재 상태 | 제출 소스4223f1e, FAIL·네 NV·HOLD 대조 | 새 HTTP/SQL 시험 없음; 기존 proxy timeout3와 대상 결속/RPO 미입증 유지 |
| 과대 인수 금지 | 원본 completeStage2bAccepted=false, trace·README | verify.py 안전 경계 비교 | 전체2B 운영 인수·DR 승인·failover/failback 미완료 |

## 실패·보안·수명주기

검사기는 Python 표준 라이브러리로 고정된 로컬 bundle을 읽으며 네트워크/SDK/실행 승인 경로가 없다. manifest 경로가 bundle 밖이면 파일을 읽기 전에 거부한다. 고정 원본 해시로 원본 재직렬화·변조를 검출하고 과거 Writer와 새 Reader ID 혼동을 방지한다. 이는 서비스 보안 경계나 악의적 동시 로컬 파일 교체 방어, 서명 인증 기능이 아니다. mutable manifest만 바꿔 진실성을 보장하지 않으며 원문 Jira/개별 해시와 대조한다.

원본 3파일·역사 JSON·Jira snapshot을 수동 확인했으며 access key/session token/webhook/Secret/State/원본 로그 본문은 없다. 리소스·연결·스레드·재시도·배포·Cleanup은 생성하지 않아 새 수명주기/동시성/멱등성 동작 변경이 없다. 기존 Writer NOT_VERIFIED와 당시 false는 역사적으로 보존한다. 새 schema나 운영 승인 정책을 만들지 않는다.

## 실행 및 두 번째 검토

로컬 재현은 `python verify.py`이며 결과는 `verification.json`에 기록한다. 원본 변경과 전체 인수 오표기, manifest 경로 탈출을 별도 임시 복사본에서 거부하는지 확인한다. 기존 Phase/followup 자료 검사도 재실행하고 기존 실제 AWS 결과는 제출 Evidence로만 비교한다. 제품 전체/실AWS/Browser/DR E2E는 이번에 미실행이다. 새 CI 단계는 Linux/Windows 각각 개별 step으로 실행해 선행 실패가 가려지지 않게 했다. 최종 게시 HEAD CI 결과는 PR 본문에서 연결한다.

독립 reviewer `/root/review_activation_impact`는 최신 Jira/Confluence를 별도 확인했고 최종 staged bundle·원본 바이트·한정 인수·공백·검사기·전체 diff 범위 연결을 검토한다. 최종 결과는 `verification.json`과 PR에 구분해 기록한다. 이 감사는 전체2B/DR 인수나 merge 승인이 아니다.
