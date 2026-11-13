# CloudWatch Archive Writer · 지정 버전 재조회

2026-11-13, LBT-60 / Draft PR #56. **코드·모의 및 합성 자료의 로컬 Windows 검증만 수행했다.**
실제 AWS 조회·업로드·변경·삭제·Slack 전송은 이번 증분에서 0회다. 희철님 실제 독립 QA 인수나 실제 보관 완료를 뜻하지 않는다.

## 연결과 호출 경계

`scripts/dr_archive_storage.py`는 기존 Collector의 `{archive, receipt}`를 `prepare_package`로 검증·포장하고,
별도 Writer가 조건부 단일 PutObject와 지정 VersionId GetObject를 수행하는 라이브러리다.
QA Reader는 Writer와 별도 credentials·request·저널로 **외부에서 신뢰한 manifest SHA256**에 묶인 버전만 읽는다.
Collector → Writer를 자동 실행하는 CLI·Lambda·Step Functions는 추가하지 않았다. import/예제 읽기만으로 실행되지 않는다.

승인된 호출자 연결 순서는 다음과 같다. 이번에는 모두 fake/Stubber로만 시험했다.

1. 기존 `collect_live(scope_raw, collector_request_raw, collector_path, collector_credentials)` 결과를 승인된 프로세스 메모리에서 전달한다.
2. `prepare_package(scope_raw, collector_request_raw, capture, source_commit, integrity_checked_utc, live=True)`로 exact package bytes와 SHA를 만든다.
3. 별도 승인된 Writer 요청과 credentials로 `store_live(writer_request_raw, writer_path, writer_credentials, package_raw=package, create=True)`를 명시 호출한다.
4. 반환 `manifest`의 canonical JSON 원본과 SHA를 승인된 독립 전달 경로로 전달한다. Git/Slack에 실원본을 붙이지 않는다.
5. 비서울 독립 환경에서 별도 QA Reader가 `store_live(qa_request_raw, qa_path, qa_credentials, manifest_raw=manifest, create=True)`를 호출한다.

저수준 `store`, `ArchiveTransport`, FakeProtection 주입은 테스트/신뢰된 caller 경계다. 실실행은 `store_live`가
WindowsProtection을 직접 선택하며 credentials는 메모리 인수만 받는다. 이 라이브러리는 진짜 승인·담당자 수락·경로 독립성을 인증하지 않는다.

[Writer 비활성 예제](../inputs/dr-cloudwatch-archive-writer.request.example.json)와 [QA 비활성 예제](../inputs/dr-cloudwatch-archive-qa-reader.request.example.json)는 mode DISABLED·필수값 null·실행 false이므로 호출 전에 거부된다.

## 고정 대상과 안전 조건

- 대상은 계정299311846289·Osaka·2B 전용 버킷과 `cloudwatch-archive/<archive_id>/<collection_id>/archive.json`이다.
  합성 시험 prefix나 기존 2A Sender IAM을 사용/확대하지 않는다. Terraform·권한 변경은 이번 증분에 없다.
- Collector 원래 scope/request SHA·collection·source40자리commit·package SHA를 요청에 묶는다.
  source SHA는 입력 참조이며 실행 바이너리의 진위를 인증하는 기능은 아니다.
- 역할 ARN뿐 아니라 승인된 RoleId·STS session·계정·HTTP200/RequestId를 확인한다.
  Writer와 QA는 각각 Terraform의 `-writer`, `-qa_reader` 역할이다. 자동 AssumeRole·profile·credential refresh는 없다.
- 원격 쓰기는 `IfNoneMatch='*'`, SSE-S3 AES256, ExpectedBucketOwner를 강제한다.
  버전 응답을 durable commit한 뒤 **그 버전**만 재조회한다. Get body는 크기·ContentLength·버전·암호화·원본 SHA·scope를 검증하고 항상 닫는다.
- 패키지 최대16,100,000 bytes. 기존 raw8MB/페이지1.2MB/전체core16MB 한도는 그대로이며 envelope 때문에 추가 상한을 넘으면 HOLD한다.
  분할/멀티파트·Copy·덮어쓰기·삭제·목록·타 prefix 요청은 지원하지 않는다.
- SDK1.43.127의 정확한 Osaka HTTPS endpoint/TLS, timeout3/5초, proxy없음, 시도1회·before-send guard를 사용한다.
  전체 wall-clock hard timeout은 보장하지 않는다. 단순 HTTP 성공을 보관 인수로 바꾸지 않는다.
- integrity 및 버전 생성 시각이 현재 관측보다 미래면 거부한다. 최대1시간 작업창·재개 수명과 단조 관측 순서를 검사한다.
  완료 로컬 재생은 새로운 현재 신원/원격 상태 증명이 아니다.

