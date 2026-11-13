# LBT-60 · CloudWatch 원본 보관 준비 audit

2026-11-13 KST. 개인 PRE_MERGE_AUDIT.md 전체와 CONTRIBUTING을 읽고 적용했다.
사용자 승인 범위는 **실제 AWS 조회/업로드 없이 준비 구현·모의 시험·기존 Draft PR56 반영**이다.
AWS 변경/retention 연장/Slack 전송/PR merge·희철 독립 인수는 포함하지 않는다.

## 기준 및 전체 변경 검토

- base/merge-base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `66759bc7e1e446fe760e18c0c007ccebba81f8c7`,
  branch `codex/docs/LBT-60-dr-stage2-preparation`. 최종 HEAD는 이 기록이 포함된 commit으로 식별한다.
- main fetch에서 `eab14c7`로 전진한 것을 확인했다. #54가 추가한 합성데이터 PowerShell/fixture 5파일과 이 PR 변경은
  경로 겹침이 없으며 기존 merge-base는 같다. 새 merge ref의 통합 CI는 push 후 별도 확인한다.
- [전체 inventory](validation.json)는 누적 변경 파일마다 목적·크기·SHA를 기록하고 자신만 제외한다.
  parent 누적112파일은 [선행 audit](../2026-11-12-LBT-60-stage2b-storage-plan/audit.md)와 inventory111개를 다시 대조한다.
  이번에는 신규 core/tests/Plan/runbook/Evidence와 attributes/CI/기존 배포안 연결만 수정한다.
  과거 실환경 Evidence, 저장소 probe/verifier/SDK, TF, Lambda/ASL/공통 판정 bytes는 보존한다.
- 전체 diff 목록·영향 경계를 확인하고 신규 코드/consumer는 직접 검토했다. 과거112파일 심층 분석은 선행 audit에 연결한다.
  이 infra repo에는 HTTP/Connector/Realtime/DB migrations/runtime owning SSOT 경로가 없고,
  이번 변경은 제품 런타임·DB·VM·실제 복구 흐름을 수정하지 않으므로 해당 제품 E2E는 직접 검증 대상이 아니다.
- Python3.12, tracked stdlib 모듈을 사용한다. runtime 업데이트로 기존 개인 interpreter 경로가 없어 첫 실행은 시작되지 않았다.
  번들 runtime을 다시 찾아 실행했다. 개인 경로는 실행 의존 계약이 아니며 `python`3.12로 재현할 수 있다.

## 최신 SSOT 및 추적성

