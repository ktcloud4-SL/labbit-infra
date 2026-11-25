# LBT-60 · 2B 보관 시험 도구 audit

2026-11-12 KST. 사용자 PRE_MERGE_AUDIT.md 전체와 저장소 CONTRIBUTING을 적용했다.
요청 범위는 보관 probe·모의 시험·기존 Draft PR56 반영이다. **이번 작업의 실제 AWS 계정 API·업로드·설정 변경·Slack 전송은 0회**다.
PR에 포함된 과거 2A 실제 Evidence와 이번 모의 시험을 구분한다.

## 검토 버전·전체 diff

- base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `cac3d9e8e8fdf31343692a8042bfc4c321f9ed44`,
  branch `codex/docs/LBT-60-dr-stage2-preparation`. publication HEAD는 이 파일을 포함한 최종 commit이다.
- base→현재의 전체 누적 diff·staged/unstaged/untracked와 실행 의존성을 확인한다.
  [validation.json](validation.json)의 inventory에 자기 자신을 제외한 모든 변경 파일의 목적·크기·SHA를 기록한다.
  parent의 71개 변경 중 이번에 수정한 CI/Plan/문서와 보존한 과거 raw/index/receipt/audit를 구분한다.
- 신규 probe/메모리 CLI/25개 테스트, CI, 운영·배포·Plan 문서, 합성 묶음5개와 이번 검사 기록을 검토한다.
  기존 Lambda S3Store·Slack sender·공통 판정/ASL·Terraform 리소스/권한 코드는 이번 증분에서 변경하지 않는다.
  이전 audit의 snapshot inventory는 당시 기준으로 보존한다.
- HTTP/Connector/Realtime/DB migration/제품 runtime 경로는 이 infra repo에 없고 신규 도구가 서비스 통신·DB·앱 기동을 바꾸지 않는다.
  따라서 제품 프로토콜 테스트는 해당 없음이다. 기존 저장소 producer/consumer·writer/QA IAM 경계는 관련 SSOT로 검토했다.
- ignored `.local`의 Python 경로/기존 SDK·테스트 의존성은 로컬 환경이다. 새 CLI는 표준 라이브러리만 사용하며
  `python -S`로 재현했다. 비공개 credential/helper는 도구 실행에 필요 없다.

## SSOT·요구사항 추적성

