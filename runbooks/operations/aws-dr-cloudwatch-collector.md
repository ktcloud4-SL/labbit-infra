# CloudWatch Collector · SDK 연결·암호화 페이지 보존·중단 후 재개

2026-11-13, LBT-60 / Draft PR #56. **구현·모의/로컬 OS 검증 범위**다. 실제 AWS 조회·변경·업로드·삭제·Slack 전송은 없다.
최신 [Jira11218](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11218)와
[Confluence64782338](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813?focusedCommentId=64782338)은
`c3d411e` 당시 Archive 설계 PASS_SCOPED, 실제 수집 준비 BLOCKED를 기록한다. 이번 코드는 그 후속 증분이며
실환경 실행 준비 인수·원본 보관 완료를 자동으로 바꾸지 않는다.

## 구성과 연결 위치

| 파일 | 역할 |
| --- | --- |
| `scripts/dr_cloudwatch_archive.py` | 기존 고정 대상/시간창·stream/페이지 순회·상한·재생 검증. 원래 CLI는 합성 전용 그대로 |
| `scripts/dr_cloudwatch_collector.py` | 승인 입력 검증, 명시 임시 credentials 기반 STS/Logs SDK 연결, 신원 gate, 저장된 페이지 재생 후 필요한 다음 요청만 실행 |
| `scripts/dr_archive_journal.py` | Windows CurrentUser DPAPI, user-only 폴더/파일 DACL, SQLite FULL 암호화 레코드/Head 및 OS 잠금 |
| [요청 예제](../inputs/dr-cloudwatch-collector.request.example.json) | 비실행 template. mode DISABLED·read=false·필수 값 null이므로 실제 실행에서 거부 |

실계정 연결부는 **라이브러리 `collect_live(scope_raw, request_raw, path, credentials, create=False)`**다.
실행 CLI·Lambda/SFN·Slack·자동 S3 uploader에 연결하지 않았으며 import만으로 client/파일/API를 만들지 않는다.
실제 사용할 때 별도로 승인된 호출자가 입력을 준비하고 이 함수를 명시적으로 호출해야 한다. 이번 작업에서는 호출하지 않았다.

`build_reader`는 저수준 SDK 생성 경계다. 실제 페이지 보존을 수행하지 않으므로 실행 entry로 사용하지 않는다.
`collect`와 `Journal`의 protection/reader 주입은 모의 시험 경계이며 fake codec을 실원본에 사용하지 않는다.
`collect_live`만 WindowsProtection을 직접 선택한다. fake credentials·Stubber 시험의 APPROVED_READ 값은 합성 fixture이고 실제 승인 근거가 아니다.

## 실제 호출 전 입력·승인

원래 [scope Plan](../inputs/dr-cloudwatch-archive.plan.json)의 바이트/SHA·4 Invocation·UTC 반개구간을 유지한다.
기존 Plan의 `execute_aws_read=false`는 준비 범위 설명이며 그 자체로 SDK 실행 권한을 부여하지 않는다.
별도 Collector request는 다음을 요구한다.

- `mode=APPROVED_READ`, `execute_aws_read=true`의 명시적인 별도 조회 opt-in. upload/delete/recovery는 false, 전체 HOLD 유지.
- scope SHA, 계정 내 고유 collection ID, 해당 Terraform Collector 역할의 정확한 ARN과 **RoleId**.
  RoleId는 승인된 설정 조회 담당이 확인한다. Collector 역할에 IAM GetRole 권한을 추가하지 않는다.
- 조회·제한 로컬 저장 승인과 비서울 접근 경로 참조. 문자열 형식을 검사할 뿐 진짜 승인·담당 수락·경로 독립성을 인증하지 않는다.
- 실제 **실행** 작업창 UTC(최대1시간), 재개 허용 시간(최대1시간, 예제30분).
  이는 11/12 02:00–02:30 UTC라는 **로그 수집 대상 시간창**과 별개다.
- 이미 확인된 역할의 임시 credentials 3개를 메모리 인수로 전달. profile/default provider chain·AssumeRole·자동 갱신은 사용하지 않는다.
  credentials나 승인된 실제 request 원문을 Git/Slack에 붙이지 않는다.
- 승인된 Windows 로컬 고정 디스크의 새 제한 경로. 기존 디렉터리를 새 보관소로 채택/덮어쓰기하지 않는다.
  Git checkout 밖 경로를 사용하고 장비·사용자·백업·복구 담당/보존 기한을 정한다. 실제 보관처는 아직 미확정이다.

## SDK 경계

