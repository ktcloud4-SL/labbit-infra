# LBT-60 Draft PR 발행 전 최종 대조

2026-11-10 KST. 사용자가 지금까지의 작업을 Draft PR로 게시하도록 명시적으로 요청했다.
이 기록은 기존 세 Audit/validation 시점 이후의 발행 점검이다. 실제 DR·배포 승인은 아니다.

## 기준·전체 범위·최신 원문

- base `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`, 최신 origin/main fetch 후 일치 확인.
- 브랜치 `codex/feat/LBT-60-dr-precheck-executor`.
- 기존 신규 21개 파일 전체는 `2026-11-10-LBT-60-target-identity-audit.md`의 목록·목적·추적성·실패 분석을 따른다.
  해당 validation의 소스 15개, 역사 기록 4개 및 Audit SHA256을 다시 실제 바이트와 대조했다. 변경 없음.
- 추가 변경은 `.gitattributes` 및 본 발행 Audit 두 개다. 최종 PR 전체 범위는 **23파일**이다.
- 사용자 PRE_MERGE_AUDIT 전체, CONTRIBUTING 및 PR template을 다시 읽었다.
- Confluence [60850179 v9](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179)는 변화 없음.
- [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 최신 댓글 #11175,
  updated `2026-11-10T15:11:30.090+0900`를 추가 확인했다.
  개인 판정기의 공통 Target 7필드/Source ARN 계정 정합성 보완 및 138개 합성 시험 기록이다.
  희철님 소스와 관측 schema 매핑은 여전히 인수 전이며 이번 PR의 운영 완료 근거로 삼지 않는다.
  이번 TARGET_IDENTITY 함수는 Source ARN 복제 관계를 판정하지 않는다.
  기존 실행기의 Source ARN 계정 교차 검증/판정기 입력 정합성은 실제 Adapter 인수 시 확인할 후속 범위다.

## 수정 전 finding

| ID·심각도 | 위치·재현 | 영향·근거 | 조치·회귀 |
| --- | --- | --- | --- |
| PUB-1 / P2 | `.gitattributes:1` 기존 보존 규칙이 sealed DR 경로만 포함. core.autocrlf=true에서 executor.validation.json의 `git hash-object --no-filters`는 ae73c1ce20cd66bd21a30b31aa0d1c5533943eb8, Git filter 적용 시 6bb78250f6a1d20d0ebd79ae120c4a204af61b0e | 기존 CRLF validation이 LF로 커밋되면 후속 기록의 역사 Evidence SHA256과 다른 바이트가 게시됨. 사용자 Audit의 원본·tested source 추적성 위반 | 수정 전 사용자에게 보고. validation JSON을 -text로 보존하고 DR 소스/fixture/Audit는 LF로 고정. 전체 staged blob을 실제 파일 바이트와 대조하고 Windows 신규 checkout에서도 동일한지 시험 |
| PUB-2 / P3 | `.gitattributes:5` 본 파일 자체의 eol 규칙 누락. 첫 staged/Windows checkout 바이트 회귀에서 attributes 파일만 불일치 | 실행 소스/Evidence는 일치하나 전체23파일 바이트 일치 주장을 충족하지 못함. 독립 리뷰어도 확인 | 수정 전 보고 후 attributes 자체도 LF 고정. 같은 전체 staged/checkout 회귀 재실행 |

실행 코드·판정·상태·저장 로직은 변경하지 않았다. 전체 원본 테스트 결과는 기존 130/130 PASS,
신규 16/16 PASS, skip0 및 독립 재실행 결과 그대로 적용한다. 무관한 실행 로직 시험은 반복하지 않는다.
이번 추가 검증은 Git add/checkout 바이트 보존 경계다.
초기 추가 시험에서 의도적으로 보존한 CRLF JSON을 Git whitespace 검사가 trailing whitespace로 표시했다.
해당 JSON에만 `whitespace=cr-at-eol`을 지정하여 실제 공백 검사는 유지했다. 그 다음 attributes 자체의
stage/checkout 차이를 위 PUB-2로 발견했다. 실패한 시도를 숨기거나 runtime suite 실패와 혼합하지 않는다.

| 추가 요구사항 | 구현 | 자동/실제 검증 | 실환경·제한 |
| --- | --- | --- | --- |
| 검토 소스/원본 Evidence 바이트 보존 | `.gitattributes`의 DR 경로 규칙 | 전체 staged blob=작업 파일 및 별도 index/core.autocrlf=true 신규 checkout=원본 바이트 확인 | Git 파일 경계만. AWS 실행 검증 아님 |
| 판정 코드와 조회 코드 연계 공유 | PR 본문·기존 운영 문서 | 현 schema/연결 위치/미연결 범위를 명시 | 희철님 실제 코드 인수·상호 시험 전 |
| Draft로만 게시 | PR draft=true 요청·생성 후 재조회 | 원격 Draft 상태 및 head/base 확인 | merge·ready 전환·배포 수행 안 함 |

## 독립 검토·판정

기존 전체 구현·130개 시험·산출물 독립 리뷰는 `review_target_identity`가 수행했다.
발행 단계도 같은 독립 리뷰어가 전체23 staged blob=작업 파일, 별도 index/core.autocrlf=true
새 checkout=작업 파일 및 기존 source15/history4/Audit SHA 보존을 직접 확인했다.
확인한 tree는 `5157a3002d177cf3d94f38d247f839a631d60376`이며 이후 변경은 본 최종 검토 문구뿐이다.
`git diff --cached --check`도 통과했다. 독립 리뷰어가 일회용 index에서 CRLF JSON에 실제 trailing space를
넣은 반례는 exit2로 검출되어 whitespace 예외가 실제 공백 오류를 숨기지 않음을 확인했다.
PUB-1/PUB-2 해결, 추가 confirmed finding 없음. **판정: 협의·인수용 Draft PR 게시 가능.**
실제 게시 후 Draft 여부와 remote head/base는 별도 조회하여 확인한다.

실환경 AWS/Lambda/Step Functions/IAM/S3 검증, 실제 판정기 Adapter·Evidence 출처 인증,
Fencing/DB 승격/DNS/복귀·Single Writer·RTO/RPO는 미실행 또는 미연결이다.
외부 담당자 메시지 전송은 하지 않는다. PR 링크는 사용자에게 전달한다.
