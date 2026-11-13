# Stage 2A CloudWatch 로그 원본 보관 준비

상태: **오프라인 준비 / 실제 수집·업로드 미실행 / HOLD**. LBT-60, Draft PR #56의 후속 작업이다.
새 SDK 클라이언트, 실제 조회 CLI, S3 업로드, IAM·retention 변경을 연결하지 않는다.

11/13 후속: [Archive 전용 Terraform·권한/실행안](aws-dr-cloudwatch-archive-execution.md)을 추가했다.
전용 prefix·별도 Collector/Writer/QA 역할은 opt-in 설계와 Mock 검증이며 미배포다.
기존 scope Plan과 이 코어의 합성 전용 경계는 그대로 유지한다. 최신 Jira #11217의 **2A-03 PASS_SCOPED**와
아래 과거 근거의 Slack 수신 미확인 상태를 구분한다. 원본 보존·2A-06은 미완료다.

이후 [SDK Collector·암호화 저널/재개](aws-dr-cloudwatch-collector.md)를 별도 라이브러리로 추가했다.
아래는 기존 in-memory 코어/합성 CLI 자체의 경계이며 바뀌지 않았다. 실제 연결 호출은 하지 않았고,
최신 Jira11218·Confluence footer64782338의 실환경 미완료 판정과 별도 증분으로 관리한다.

## 보관 대상과 기존 근거

[시험 Plan](../inputs/dr-cloudwatch-archive.plan.json)은 Osaka `ap-northeast-3`, 계정 `299311846289`,
`/aws/lambda/labbit-dr-slack-trial-sender`의 **2026-11-12 02:00:00 이상 02:30:00 UTC 미만**을 제안한다
(KST 11:00–11:30). 기존 Slack Trial `slack-2a-20261112-f37f853a`의 disabled-probe / first /
duplicate / stopped 네 Invocation Request ID를 연결한다. 범위·보관처·조회 승인 확정은 별도다.