SDK는 기존 pin `botocore/boto3 1.43.127`을 사용한다. 정확한 Osaka HTTPS STS/Logs endpoint, TLS 검증,
connect3초/read5초·요청당 최대1번 시도·proxy없음으로 생성한다. ambient profile/config/credentials/endpoint/CA override를 사용하지 않는다.
`before-send` guard는 POST·대상 host/path·Logs 읽기 Target을 검사하며 같은 호출의 두 번째 wire attempt를 차단한다.
HTTP/SDK/credential refresh 자동 재시도는 없다. 전체 호출 wall-clock hard timeout이나 강제 취소를 보장하지 않으며,
서명/응답 처리까지의 실제 지연은 실행창 검사와 구분한다.

신규 요청이 필요한 각 재개 세션은 STS를 다시 읽는다. 계정·역할 ARN의 이름·승인 RoleId와 session suffix·HTTP200/RequestId를
확인해야 Logs gate가 열린다. 새 session name은 허용하되 같은 승인 RoleId여야 한다. STS intent도 저장하며 최대8개 세션이다.
완료된 로컬 묶음 재검증에는 새로운 AWS 요청이 없다. 이 경우는 현재 신원을 새로 입증했다고 기록하지 않는다.

Reader 자체도 Describe의 전체 이름순 열거·limit50와 Get의 정확한 start/end·limit1000·masked/head=true·stream/token형식을
강제한다. 허용한2개 operation 외 변경 API·retention·Unmask·S3·Secret 호출은 없다.
성공 SDK response는 canonical JSON으로 직렬화해 저장한다. **SDK가 parse한 응답의 파생 바이트이며 HTTP wire 원본·AWS 서명 진위 증명이 아니다.**
오류는 제공자 본문 없이 안전한 코드로 변환한다.

## 페이지별 안전한 저장

1. 새 디렉터리에 현재 사용자만 허용한 protected DACL을 설정한다. 재개 시 폴더뿐 아니라 DB·잠금·rollback 파일의 DACL도 검사한다.
   넓은 명시 권한·UNC/네트워크/비고정 drive·reparse/link·hardlink·알 수 없는 파일은 거부한다. Windows chmod를 ACL 증거로 사용하지 않는다. SDDL 문자열 대신 단일 Allow ACE·정확한 사용자 SID·권한/상속 flag·protected bit를 검사한다.
2. `writer.lock`의 OS byte-range lock을 잡는다. 다른 협력 프로세스는 대기/중복 실행 없이 HOLD한다. 프로세스 종료 시 OS가 잠금을 해제하므로
   오래된 lock 파일을 수동 삭제하거나 PID만 믿고 잠금을 탈취하지 않는다.
3. SQLite DELETE journal + synchronous FULL transaction으로 호출 **INTENT를 먼저 commit**한다.
4. 응답은 DPAPI CurrentUser로 암호화한 PAGE 레코드에 bytes·SHA·인수·관측 UTC와 연결해 commit한다. commit 성공 전에 다음 페이지를 요청하지 않는다.
   DB와 rollback에는 암호문만 기록하며 SQLite temp store는 메모리다. 암호화된 Head(count/hash)도 같은 transaction에서 갱신한다.
5. scope/request SHA·collection/역할·표현 형식·레코드 순서/이전 암호문 해시·암호화된 Head를 재검증한다.
   원본8MB·페이지1.2MB·Logs32호출·20stream·저널40MB/100레코드 상한을 유지한다. 재개로 예산을 초기화하지 않는다.
6. 전체 core 재생·관측 순서 검증을 통과한 뒤에만 FINAL을 commit한다. FINAL도 보관/DR 인수를 뜻하지 않는다.

DPAPI는 현재 사용자/장비에 묶인다. 동일 사용자/관리자 침해·전체 DB 과거본 rollback·악성 호스트와 메모리 노출까지 방어하지 않는다.
잠금은 협력 writer 간 제어다. 동일 권한의 악성 파일 교체 race를 완전히 방지하지 않는다.
SQLite fsync/FULL과 subprocess 종료 시험은 OS·파일시스템·디스크의 정직한 동작을 전제로 하며 물리 전원 장애/하드웨어 내구성을 실증한 것은 아니다.
별도 BitLocker·디스크 백업·도메인 DPAPI 복구 정책을 확인했다고 주장하지 않는다.

## 중단 후 재개 기준

