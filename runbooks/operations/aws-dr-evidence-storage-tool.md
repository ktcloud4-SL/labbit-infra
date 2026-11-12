# Stage 2B · 보관 시험 도구와 오프라인 재현

2026-11-12. [2B Plan](../inputs/dr-stage2b-storage.plan.json)·[저장소 배포안](aws-dr-evidence-storage-deployment.md)에
맞춘 합성 JSON 보관 probe와 메모리 모의 시험이다. 실제 AWS 조회·업로드·IAM 변경·Slack 전송은 하지 않는다.
기존 Lambda의 S3Store나 Finalize를 교체하지 않는다. 모든 receipt는 HOLD·복구 승인 false·기존 4개 NOT_VERIFIED를 유지한다.

## 구성과 재현

- `scripts/dr_storage_probe.py`: 주입된 client의 조건부 Put/current Get/VersionId 고정 Get을 호출하는 함수.
  SDK import·client 생성·credential 조회·네트워크 entry point·배포 handler는 없다.
- `scripts/dr_storage_trial.py`: MemoryS3만 사용하는 CLI. `--live`, profile, endpoint, 실제 bucket 입력을 지원하지 않는다.
  Python 표준 라이브러리만 필요하고 AWS 로그인·환경변수·SDK는 필요 없다.
- `scripts/tests/test_dr_storage_trial.py`: 정상·충돌·불명·입력·출력·오류 노출·Body 종료 경계의 자동 테스트.

저장소 root에서 실행한다. PowerShell 예시이며 출력 폴더는 매번 새 이름이어야 한다.

```powershell
$trialSource = git rev-parse HEAD
python -S scripts/dr_storage_trial.py --output .local/storage-rehearsal-01 --source-commit $trialSource
python -m unittest discover -s scripts/tests -p test_dr_storage_trial.py -v
```

CI도 동일한 `-S` 모의 CLI와 자동 테스트를 실행한다. 생성되는 5개 파일은 다음과 같다.

| 파일 | 내용 |
| --- | --- |
| request.json | 합성 target·Trial/RUN·정확한 Plan bytes SHA256·source commit 입력 |
| fixture.json | 고정 synthetic marker·request SHA로 결합된 제한 크기 JSON |
| plan.json | 사용한 검토 Plan 원본 바이트. 모든 실행 스위치는 false여야 함 |
| rehearsal.json | 12개 case의 기대/실제 결과·안전한 API 기록·가짜 VersionId·원본/재조회 SHA |
| artifact-index.json | 위 4개 파일 크기·SHA256과 실제 도구 소스 2개 SHA. 자기 자신은 해시 대상에서 제외 |

`source_commit`은 호출자가 제공하는 라벨이며 현재 파일이 그 commit과 동일하다는 자동 증명은 아니다.
미커밋 실행은 `tool_sources`와 별도 audit의 테스트 소스 SHA로 식별한다. UUID·UTC 관측 시각 때문에
매 재현의 receipt 바이트는 달라진다. 고정 request의 fixture는 결정적이며 각 index 내부의 원본 바이트를 대조한다.
출력 폴더 재사용은 거부한다. 로컬 파일 기록 실패 시 부분 폴더를 자동 삭제하거나 덮어쓰지 않는다.

## 판정·요청 경계

| 시나리오 | 기대 결과 | 외부 시스템에 대한 보증 범위 |
| --- | --- | --- |
| 최초 합성 쓰기+읽기 | PASS / CREATED_VERIFIED | IfNoneMatch=*·ExpectedBucketOwner, VersionId와 current bytes 일치 |
| 동일 key·동일 bytes 재호출 | PASS / EXISTING_IDENTICAL | 412 후 current read만 실행, 기존 모의 원본 1버전 유지 |
| 동일 key·다른 bytes | FAIL / CONFLICT | 기존 원본을 변경하지 않음 |
| QA 버전 지정 읽기 | PASS / VERSION_VERIFIED | receipt에 결합된 VersionId를 명시하고 SHA 대조. 최신 버전으로 fallback 금지 |
| Put 거부·409·timeout·VersionId 누락 | NOT_VERIFIED | 함수 호출당 Put 1회, 자동 재전송/후속 변경 없음 |
| 쓰기 완료 후 응답 유실 | NOT_VERIFIED / UNKNOWN write | 읽기 전용 observe를 별도 호출, bytes가 같아도 이전 요청 성공으로 승격하지 않음 |
| bytes·암호화 불일치 | FAIL | 확인된 FAIL은 Body.close 실패로 덮어쓰지 않음 |
| 조회 실패·요청 근거 누락·읽기/종료 실패 | NOT_VERIFIED | 안전 코드만 반환하고 raw provider error를 저장하지 않음 |

12개 case의 `all_cases_match=true`는 **실패를 포함한 모의 기대 결과와 일치**한다는 뜻이다.
전체 DR PASS·실제 저장소 PASS·독립 QA 인수가 아니다. 각 receipt의 cloud_verified·independent_qa_verified는 false다.
case 일부는 별도 MemoryS3 인스턴스로 격리된다. 같은 가짜 key/VersionId가 보이더라도 하나의 실제 저장소 실행 이력으로 합산하지 않는다.

writer는 Terraform IAM에 맞춰 **VersionId 없는 현재 객체 GetObject**를 사용한다.
QA reader만 **VersionId 지정 GetObjectVersion**을 사용한다. QA 함수도 지정 검증자 identity나 서울 비의존 접근성을 확인하지 않는다.
MemoryS3는 요청 형식과 제한된 상태만 모사하며 IAM/SCP/Boundary/bucket policy 평가기가 아니다.