## 원본과 저널

package는 Collector의 SDK 파생 canonical JSON·scope·Collector 요청·receipt를 포함한다.
**AWS HTTP wire 원본/서명 진위 증명이 아니며, base64는 암호화가 아니다.** 지연 유입·로그 완전성은 별도 QA다.
평문 package는 메모리에서만 전달하고 print/평문 임시파일/Git/Slack에 기록하지 않는다.
Collector의 암호화 저널에서 같은 원본·시각·source로 재구성할 수 있도록 호출자가 입력을 보존한다.

Writer/QA 저널은 각각 별도 새 제한 디렉터리의 Windows CurrentUser DPAPI+user-only DACL+SQLite FULL+OS lock을 사용한다.
여기에는 **메타데이터와 해시만** 저장하고 package 전체를 다시 저장하지 않는다. 저널은 request+payload SHA에 묶인다.
장비/사용자 손실·동일 사용자/관리자 침해·전체 과거본 rollback·물리 전원 장애 내구성을 보장하지 않는다.
원격 Archive는 SSE-S3이며 Object Lock/WORM 또는 관리자 삭제 방지가 아니다.

| 중단 지점 | 재개 동작 |
| --- | --- |
| STS/PUT/GET intent만 남음·응답 유실 | UNKNOWN/HOLD. 자동 재시도·새 PUT 금지. 승인된 담당이 실제 상태를 별도 조사 |
| PUT_RESULT의 VersionId까지 저장됨 | 새 STS 확인 후 같은 VersionId GET만 실행. 추가 PUT 없음 |
| READ_RESULT까지 저장됨 | 로컬 검증 후 manifest 확정. API0 |
| STORAGE_FINAL까지 저장됨 | read·manifest·원본 연결 재검증 후 로컬 재생. API0 |
| 크기/디스크/DPAPI/ACL/commit/신원/시각/원본 불일치 | HOLD. 기존 기록을 덮어 복구하지 않음 |

412·409·429·timeout을 자동 재전송하지 않는다. 성공·실패 불명 결과는 실제 상태를 사람 승인 아래 조사해야 한다.
저장 전 실패는 mutation을 막고, 결과 저장 실패는 intent를 남겨 중복 쓰기를 차단한다.

## 반환과 보존

Writer manifest는 destination·6개 binding·VersionId·원본 SHA/bytes·두 관측 UTC·Writer 신원·Writer 요청 SHA를 묶는다.
보존 제안 시각은 `max(integrity_checked_utc, version_created_utc)+30일`이다.
실제 담당 수락/비용 승인/30일 강제 보관 정책을 생성하지 않는다. manifest는 canonical bytes를 그대로 전달한다.
QA receipt는 manifest SHA·관측·신원 호출 횟수·지정 버전 일치를 별도로 기록한다.
코드가 일치를 확인해도 **NOT_VERIFIED·HOLD·remote_archive_verified=false·independent_qa_verified=false·4NV**를 유지한다.
사람의 독립 QA 인수는 실제 Principal·경로·수집 범위·보존 권한·담당·승인까지 별도 확인해야 한다.

실제 실행 전 확정할 항목: 배포/backend/저장 Plan 승인, 실제 Collector/Writer/QA Principal과 RoleId,
비서울 QA 경로, 제한 로컬·원격 보관처, 조회·업로드 각각의 승인, 작업창·담당·비용·UTC 보존 종료,
IAM 허용/거부·조건부 생성·VersionId/SHA 실측, CloudWatch retention30 Readback.
미배포/만료 위험과 승인된 대체 보관처는 [실행안](aws-dr-cloudwatch-archive-execution.md)을 따른다.

## 오프라인 재현

`python -m pip install -r scripts/requirements-dr-precheck.txt` 후 저장소 root에서
`python -m unittest discover -s scripts/tests -p test_dr_archive_storage.py -v`를 실행한다.
34개 테스트는 fake credentials·Memory S3·Stubber·in-process HTTP만 사용한다. subprocess 강제 종료도 포함한다.
Windows native DPAPI1개는 합성 데이터로 실제 로컬 OS만 호출하고 Linux에서는 skip된다.
별도 Windows CI가 Collector native3개와 Storage native1개를 구분 실행한다.
[Audit/초기 실패·최종 원본 로그](../evidence/2026-11-13-LBT-60-archive-storage/audit.md)를 참조한다.

API 의미는 AWS [PutObject](https://docs.aws.amazon.com/boto3/latest/reference/services/s3/client/put_object.html),
[GetObject](https://docs.aws.amazon.com/boto3/latest/reference/services/s3/client/get_object.html),
[Config](https://docs.aws.amazon.com/botocore/latest/reference/config.html)를 따르며 프로젝트 SDK pin은 유지한다.