| 남은 상태 | 다음 동작 |
| --- | --- |
| PAGE commit 후 코어 처리/FINAL 전 중단 | 원래 바이트·시각으로 기존 페이지를 재생하고 프로토콜을 재구성. 저장된 페이지는 다시 조회하지 않음 |
| 마지막 PAGE까지 저장됨 | 전체 재생 검증 후 FINAL 생성, 새 AWS 요청 없음 |
| FINAL까지 저장됨 | 같은 결과/SHA를 로컬 검증해 반환, STS/Logs 추가 요청 없음 |
| INTENT만 있고 PAGE/IDENTITY 결과가 없음 | 호출 여부/결과 UNKNOWN. 자동 재요청하지 않고 HOLD·사람 검토·필요 시 새 승인 collection |
| 잘못된 응답/손상/누락/변경/시각 역전 | 바이트를 보존하고 HOLD. 새 STS/Logs 호출로 덮어 고치지 않음 |
| 만료 작업창·재개 기한·신원 변경 | HOLD. 기간을 늘리거나 토큰을 빼서 처음부터 조용히 재시작하지 않음 |
| 페이지/파일 크기·횟수·디스크/암호화/commit 실패 | 다음 페이지 요청 중단. INTENT가 남았다면 UNKNOWN으로 처리 |

두 Logs pagination token은24시간 뒤 만료된다. 이 구현은 그보다 짧은 최대1시간 재개·실행창을 사용하지만,
서비스가 더 일찍 거부하거나 로그가 만료/삭제된 경우 자동으로 새 토큰을 발급받아 이어 붙이지 않는다.
정상 pagination도 지연 유입/누락 없음·START/END/REPORT 완전성·Slack 수신을 보장하지 않는다.

## 반환·원격 보관과 남은 실제 검증

반환값 `archive`에는 복호화된 원문이 포함된다. 승인된 프로세스 내 전달에만 사용하고 출력/평문 임시파일/Git/Slack에 남기지 않는다.
`receipt`는 representation·archive SHA·journal Head·페이지/호출 수와 NOT_VERIFIED/HOLD를 기록한다.
실패 시 public entry는 원본 오류/경로 대신 일반 HOLD receipt만 반환하며, 승인된 운영자가 제한 저널의 상태를 검토한다.

DPAPI 저널을 S3에 올리는 것만으로 독립 QA가 읽을 수 있는 Archive가 되지 않는다. 승인된 별도 Writer 호출자가
복호화된 논리 원본을 원격 암호화 저장하고 지정 VersionId/SHA를 재조회하는 [별도 Writer/QA 라이브러리](aws-dr-cloudwatch-archive-storage.md)를
추가해 모의 연결했다. 자동 실행·실제 호출·독립 QA 인수는 **미실행/미완료**다.
2B 실제 배포·Principal/권한 허용/거부·비서울 경로·보관처/비용/승인·retention30 Readback·정확한 UTC 종료 시각은 여전히 필요하다.
30일 late-start·QA7일검토·11/18목표·대체 보관처 조건과12자원7/1/4제안은 [실행안](aws-dr-cloudwatch-archive-execution.md)을 따른다.
**네 가지 NOT_VERIFIED / 전체 HOLD / recovery_authorized=false**를 유지한다.

## 모의 재현 및 근거

Python3.12, 프로젝트 pin 설치 후 저장소 root에서 다음을 실행한다. 테스트는 fake credentials/Stubber/합성 응답을 사용하며 AWS에 연결하지 않는다.

```powershell
python -m pip install -r scripts/requirements-dr-precheck.txt
python -m unittest discover -s scripts/tests -p test_dr_cloudwatch_collector.py -v
```

신규41개: 각 페이지/FINAL 전후 중단·실제 subprocess 강제 종료·UNKNOWN/변조/신원/TTL/상한·SQL실패·잠금·SDK경계 등을 검사한다.
Windows에서는 네이티브 DPAPI/DACL3개도 **합성 데이터로 실제 로컬 OS 실행**한다. Linux에서는 이3개가 skip되며 별도 Windows CI에서 확인한다.
CI에 실제 credentials/Secrets·AWS 상태는 제공하지 않는다. [Audit·초기 실패/최종 결과](../evidence/2026-11-13-LBT-60-archive-collector/audit.md)에 연결한다.

근거: AWS [GetLogEvents](https://docs.aws.amazon.com/boto3/latest/reference/services/logs/client/get_log_events.html),
[DescribeLogStreams](https://docs.aws.amazon.com/boto3/latest/reference/services/logs/client/describe_log_streams.html),
[SDK Config](https://docs.aws.amazon.com/botocore/latest/reference/config.html),
Microsoft [DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata),
SQLite [synchronous](https://www.sqlite.org/pragma.html#pragma_synchronous).

Windows CI 최초 실패와 ACL 표기 호환 수정·추가 회귀는 [후속 audit](../evidence/2026-11-13-LBT-60-collector-windows-acl/audit.md)에 기록한다.