[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문·최신 댓글11216
(updated 2026-11-12 19:39:56 KST), [공식 인수 문서](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813)
**v7 (11/12 19:40 KST)**를 직접 확인했다. PM 역할 수락·필요 Evidence 30일·CloudWatch30일 권고와
실제 적용/조회/보관 승인·인수는 구분한다. 2A 수신 NV/자원인수 BLOCKED·4NV/HOLD는 불변이다.
원본 API semantics는 [GetLogEvents](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_GetLogEvents.html),
[DescribeLogStreams](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_DescribeLogStreams.html)를 직접 확인했다.

| 요구사항·원문 | 구현 및 테스트 경계 | 실제 실행 Evidence / 공백 |
| --- | --- | --- |
| 현재 요청: AWS 조회/업로드·변경·Slack 없이 준비 | core는 injected reader, CLI는 MemoryLogs만 사용, CI `-S simulate/verify` | 모의 실행만. 실제 credential/client/API 없음. SDK transport는 미구현 |
| 11/12 필요한 원본 범위·네 Invocation 연결 | Plan의 Osaka/group/UTC반개구간/네 ID, 기존 actual receipt 연결 | 원본은 기존 Tail4KB와 구분. 합성 archive만 생성; 실제 CloudWatch는 미수집 |
| AWS 페이지 종료 semantics·누락 방지 | run/call, empty-page/stable-token/cycle/limits/duplicate-event tests | 이름 전체 열거·고정end·forwardtoken, page order/바이트 보존. 지연유입/삭제/새stream 완전성 미보장 |
| 원본 byte·조회시각·RequestID·SHA 연결 | page Base64/size/SHA/request/UTC + 외부 Plan/archive SHA, verify replay | 합성 JSON bytes/파라미터 consistency. AWS wire/signature 진위·실원본 인증 아님 |
| 부분 실패·민감정보·재실행 | partial tests, provider body redaction, exclusive output/outer/page tamper tests | 메모리 부분 결과 보존, 기존 output 변경 없음. 실제 ACL/암호화/durable flush/프로세스 재개는 미구현 |
| 현재7일 vs PM30일·Owner 방향/승인 분리 | Plan/runbook·배포안 후속 지침 | PM역할 수락 반영. 정확한 보관처·UTC기한·Principal·read/upload 승인 null; retention 적용 NV |
| 전체 DR 판정과 보관 단계 분리 | 항상4NV/HOLD/false, verification PASS_SCOPED | actual cloud/remote/independent QA false. Slack 수신/2B/2C/DR/RTO/RPO PASS 아님 |

정확한 최종 함수 라인·소스 SHA는 validation에 기록한다. 기존 restricted Slack permalink나 실제 로그 본문은 새 Git 파일에 넣지 않았다.

## 수정 전 findings 및 해결

수정 전 사용자 commentary로 두 문제와 회귀 방향을 보고했다. 분리 reviewer도 동일 초기 소스에서 재현했다.

| ID·심각도 | 초기 미커밋 파일·라인 / 재현 | 영향 / 수정 및 회귀 |
| --- | --- | --- |
| F-CW-01 / P2 | `scripts/dr_cloudwatch_archive.py:147` exceptRejected. reader가 `Rejected(private body)`를 던짐 | 제공자 본문이 reason_code로 복사됨. reader 호출 별도 except 경계로 안전 code 변환; 전용 민감 예외 회귀 PASS |
| F-CW-02 / P2 | `scripts/dr_cloudwatch_archive.py:182` 부분 bundle replay | 실패한 호출의 clock소진으로 StopIteration 노출. replay 전 partial 명시 거부; 기존 부분보존 회귀 PASS |
| F-CW-03 / P2 | `scripts/tests/test_dr_cloudwatch_archive.py:9` 초기 direct import | PYTHONPATH 없는 단독 실행에서 ModuleNotFoundError. repository scripts 경로를 테스트가 직접 설정하도록 수정; 환경변수 없는 단독21개 재실행 PASS |
| F-CW-04 / P3 | parent `aws-dr-evidence-storage-deployment.md` 보존·정리 절 | 최신 PM 역할 수락 후에도 수락 전 제안/7일 정책기준 문구 잔존. 최신수락·관측7일·30일방향미적용·실행승인분리로 정정; SSOT 대조 |

초기18개는17PASS/1ERROR(두 번째 finding), failure0/skip0였다.
[초기 로그](initial-tests.redacted.log)는 개인 절대경로만 `<repo>`로 변환했으며 원본 SHA는 validation에 남긴다.
초기 미커밋 소스 snapshot 자체는 보존하지 못했다. 초기 line과 동작·수정·독립 재현을 구분하고 최종 source SHA를 고정한다.
마감 재현에서 F-CW-03도 수정 전 보고했다. 초기 단독 실행 실패 로그의 개인 경로만 제거해 별도 보존한다.
F-CW-04 문서 불일치도 수정 전 보고하고 갱신했다. 현재 네 문제는 해결됐으며 검토한 범위에서 추가 확인된 차단 결함은 없다.

## 실패·보안·수명주기 분석

- 입력은 target/UTC창/실행false/ID형식에 제한한다. 응답 bytes·스트림·총호출 상한을 넘으면 incomplete/NV다.
  64KiB 초과 페이지 회귀로 기존 storage-verifier 제한을 새 원본에 잘못 적용하지 않음을 확인한다.
- empty event page도 token변경 시 진행, 같은token만종료, 순환/잘못된 event/stream중복은 중단한다.
  응답 JSON중복키·메타데이터 누락·해시/요청/순서 변조·최종시각 역전은 거부한다.
- 프로바이더 본문은 안전 error code로 대체한다. 원본은 민감할 수 있으므로 제한 보관처만 사용해야 한다.
  현재 CLI는 합성 전용으로 ACL/암호화/credential isolation을 구현하지 않는다. Base64는 암호화가 아니다.
- 외부 SHA는 신뢰 경로로 전달해야 한다. 자체 계산은 내부 손상 점검이며 독립 진위·완전성·승인 인증이 아니다.
- 파일은 새 이름으로 exclusive 생성하고 덮어쓰지 않는다. UNC/link/reparse 경로를 거부하지만 같은 권한의 악성 교체
  race/네트워크 mapped drive까지 보장하지 않는다. 실제 원본 runner로 사용하지 않는다.
- ordinary exception 전에 받은 응답은 반환 bundle에 남긴다. 프로세스 죽음 전 durable 기록/재시작은 미구현이다.
  실제 read transport의timeout/전체 deadline·STS 확인·재시도 제한·페이지별 원자적 보관은 후속 범위다.
- 공유 cloud 리소스를 생성/수정/삭제하지 않고 자동 재시도/재발송·재개하지 않는다. 새 로컬 합성 산출물만 생성한다.
  CloudWatch30일 적용·S3업로드·12자원 KEEP/DELETE/HOLD 실행·정리 담당의 실제 이행은 미검증이다.

## 테스트·독립 검토·판정

[신규21개](tests.log)는 failure/error/skip0. [전체 runtime](runtime-all.log)은427개 PASS다.
전체 suite 시작 후 테스트메서드2개를 추가했으므로 전체 로그427은 초기19개 포함이며,
최종21개를 따로 재실행했다. 실행 core는 동일하다. 최종 전체429개는 새 HEAD CI에서 확인한다.
공통 contract138/예제4/TF Mock6+8+22는 코드 불변이라 로컬 반복하지 않고 새 HEAD CI로 확인한다.
Mock/Stubber는 실환경 시험으로 취급하지 않는다.

[합성 archive](synthetic-archive.json)는 5페이지/1stream/4events, 원본 expectedID 문자열을 사용한 합성 내용이다.
[검증 출력](verification.json)의 PASS_SCOPED는 bytes와 pagination 일관성만 의미하고 수집 본문은 NOT_VERIFIED/HOLD다.
실제 AWS API/로그 조회/업로드/변경·Slack 전송은 모두0회다.

분리 reviewer `/root/review_cloudwatch_archive`는 최신 SSOT를 직접 확인하고 두 findings를 독립 재현했다.
수정 후 신규19개를 독립 실행해19PASS/skip0와 해결을 확인했다. 전체 suite는 제출 로그 검토 범위이며
희철의 독립 인수로 표현하지 않는다. 추가2개 포함 최종21개를 독립 재실행했고 PYTHONPATH 없는 단독21개도 확인했다.
최신 inventory123개 bytes/SHA와 전체변경124개(self포함), 합성묶음 검증 출력 일치를 독립 대조했다.
이후 마감 문구/PM역할 정정은 실행 코드 불변의 문서 변경이며 inventory를 재생성했다.

판정 범위는 **준비 구현·오프라인 시험·기존 Draft 증분 반영**이다. 실제 수집/원격보관/권한·retention 적용·독립 QA는 남아 있다.
Audit는 실행·변경·merge 권한을 부여하지 않으며 기존4NV/HOLD와 Draft를 유지한다.

재현: 저장소 root에서 `python -m unittest discover -s scripts/tests -p test_dr_cloudwatch_archive.py -v`.
합성 CLI/외부SHA 검증 명령은 [runbook](../../operations/aws-dr-cloudwatch-archive.md)에 있다.
inventory는 각 경로의 bytes/SHA256을 다시 계산해 대조한다(자기 자신인 validation.json 제외).
