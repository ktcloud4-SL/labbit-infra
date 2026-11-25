# LBT-60 · 2B SDK 연결 오프라인 audit

2026-11-12 KST. 사용자 PRE_MERGE_AUDIT.md 전체와 CONTRIBUTING을 적용했다.
후속 준비 요청 범위에서 SDK transport를 추가하며 실제 AWS 조회/업로드/설정 변경·Slack 전송·배포·merge는 하지 않는다.
기존 Draft PR56에 게시하는 권한과 실제 실행 승인은 구분한다.

## 기준·전체 diff

- base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `6b6beb7bbf0f086cd9c04af95dfac40f4e7cbe1c`,
  branch `codex/docs/LBT-60-dr-stage2-preparation`. publication HEAD는 이 기록이 포함된 commit이다.
- [validation.json](validation.json)은 base 이후 전체 staged/unstaged/untracked 파일의 목적·크기·SHA를 기록한다.
  자신만 제외하고 신규 파일도 포함한다. parent 누적95파일과 이전 inventory94개를 재대조한다.
  기존 코드/운영/실측의 심층 검토는 선행 audit와 연결하고, 이번에는 전체 bytes·경계 영향과 변경 diff를 다시 확인한다.
- transport·자동 테스트·CI trigger·Plan/운영 문서·attributes·이번 Evidence가 신규 검토 범위다.
  Lambda/ASL/판정·probe/MemoryS3/verifier·TF 선언·기존 실측/합성 Evidence는 바꾸지 않는다.
- 제품 HTTP/Connector/Realtime/DB migration/runtime owning 경로는 이 infra repo에 없으며
  업무 앱·DB·VM·세션을 바꾸지 않으므로 해당 제품 E2E는 이번 증분의 직접 검증 대상이 아니다.
- 기존 Python3.12.14와 `.local/lambda-sdk`의 requirements 고정 botocore1.43.127을 사용한다.
  신규 라이브러리·개인 credential·프로필·비공개 helper가 재현에 필요하지 않다.

## 최신 SSOT·추적성

[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60)의 본문/최신 관련 댓글11215
(2026-11-12 11:51:16 KST), [Confluence 62881813](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813) v2를
이번 작업에서 직접 확인했다. 2A 독립 수신·비용/책임 인수 보류, 2B 설계만 인수·실행 미승인·4NV/HOLD를 유지한다.
repo [Plan](../../inputs/dr-stage2b-storage.plan.json), [S3/IAM 선언](../../../aws/terraform/environments/osaka/dr-evidence-storage/main.tf),
probe producer와 향후 caller 경계를 대조했다. SDK Config/event/retry 공식 문서를 확인하고 고정 SDK로 재현했다.

| 요구사항·근거 | 구현 위치 | 자동 시험·Evidence | 실환경/공백 |
| --- | --- | --- | --- |
| AWS/Slack 없이 준비, 임의 호출 금지 | build_transport·CI test discover | fake credential/Stubber/fake HTTP, 생성 시 credential resolver·IMDS0 | 실제 API0·업로드0·설정 변경0·Slack0. SDK 메서드는 향후 명시 호출 시 실제 요청 가능 |
| TF와 같은 account/Trial 역할 | verify_identity·_scope | exact Account/assumed-role ARN/UserId/session·HTTP200/RequestId, 오류/불일치 후 S3거부 | role 발급·실제 권한/승인/identity freshness는 미검증 |
| 고정 endpoint·credential 격리 | build_transport·endpoint_guard·SendGate | 외부 profile/auto defaults/endpoint/retry/proxy 무시, 실제 SDK URL변조 송신0 | 실제 TLS/DNS·SDK debug logger·동일 프로세스 악성 변경의 sandbox 보증 없음 |
| 응답 불명 후 mutation 재송신 금지 | SendGate·put claim | fake 301/503/timeout 물리1회,409/NV·동시 Put<=1 | context/작업 단위 제한이며 재시작/다른 프로세스 durable claim 아님 |
| 합성 prefix·reader 버전 고정 | _scope·probe 연계 | 정확한 Bucket/Key/Owner·IfNoneMatch·허용 fixture, reader Put/무버전 Get 거부 | IAM/SCP/Boundary·bucket 정책의 실제 거부는 별도 승인 시험 |
| 원본·오류·수명주기 | SafeCallFailure·close | 412 동일 bytes 처리·안전 code·Body 기존 probe 종료·partial setup client close | durable receipt·장기 보존/cleanup·credential 취소는 향후 caller/담당자 책임 |
| 판정/승인 분리 | identity receipt/기존 probe | HOLD·false·기존4NV 보존·snapshot 분리 | identity PASS는 보관 PASS·독립 QA·DR 승인 아님 |