[기존 Invocation 원본](../evidence/2026-11-12-LBT-60-slack-live-trial/README.md)의 `LogResult`는
Lambda Invoke가 반환한 마지막 4KB Tail이다. 네 건의 기존 Tail에는 START/END/REPORT가 있으나,
전체 CloudWatch 이벤트·초기화·주변 오류 원본을 수집했다는 뜻은 아니다.
[Lambda Invoke API](https://docs.aws.amazon.com/lambda/latest/api/API_Invoke.html)의 범위와 구분한다.
종료 조회에서 `storedBytes=0`이었다는 사실도 로그 부재를 입증하지 않는다.

최신 [Jira LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 11/12 19:39 KST 댓글과
[Stage 2A 인수 문서](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813)의 PM 후속 지침은
서빈 실행·보관·비용·정리 / 희철 독립 QA 역할을 수락하고 **필요한 Evidence에 한해 30일** 보존하는 방향이다.
CloudWatch 30일 연장 방향은 실제 적용·Readback이 확인되지 않았다. 마지막 알려진 설정은 7일이다.
11/12 로그는 11/19 전후 순차 만료 위험이 있어 그 이전에 보관 범위·처소·정확한 UTC 기한을 결정해야 한다.
11/16 전 Infra·DR·진희님과 시험 자원 KEEP/DELETE/HOLD 협의 지시도 실제 삭제 승인과 구분한다.
이 문서는 그 결정을 대신하거나 비용·변경·조회 승인을 추가하지 않는다.

## 수집 코어와 검증 경계

`scripts/dr_cloudwatch_archive.py:run(plan_raw, reader, clock)`는 승인된 미래 호출자가 제공할
읽기 전용 `reader(operation, parameters) -> bytes`를 주입받는다. 현재 CLI는 **MemoryLogs 합성 응답만** 제공한다.
`execute_aws_read=false`, `execute_upload=false`, `HOLD`인 준비 Plan만 받는다. 별도 Collector는 독립 opt-in request를 요구한다.

- DescribeLogStreams를 이름순으로 전부 페이지 조회한다. 시험일 이전에 생성된 warm Lambda stream도 포함하기 위해
  날짜 prefix나 eventually-consistent `lastEventTimestamp`로 제외하지 않는다.
- GetLogEvents는 고정 시작·종료 시각, `startFromHead=true`, `unmask=false`를 사용한다.
  빈 페이지라도 forward token이 바뀌면 계속하고, 입력 token과 같은 forward token에서만 해당 stream을 종료한다.
  Describe는 다음 token 부재에서 종료한다. 순환 token, 응답 형식·범위 불일치, 상한 초과는 NOT_VERIFIED다.
- 최대 32회 호출 / 20 streams / 단일 응답 1,200,000 bytes / 원본 합계 8,000,000 bytes로 제한한다.
  이는 비용 청구의 hard cap이 아니다. 자동 재시도·재시작·timeout 제어는 제공하지 않으며,
  미래 실제 transport에는 명시적 자격증명·STS 대상 확인·timeout·재시도 제한·별도 승인이 필요하다.
- 응답 bytes를 Base64로 그대로 담고 페이지 순서, 요청 인수, 시작·종료 UTC, 응답 Request ID,
  timestamp/ingestionTime/message, 크기·SHA256을 묶는다. 동일 이벤트를 임의 중복 제거하지 않는다.
  **호출자가 제공한 JSON bytes**의 보존이며 AWS HTTP wire bytes·서명 진위 보증이 아니다.
  미래 SDK parsed-response 직렬화라면 파생 JSON임을 별도 표시해야 한다.
- 조회 오류는 제공자 오류 본문 없이 안전한 코드로 기록하고, 이미 반환된 정상/잘못된 bounded 응답은 부분 결과에 남긴다.
  프로세스 종료 전 메모리 결과의 durable persistence는 보장하지 않는다. 실제 수집기에는 페이지별 즉시 보관·복구 설계가 필요하다.
- 예상 Request ID가 메시지에 나타난 여부는 **문자열 관측**이다. START/END/REPORT 전체성, Slack 실제 수신,
  로그 누락 없음, 서비스 정상성 또는 원본 진위 PASS가 아니다.

AWS 원문: [GetLogEvents](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_GetLogEvents.html),
[DescribeLogStreams](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_DescribeLogStreams.html).
페이지 순회 종료는 그 관측 시점의 결과에 한한다. 지연 유입·삭제된 로그·새 stream·조회 창 밖 로그의 완전성을 보장하지 않는다.

오프라인 `verify`는 외부에서 전달한 archive SHA256 및 Plan SHA256에 묶어 페이지 요청·응답과 요약을 재생 비교한다.
부분 수집은 거부하며, 성공해도 `PASS_SCOPED / OFFLINE_BYTES_AND_PAGINATION_ONLY`다.
로그 내용·민감정보는 요약에 출력하지 않는다. 실제 원본은 승인된 제한 보관처에만 저장하고 Git에 넣지 않는다.
Base64는 암호화가 아니다. CLI는 업로드·암호화·ACL을 구성하지 않으므로 제한 원본 보관용으로 아직 사용하지 않는다.

## 모의 실행

Python 3.12, 표준 라이브러리만 사용한다. 기존 `.local` 디렉터리에서 실행하며 출력 파일은 새 이름이어야 한다.
기존 파일 덮어쓰기·이어붙이기·자동 재개를 하지 않는다. 아래 명령은 실제 계정·Slack에 접근하지 않는다.

```powershell
python -S scripts/dr_cloudwatch_archive.py simulate --plan runbooks/inputs/dr-cloudwatch-archive.plan.json --output .local/cloudwatch-synthetic.json
$archiveSha = (Get-FileHash .local/cloudwatch-synthetic.json -Algorithm SHA256).Hash.ToLower()
$planSha = (Get-FileHash runbooks/inputs/dr-cloudwatch-archive.plan.json -Algorithm SHA256).Hash.ToLower()
python -S scripts/dr_cloudwatch_archive.py verify --archive .local/cloudwatch-synthetic.json --sha256 $archiveSha --plan-sha256 $planSha
```

`simulate`는 Plan의 실제 대상 식별자를 사용해도 응답 내용·Request ID는 합성이다.
예제 [오프라인 Evidence](../evidence/2026-11-13-LBT-60-cloudwatch-archive/audit.md)와 혼동하지 않는다.
검증 시 SHA를 같은 파일에서 직접 계산하는 위 예는 로컬 손상 점검용이며,
독립 QA 인수 시에는 실행자가 별도 전달한 신뢰할 manifest SHA와 대조해야 한다.

## 실제 수집 전에 필요한 것

1. 정확한 조회 범위·Principal·작업창·비용 귀속·read 승인, STS 계정/리전 확인 경로.
   필요한 권한은 대상 그룹/stream의 `logs:DescribeLogStreams`, `logs:GetLogEvents`다.
   IAM 추가는 별도 검토하며 `logs:Unmask`, retention 변경, export task 생성 권한은 요구하지 않는다.
2. 민감 로그가 포함될 제한 로컬/원격 보관처·암호화·접근통제·Owner·정확한 30일 계산 기준 및 UTC 기한.
   미완료 QA의 추가 보존·비용은 담당자 확인을 거친다. 2B 신규 S3 생성 승인으로 간주하지 않는다.
3. 별도 Collector의 transport/암호화 페이지 보관·재개 증분을 검토한 뒤 제한 원본 수집·hash manifest·원격 업로드를 각각 승인받는다.
   기존 [2B 저장소 시험](aws-dr-evidence-storage-trial.md)의 합성 객체 경로에 민감 로그를 섞어 넣지 않는다.
4. `local_collected`, `remote_uploaded`, `version_pinned_readback`, `independent_qa`를 구분한 receipt를 남긴다.
   업로드 HTTP 성공만으로 보관 인수하지 않고 bytes/SHA/버전·보존 정책·독립 읽기를 확인한다.
5. Git에는 비민감 요약·SHA/제한 원본 참조만 게시한다. 원본 삭제·retention 변경·기존 자원 정리는 별도 승인이다.

네 가지 NOT_VERIFIED, 전체 HOLD, `recovery_authorized=false`는 항상 유지한다.
2A Slack 독립 수신·자원 보존/비용 인수·2B 실환경·2C DR 통합 검증은 이번 범위에 포함되지 않는다.