객체는 고정 `dr-precheck/storage-trial/<trial>/<run>/storage-fixture.json`이며 임의 파일을 업로드하지 않는다.
payload/읽기는 최대 64KiB로 제한하고 응답 Body를 종료한다. ETag를 SHA256으로 취급하지 않는다.
Delete·ListBucketVersions·버킷 설정 조회·Secret 접근·임의 prefix/무조건 쓰기 부정 시험은 구현하지 않는다.
IfNoneMatch는 [현재 버전 조건](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)이므로
delete marker·관리자 삭제 후 새 쓰기나 모든 과거 버전의 부재/불변을 증명하지 않는다.
공식 [PutObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html)·
[GetObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html)의 응답/권한 경계를 참고했다.

## 실제 시험 전에 별도 구현·검토할 부분

실제 SDK 연결용 [제한 transport 모듈](aws-dr-evidence-storage-transport.md)은 별도로 제공하며,
현재 모의 CLI에는 연결하지 않는다. 실제 SDK caller/배포 handler는 제공하지 않는다.
승인 전에 [Plan 입력 검토기](aws-dr-evidence-storage-plan.md)로 미확정 참조 목록과 선택적 요청의
Plan SHA·source 라벨·candidate bucket·Trial 결합을 로컬 점검할 수 있다. 결과는 실행 준비 완료나 승인이 아니다.
실제 시험을 원하면 승인된 계정·bucket/owner/location·
Plan·Principal·Trial/prefix·보존/비용/책임과 생성·쓰기 승인을 먼저 고정하고 별도 live caller를 검토한다.
그 caller에는 STS/소유자/리전 확인, 제한된 역할, SDK `total_max_attempts=1` 및 bounded connect/read timeout,
원본 receipt의 내구성 있는 보관, 독립 reader 환경·VersionId 대조가 필요하다.
transport는 명시 작업당 물리 송신1회와 context당 Put1회를 제한한다.
probe 단독의 호출당 Put1이나 transport의 context 제한은 프로세스 간 재호출을 통제하는 전역 claim이 아니다.
결과 불명 상태의 새 create 호출은 운영자가 보관된 이전 receipt와 실제 상태를 재확인하기 전에는 금지한다.

실제 정책 거부, 계정 신원, 원본 보존/모든 버전 inventory, 독립 QA, 실비용과 종료 책임은 미검증이다.
자동 삭제·보존 강제·Object Lock·2C·DB/DNS/DR 실행은 범위 밖이다.

## 보관 묶음 재검증

`scripts/dr_storage_verify.py`는 저장된 5개 파일만 읽는다. 생성기/모의 시험을 재실행하거나 파일·AWS를 변경하지 않는다.
아래는 이미 게시된 합성 묶음의 고정 index SHA와 source 라벨을 쓰는 PowerShell 예시다.

```powershell
python -S scripts/dr_storage_verify.py --bundle runbooks/evidence/2026-11-12-LBT-60-stage2b-storage-tool/rehearsal --index-sha256 5b5b3b931ec0297fa635e4f078b7b365d4bd858aeef0dfc8434364dcf0e4b77c --expected-source-commit cac3d9e8e8fdf31343692a8042bfc4c321f9ed44
```

새 묶음은 발신자와 별도로 확인한 index SHA·source 라벨을 전달받는다. 같은 미확인 묶음에서 index 해시를 계산해
입력하면 내부 일관성만 확인할 뿐 발신 출처·변조 여부를 독립 인증하지 못한다. CI의 생성 직후 검증도 이 일관성 범위다.
SHA index는 서명/공급자 인증/승인이 아니며, Git source 라벨도 실제 실행 코드의 진위를 증명하지 않는다.
도구는 index의 소스2개 SHA를 현재 checkout과 대조하므로 다른 producer 버전이면 해당 검토 소스로 전환해 확인한다.

검사 항목은 다음과 같다.

- 고정5파일/최대64KiB·중복 JSON key·비유한 수·index 중복/경로 이탈 거부. UNC·symlink·Windows reparse와 부모 경로도 거부.
- 외부 index SHA·source 라벨·원본4파일 SHA/크기·현재 producer2소스 SHA·합성 fixture/Plan 바이트 연결.
- 12개 case의 독립 기대 목록·Trial/RUN/Target/Plan·attempt 중복·UTC 내부 순서·API 순서·재전송 부재.
- 성공/충돌/손상 근거의 VersionId·SHA·정수 byte count·암호화, 기존4NV·HOLD·복구 승인 false 유지.

출력의 PASS는 `OFFLINE_PACKAGE_CONSISTENCY_ONLY`다. 원본 날짜를 TTL/현재 실환경 신선도와 비교하지 않으며
정상 UTC 형식과 묶음 내부 관측 순서만 검사한다. 실제 IAM/보관 성공·API 호출 부재·독립 QA 인수·DR 승인을 보증하지 않는다.
로컬 복사본을 다른 프로세스가 수정하지 않는 상태에서 실행한다. 동일 권한 공격자의 파일 교체·코드 교체까지 막는 보안 경계가 아니다.
실제 2B receipt나 향후 다른 schema/case를 자동 수용하는 범용 검증기가 아니며 그 경우 계약을 별도 검토한다.