정확한 최종 라인과 실행 당시 소스 SHA는 validation의 implementation_locations/source_binding을 따른다.
실제 API 호출이 가능한 함수를 CI에서 실환경으로 호출하지 않으며, 모의 CLI에는 연결하지 않는다.

## 수정 전 findings와 해결

초기15개 중13PASS·1FAIL·1ERROR·skip0 원본 및 source SHA를 보존했다. 아래 T001/T002를 먼저 보고한 뒤 수정했다.
분리 reviewer가 T003/T004를 추가 재현해 사용자에게 보고하고 수정했다.

| ID·심각도·검토 위치 | 재현/영향·근거 | 해결·회귀 |
| --- | --- | --- |
| T001 High · 초기 scripts/dr_storage_transport.py:178–183 | total_max_attempts1이어도 S3 redirect handler가 같은 URL로 두 번째 Put 송신. 모의 HTTP에서2회 확인 | before-send operation별1회 gate.301/503/timeout fake HTTP에서1회, raw client/다른 endpoint 송신0 |
| T002 Medium · 초기 같은 파일:175–177 | AWS_PROFILE가 미존재이면 instance profile=None이 provider chain을 막지 못해 setup실패 | config_store profile override. 외부 profile·endpoint·proxy/retry/region을 넣고 생성성공/기본 credential조회0 |
| T003 Medium · reviewer 중간 같은 파일:198–207(Config) | AWS_DEFAULTS_MODE=auto가 SmartDefaults IMDS region provider를 호출함. provider 가짜 예외로1회 재현 | defaults_mode standard 고정. auto 환경에서 IMDS provider0/credential resolver0 |
| T004 Medium · reviewer 중간 같은 파일:122,129–131 | _scope와 put claim 사이 thread 경합으로 context당 Put2회 가능. barrier/fake client로 재현 | 검증+claim을 lock으로 묶음. 동시2요청에서 timeout1·거부1, SDK Put1/claim보존 |

각 위치는 수정 전 revision 기준이다. 최종 위치와 다를 수 있다. T001/T002 초기 파일 SHA는 validation에 고정한다.
중간19개 실행에서는 runtime 기능과 별개로 client.meta.config에 보존되지 않는 endpoint 설정 필드를 검사한
test assertion1개가 실패했다. 실제 고정 endpoint URL 검증으로 교체했다. 최종 로그로 초기 실패를 숨기지 않는다.
반환 snapshot의 nested list는 deepcopy로 분리하는 방어적 보완도 추가하고 변경 독립성 시험을 포함했다.
[공유 초기 로그](initial-tests.redacted.log)는 traceback의 로컬 절대 경로만 치환한 파생본이며 원본 SHA/변환을 기록한다.

## 실패·보안·리소스 수명주기

- 잘못된 target/role/credential 입력은 SDK 생성 전 거부한다. 실제 account/role이 맞기 전 S3는 차단된다.
  STS 장애·근거 누락은 NV, 관측된 다른 identity는 FAIL이며 실패 후 자동 재조회하지 않는다.
