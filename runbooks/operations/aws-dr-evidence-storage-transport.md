# Stage 2B · 제한된 SDK 연결 모듈

2026-11-12. `scripts/dr_storage_transport.py`는 [보관 probe](aws-dr-evidence-storage-tool.md)에
향후 승인된 caller가 연결할 SDK 경계다. CLI·배포 handler·자동 실행은 제공하지 않는다.
이번에는 가짜 자격증명·botocore Stubber·프로세스 내부 HTTP 대역으로만 시험했다.
실제 AWS 조회·업로드·권한 변경·Slack 전송은 0건이다.

## 호출 경계

| 호출 | 수행 범위 | 수행하지 않는 것 |
| --- | --- | --- |
| `build_transport(request, role, credentials)` | 입력 검증, 고정 버전 SDK client 생성 | API 호출·프로필/기본 credential chain·IMDS·AssumeRole·자동 갱신 |
| `verify_identity()` | 향후 명시 호출 시 STS GetCallerIdentity 1회, 대상 계정과 정확한 시험 역할/session 확인 | bucket 설정·실제 IAM 권한·승인·독립 QA 확인 |
| `probe.create_and_verify(transport, request)` | identity PASS 이후 합성 조건부 Put 최대1회와 현재 객체 Get | 임의 파일 업로드·무조건 쓰기·삭제·재전송 |
| `probe.verify_pinned(transport, request, receipt)` | QA 역할에서 receipt에 결합된 지정 버전 Get | reader 쓰기·최신 버전 fallback |
| `close()` / context 종료 | SDK HTTP pool 종료 시도 및 안전한 종료 결과 | 객체 삭제·credential 폐기/취소·보존 책임 이행 |

정확한 probe 함수 인자는 원본 함수 정의를 따른다. 이 표는 실행 명령이나 승인서가 아니다.
request는 기존 `storage-probe-request.v1` 형식이다. 계정 `299311846289`, 리전 `ap-northeast-3`,
검토된 bucket과 `dr-precheck/storage-trial/<trial>/<run>/storage-fixture.json`만 사용한다.
writer/qa-reader의 신원은 Terraform과 같은 `labbit-dr-evidence-<trial>-writer` 또는
`labbit-dr-evidence-<trial>-qa-reader`의 STS assumed-role ARN이어야 한다. Account·ARN·UserId/session과
HTTP200·RequestId를 확인하기 전에는 S3가 차단된다. identity 결과는 짧은 context 내부에만 캐시된다.

## 자격증명·송신·오류 처리

호출자가 이미 별도로 승인받아 발급한 일시 credential 세 필드(`access_key_id`, `secret_access_key`,
`session_token`)를 메모리로 명시 전달한다. 프로필·환경 credential·로컬 AWS 파일을 가져오거나 저장하지 않는다.
SDK는 기존 Lambda requirements와 같은 botocore `1.43.127`을 요구한다. context를 짧게 사용하고 즉시 닫는다.
Python 메모리 완전 소거·SDK debug logger·외부 tracing까지 비밀을 차단하는 sandbox는 아니다.
credential·서명 헤더·원본 SDK request/exception을 출력하거나 Evidence에 넣지 않는다.

- region·HTTPS endpoint·TLS 검증·서명 v4·proxy 없음·defaults mode standard를 고정한다.
  `AWS_PROFILE`, custom endpoint, region, retry, proxy, `AWS_DEFAULTS_MODE=auto`가 이 범위를 바꾸지 못하게 한다.
- connect 3초/read 5초, standard `total_max_attempts=1`을 설정한다.
  S3 redirect는 이 설정 외에 재송신할 수 있으므로 before-send에서 **명시 작업당 물리 송신 최대1회**도 강제한다.
  리전·host·port·method·path·query가 다르거나 호출 허가가 없는 raw client 요청도 송신 전에 거부한다.
- 이 timeout은 전체 시험의 wall-clock 상한이 아니다. DNS·호출자 처리·stream 소비까지 포함한 전역 deadline은
  향후 caller가 별도로 정해야 한다. Stubber는 before-send를 지나지 않으므로 fake HTTP 시험을 함께 사용한다.
- 같은 transport의 Put claim은 잠금으로 1회만 획득한다. 409·timeout·응답 불명이어도 claim은 반환하지 않는다.
  새 context·프로세스 재시작까지 막는 durable claim은 아니다. 이전 receipt와 실제 상태 확인 없이 새 create를 실행하지 않는다.
- 알려진 412/409 등 제한된 오류 코드와 안전한 RequestId만 전달하고 원본 오류 문구는 버린다.
  412 후 동일 bytes 확인은 기존 probe가 처리하며, 모르는 결과는 NOT_VERIFIED로 유지한다.

context는 한 caller가 순서대로 소유한다. 동시 Put 방어는 제공하나 identity/get/close를 여러 thread에서 공유하는
전체 lifecycle은 지원하지 않는다. 작업이 끝난 뒤 close하고, 응답 Body는 기존 probe가 닫는다.
close 결과가 실패이면 별도로 보관한다. close 성공은 AWS 자원 정리나 credential 취소를 뜻하지 않는다.

모든 결과는 HOLD·복구 승인 false·기존4개 NOT_VERIFIED를 유지한다.
identity PASS와 가짜 보관 PASS는 실제 보관 성공이나 DR 전환 승인이 아니다.

## 오프라인 재현과 다음 승인 경계

저장소 root에서 기존 `scripts/requirements-dr-lambda.txt`의 SDK를 `.local/lambda-sdk`에 준비한 뒤 실행한다.

```powershell
python -m unittest discover -s scripts/tests -p test_dr_storage_transport.py -v
```

테스트는 literal 가짜 credential만 사용한다. credential resolver·IMDS·실제 socket을 차단하고,
STS/S3 Stubber 입력·오류, SDK 직렬화와 before-send URL 변조, 301/503/timeout, 동시 Put, client 종료를 검증한다.
Linux CI에서도 동일 테스트를 전체 suite에 포함한다. IAM/SCP·실제 역할 발급·TLS/네트워크·독립 reader는 미검증이다.

실제 호출 전에 [2B Plan](../inputs/dr-stage2b-storage.plan.json)의 책임·보존·비용·정확한 Principal과
생성/쓰기/부정 시험 승인부터 고정해야 한다. 별도 caller에는 Plan 해시/승인 연결, bucket owner/location 및
보호 설정 조회, identity와 storage receipt의 결합·원본 내구 보관, 독립 reader의 VersionId/SHA 대조가 필요하다.
현재 모듈은 이 절차를 자동 승인하거나 구현하지 않는다. 기존 Plan 실행 스위치는 모두 false다.
[오프라인 Plan 입력 검토기](aws-dr-evidence-storage-plan.md)는 미확정 참조와 정적 입력 결합만 확인한다.
이 검토기를 통과했다는 이유로 transport를 생성·호출하지 않으며 실제 승인 gate로 연결하지 않는다.

SDK 설정 근거: [botocore Config](https://docs.aws.amazon.com/botocore/latest/reference/config.html),
[SDK event hooks](https://docs.aws.amazon.com/boto3/latest/guide/events.html).
최신 문서와 함께 고정 SDK 및 fake HTTP로 동작을 확인했다.