직접 조회한 [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문·최신 관련 댓글11215(2026-11-12 11:51:16 KST),
[Confluence 2A QA 기준](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813) v2 및
저장소의 2B Plan/배포안·Terraform main/variables/outputs·기존 Lambda storage를 대조했다.
2A 제한 PASS_SCOPED·독립 수신/비용/Owner·PM 인수 보류와 2B 미실행 경계를 유지한다.
공식 S3 [PutObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html),
[GetObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html),
[조건부 쓰기](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)를 확인했다.

| 요구사항·원문 | 구현·검토 경계 | 자동 테스트·이번 Evidence | 실환경·공백·판정 |
| --- | --- | --- | --- |
| 사용자: 실제 AWS 조회/업로드 금지, 모의 도구 | dr_storage_trial.py main/rehearse·MemoryS3, probe SDK/client factory 없음 | CLI -S·live flag 거부·socket guard·비활성 Plan 확인, rehearsal 12건 | AWS API0. 실제 실행기/인수는 아님 |
| Plan 2B-02~04: 생성 전용·원본/VersionId·충돌 | dr_storage_probe.py create_and_verify/_read, Terraform writer Put/Get | 최초·동일·다른 bytes·재시작·latest 변경 tests; 원본 모의1버전 | 조건부 정책/S3 동시성 실제 검증 없음. 부분 충족(Mock) |
| writer current/QA pinned·최소권한 | _read version 선택, verify_pinned, Terraform IAM action 교차검토 | writer VersionId 없음, QA 명시/버전 누락·변조·missing fallback 금지 | QA identity/서울 비의존 환경/IAM/SCP/Boundary 미검증 |
| 2B-08~10: 불명/실패와 재시도 금지 | _call·observe_only·_finish | denied/409/timeout 전후/요청ID·버전 누락·읽기 오류, 안전코드/HOLD | SDK 내부 retry/전역 claim은 미구현. 미래 live caller 별도 |
| bytes/암호화·안전한 오류/종료 | _read MAX_BYTES·SHA256·AES256·finally, safe code allowlist | corrupt/encryption/size/body close·비정상 provider code 회귀 | 암호화 응답은 가짜. AWS 실제 기본값/보존 보증 아님 |
| RUN/Trial/Plan/source·원본 근거 | validate/fixture/binding, rehearse artifact-index | strict input·fixture deterministic·plan exactbytes·4artifact SHA·2source SHA·no overwrite | source_commit은 입력 라벨. 미커밋 소스는 validation SHA로 식별 |
| HOLD/4NV, 2A/2B/2C 인수 분리 | 모든 receipt·rehearsal·Plan·운영 문서 | 모든 모의 case 안전 필드 검사. 기존 executor 회귀 | PASS는 injected scope. 기존4NV/HOLD·독립QA대기 유지 |
| 보존/비용·정리 책임 | 기존 Plan/배포안, 새 runbook 실환경 전제 | 실행 스위치 false·actual case12 미실행·기존 Evidence 바이트 불변 | 30일/QA hold·월5USD·Owner 수락·정리/생성/쓰기 승인 미확정, 삭제 없음 |

자동 테스트 이름·소스 SHA와 수행 결과는 validation 및 로그로 추적한다. 실환경 항목을 Mock PASS로 충족 처리하지 않는다.
구현 위치는 `scripts/dr_storage_probe.py:26`(입력), `:88`(호출/오류), `:123`(읽기/종료),
`:187`(조건부 생성), `:222`(QA 버전 고정), `:238`(불명 후 관측),
`scripts/dr_storage_trial.py:20`(메모리 client), `:77`(기대값12개), `:114`(묶음), `:146`(모의 전용 CLI)다.

## 수정 전 findings·수정 후 검증

초기 소스3개와 원본 로그 SHA를 수정 전에 보존했고 사용자에게 아래 두 finding을 먼저 보고했다.

| ID·심각도·초기 위치 | 재현·관찰·영향 | 수정·필요 회귀·결과 |
| --- | --- | --- |
| F001 / Medium · dr_storage_probe.py:157–161 | SHA 불일치로 FAIL인 뒤 Body.close도 실패하면 finally 예외가 기존 FAIL을 NV로 덮음. 기존 FAIL 보존 기준 위반. 구현자/독립 reviewer 모의 재현 | 최초 오류 보존·body_close_failed 별도 기록. 불일치+종료 실패는 FAIL, 정상 bytes+종료 실패는 NV. 최종25개 테스트 PASS |
| F002 / Medium · dr_storage_probe.py:98–104 | 공급자 Error.Code={} 또는 []이면 dict lookup TypeError가 receipt 대신 전파됨. 안전 오류/HOLD 결과 계약 누락. 독립 모의 재현 | 문자열만 safe-code lookup 허용. dict/list/int/None은 REQUEST_FAILED·NV/HOLD, 원본 오류 비노출. 최종25개 PASS |

초기 **24개 중22 PASS·1 FAIL·1 ERROR·skip0**는 [공유용 로그](initial-tests.redacted.log)에 보존했다.
원본 로그에는 traceback의 로컬 절대 경로가 있어 그 경로만 `scripts/...` 또는 `[PYTHON_STDLIB]/...` 등으로 치환했다.
원본/공유본 SHA·크기·변환 규칙·초기 소스 SHA는 validation에 함께 기록했다. 실패/예외/라인/테스트 결과는 변경하지 않았다.
계약 테스트 최초 명령은 잘못된 cwd 상대 경로로 Python 실행 전 종료됐다. 경로를 수정해138개를 실행했으며 테스트 실패로 집계하지 않는다.

## 실패·보안·수명주기 검토

- **입력/대상:** 계정/Osaka·전용 bucket 패턴·Trial/RUN·40/64hex source/Plan을 검증하고 임의 payload/path를 받지 않는다.
  실제 identity/owner/location 조회 대신 ExpectedBucketOwner 요청만 포함하므로 계정 검증 성공을 주장하지 않는다.
- **동시성/재시작:** 생성은 IfNoneMatch=* 1회,412는 current bytes를 읽어 동일/충돌을 구분한다.
  새 process와 같은 가짜 상태의 재시작 테스트도 원본1버전 유지다. 모든 과거 버전/삭제 marker/관리자 변경을 막는 WORM은 아니다.
- **부분 성공/응답 유실:** unknown/409는 자동 재전송하지 않는다. 별도 observe는 같은 bytes를 확인해도 이전 요청 성공으로 승격하지 않는다.
  매 호출의 Put1은 주입 SDK 내부 retry나 다중 process 재호출을 제한하지 않는다. 실제 caller는 total_max_attempts=1·bounded timeout·
  영속 receipt·이전 불명 결과 검토가 필요하다. live caller는 이번에 제공하지 않는다.
- **외부 정합성:** Put 응답 후 Get의 VersionId·SHA·크기·ContentType·AES256·HTTP200/RequestId를 확인한다.
  ETag를 SHA로 사용하지 않는다. version 이동은 FAIL, 결측/조회 불가 NV다. QA는 명시 버전만 읽으며 최신으로 fallback하지 않는다.
- **리소스/취소:** 응답 Body를 성공/실패 양쪽에서 close한다. close 오류가 확인된 FAIL을 덮지 않는다.
  신규 CLI 출력은 exclusive 폴더/파일이고 기존 폴더를 덮지 않는다. 로컬 기록 도중 중단된 부분 폴더는 보존하며 자동 삭제하지 않는다.
  실제 bucket/role/object·로그·socket·timer를 만들지 않고 Delete/cleanup 기능도 없다.
- **보안:** 원본 공급자 예외·Body·임의 RequestId를 출력하지 않고 allowlist 결과/형식 검증 ID만 기록한다.
  새 diff 및 누적 파일을 credential/절대 개인 경로·위험 payload 관점에서 검사했다. 원본 초기 로그는 ignored에만 남는다.
  receipt/hash는 provider 서명·승인 진위/독립 identity 검증이 아니다. 합성 fixture만 담는다.
- 업무 VM/Connector/DB/Terminal/session 생명주기 변경은 없어 해당 E2E는 제외했다.

## 실행·Evidence·한계

Windows Python3.12.14. [신규25개 로그](tests.log), [기존 executor27개 회귀](regression.log),
[전체 runtime 로그](runtime-all.log), [공통 판정138개](contract-all.log)를 보존한다. 모두 offline/Fake이며 skip은 없다.
전체 suite의 실제 수는 validation과 로그에 기록한다. contract의 입력/기대 출력 예제4개도 일치했다.
[모의 묶음](rehearsal/artifact-index.json)의 12개 case는 모두 기대와 일치한다.
published fixture의 source_commit은 parent 라벨이고 새 미커밋 도구 소스는 2개 tool_sources/validation SHA로 구분한다.
기존 Terraform 코드는 이번에 바뀌지 않아 로컬 Mock22/6/8을 반복하지 않았다. 새 HEAD의 CI가 runtime/contract·3root Mock·CLI를 실행하며
그 결과는 push 후 PR에 별도 기록한다. 이전 parent CI43145240846 PASS를 이번 새 코드 테스트로 소급하지 않는다.

실제 AWS/Slack·IAM 평가/보관/readback·독립 QA·비용·2C/DR은 미실행이다. 2B 실환경 완료를 선언하지 않는다.
inventory 재현은 repo root에서 다음과 같이 한다.

```python
from pathlib import Path
import hashlib, json
v = json.loads(Path('runbooks/evidence/2026-11-12-LBT-60-stage2b-storage-tool/validation.json').read_bytes())
for row in v['inventory']:
    raw = Path(row['path']).read_bytes()
    assert len(raw) == row['bytes'] and hashlib.sha256(raw).hexdigest() == row['sha256']
```

## 독립 리뷰·판정

별도 reviewer `/root/review_slack_evidence_publication`에 같은 base/parent·누적 diff·최신 SSOT와 실패 경계를 전달했다.
reviewer가 두 finding을 독립 재현하고 수정 후25개를 직접 재실행해25PASS/실패0/skip0를 확인했다.
최종 패스에서 reviewer는 누적87파일(inventory86+self1)·86개 크기/SHA·353개 정적 점검·최종 소스3개·
도구2개/합성4개 artifact SHA와 상대링크·credential/diff 검사를 독립 대조했다. 과거 Evidence 변경0,
공개 최종 로그4개는 원본과 바이트 일치, 초기 공유본은 원본에서 경로만 치환됐음을 재현했다.
전체347/공통138/회귀27은 제출 원본 로그를 대조했으며 reviewer가 전체 suite를 다시 실행한 것은 아니다.
최신 main을 fetch해 base 불변도 확인했다. 추가 차단 finding은 없다.

판정은 **보관 도구 구현·오프라인 검증 및 기존 Draft PR 게시 범위에 적합**이다.
실계정/IAM 효과·실보관/독립 읽기·비용/Owner/정리 수락과 실제 실행 승인·희철 인수는 후속으로 남는다.
이번 audit는 push·merge·배포·실제 시험/외부 전송 승인을 대체하지 않는다. push는 사용자의 이번 명시적 요청 범위다.