- 고정 HTTPS/host/path/method/query와 임시 credential만 사용한다. 기본 credential chain·IMDS·profile·AssumeRole·
  refresh를 쓰지 않는다. IAM/승인 진위를 대신하지 않고, 해당 역할 session이 이미 승인 발급됐는지는 caller 책임이다.
- Put claim은 실패/timeout 후에도 유지한다. HTTP handler의 redirect도 별도 send budget으로 막는다.
  read-only 후속 관측과 새 context 생성은 명시 호출이다. 이전 receipt/실제 상태 확인 없는 blind retry를 허용하는 설계가 아니다.
- connect3/read5초는 전체 deadline이 아니다. DNS·stream 소비·호출자/보관 작업까지 제한하는 deadline은 미구현이다.
- 한 caller가 context를 순차 소유한다. 동시 Put만 atomic claim으로 방어하며 identity/get/close 전체 thread 공유는 지원하지 않는다.
  프로세스 재시작·여러 프로세스·원본 receipt 내구성·역할 session TTL은 이 모듈이 해결하지 않는다.
- SDK error의 허용 code/RequestId만 노출한다. credential을 기록하지 않지만 Python memory 소거·외부 debug/tracing이나
  같은 프로세스의 코드 변조까지 차단하는 보안 경계가 아니다. raw request/서명/credential은 출력 금지다.
- setup 부분 실패·close 오류에도 양쪽 client 종료를 시도한다. 응답 Body는 기존 probe 책임이다.
  자동 삭제·cloud credential 취소·공유 자원 cleanup은 하지 않는다. close 실패 결과를 caller가 보관해야 한다.
- bucket owner/location/보호 설정·실제 정책 거부·VersionId 독립 읽기·비용·책임·보존 기간은 미검증으로 남는다.
  DB/WSS/Connector·DR failover/failback·공식 RTO/RPO는 이번 범위 밖이다.

## 실행·독립 리뷰·판정

[transport 자동 시험](tests.log)과 [전체 runtime](runtime-all.log), 전체 inventory·초기/최종 소스 SHA는 validation에 연결한다.
최종 transport20개와 전체 runtime390개를 로컬 실행했다. failure/error/skip0이며 SDK는 Stubber와 in-process HTTP뿐이다.
공통 contract와 TF 코드는 불변이라 로컬 재실행하지 않는다. parent CI43148518605의138·Mock6+8+22는 과거 근거이고
새 HEAD CI를 게시 후 별도 확인한다. 새 CI는 전체 suite·contract·예제·모의 CLI/검증·패키징/readiness·Mock3root를 검증한다.

분리 reviewer `/root/review_slack_evidence_publication`이 T003/T004를 독립 재현했고 수정 후20개를 직접 실행해
20PASS/실패0/skip0를 확인했다. T001/T002 수정과 endpoint/send gate/role/read/close 경계도 재검토했다.
전체390개는 제출 로그 대조이며 reviewer가 전체를 재실행한 것은 아니다. 최종 누적103파일(inventory102+self1),
102개 크기/SHA·최종2소스SHA·정적374항목·초기 로그 원본SHA와 경로치환 파생본을 독립 대조했다.
parent95 중 attributes/CI/Plan/도구문서4개만 변경됐고 과거 Evidence/producer/verifier/TF는 불변이다.
새 문서·상대링크·credential/개인경로·diff 검사도 통과했고 추가 차단 finding은 없다.
main을 다시 fetch해 base 불변을 확인했다. 이는 희철의 독립 인수를 대행하지 않는다.

판정은 **제한 SDK transport 구현·오프라인 검증·Draft PR 증분 게시 범위에 적합**이다.
실제 IAM/보관·독립 QA·PM/Owner 수락·생성/쓰기/부정 시험 승인은 남는다. 실제 caller는 승인/Plan과 identity/storage receipt를
연결하고 보호 설정·보관·재시작 상태를 검증해야 한다. 이 audit는 희철 인수·2B 완료나 실제 실행 승인을 대신하지 않는다.
