# LBT-60 · 2B 오프라인 보관 묶음 재검증 audit

2026-11-12 KST. 사용자 PRE_MERGE_AUDIT.md 전체·repo CONTRIBUTING을 적용했다.
후속 요청에서 실제 AWS/Slack 없이 진행 가능한 다음 항목으로, 기존 모의 보관 묶음 검증기를 구현한다.
기존 Draft PR56에 연결하며 실제 AWS 조회/업로드/설정 변경·Slack 전송·배포·merge는 하지 않는다.

## 전체 변경 범위·기준

- base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `d94123abb6d802e225ccf1527f06d947ddb14267`,
  branch `codex/docs/LBT-60-dr-stage2-preparation`. 최종 publication HEAD는 이 기록이 포함된 commit이다.
- base부터 누적 diff, staged/unstaged/untracked를 검토한다. [validation.json](validation.json)은
  전체 파일별 목적·크기/SHA·테스트 소스와 초기 실패 로그의 SHA를 기록하고 자기 자신만 제외한다.
- 신규 verifier/23개 테스트·CI 호출·Plan/운영 문서·이번 audit/log/report를 검토한다.
  기존 producer 2개·Lambda/SFN/판정·Terraform 리소스·실제/합성 과거 Evidence 바이트는 보존한다.
- 이 infra repo에는 HTTP/Connector/Realtime/DB migration/제품 runtime owning 경로가 없고
  이번 코드가 업무 서비스·DB·앱 기동을 변경하지 않아 제품 E2E는 해당 없음이다.
  적용되는 SSOT는 기존 보관 묶음 v1·2B Plan·probe/CLI·S3/IAM 선언과 인수 한계다.
- `.local` Python/테스트 SDK는 기존 실행 환경이다. 신규 verifier는 Python 표준 라이브러리와
  tracked probe의 결정적 입력/fixture/binding 형식만 사용한다. SDK나 비공개 helper/credential은 필요 없다.

## 최신 SSOT·추적성

[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문과 최신 관련 댓글11215
(2026-11-12 11:51:16 KST), [Confluence 2A 인수 기준](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813) v2를
직접 재조회했다. 2A 독립 수신·비용/Owner/PM 인수 보류, 2B 설계만 인수·실행0건·4NV/HOLD 경계는 그대로다.
이번은 로컬 파일/JSON 검증이며 AWS API 의미나 새 제품 정책을 추가하지 않아 외부 기술 웹 재조회는 해당 없음이다.
기존 [보관 도구 계약/한계](../../operations/aws-dr-evidence-storage-tool.md)와 게시 v1 묶음의 실제 원본을 대조했다.

| 요구사항·원문 | 구현/경계 | 자동 테스트·실행 Evidence | 실제 검증·공백 |
| --- | --- | --- | --- |
| 후속 오프라인 준비, AWS/Slack 제외 | dr_storage_verify.py의 inspect/verify_bundle/main, CI -S | network/쓰기/생성기 재실행 금지·정상 고정 묶음 및 새 묶음 CLI | 이번 AWS API/업로드/변경/Slack0 |
| Evidence 원본 SHA·출처 구분 | 외부 index SHA 필수, source 라벨·4artifact/2source SHA | 원본 변조·self-consistent index 교체·source 다른 값 거부 | 외부 SHA의 실제 발신자 확인·서명/공급자 인증·승인 진위는 검사하지 않음 |
| 읽기 경계/입력 | safe_path/read_local/strict_json/entries | 5파일 제한·64KiB·중복 key/path·NaN·정수 byte count·UNC/reparse 부모 경로 거부 | 동시에 악성 교체하는 같은 권한 사용자를 막는 OS sandbox 아님 |
| RUN/Target/Plan/fixture와 관측 | contract.validate/binding, utc/case 검증 | rehash한 Plan 활성화·RUN 불일치·case누락/중복/순서·attempt중복·잘못된 UTC 거부 | 역사적 묶음 내부 순서만. 현재 TTL/실환경 신선도/Phase 전역 순서는 검증하지 않음 |
| 응답 유실·중복 전송 금지 | v1 독립12개 기대 목록·API sequence | unknown의 PASS 재라벨·추가 Put·QA버전 이동 거부 | API trace JSON 일관성 검증이지 실제 호출 부재·전역 exactly-once 증명 아님 |
| 실제 근거 없는 PASS 방지 | VersionId/readback SHA/bytes/AES256·negative evidence | V001/V002 및 충돌/close누락 회귀, 기존 probe25 회귀 | 실제 S3/IAM/SSE/보관 성공/모든 과거버전 보증 아님 |
| 4NV/HOLD·인수 분리 | held/최종 output scope | root/receipt GO·cloud_verified/4NV 변조 거부 | 희철 QA·2A/2B/2C 인수·DR 승인 대기 유지 |

구현의 정확한 라인은 validation의 `implementation_locations`와 tracked 파일에서 확인한다.
초기·최종 미커밋 소스 SHA, 자동 테스트 실행 로그와 [고정 묶음 검증 결과](verification.json)를 연결한다.

## 수정 전 findings·재검증

초기23개 이전의 **22개 테스트 중20PASS/2FAIL/skip0**를 보존했다. 수정 전 초기 source/test/log SHA를 확보하고
아래 finding을 사용자에게 먼저 보고한 뒤 수정했다. 재현은 외부 index SHA도 새 값으로 명시 전달한 의미 검증이며
원래 trusted index SHA를 고정했을 때의 해시 우회를 의미하지 않는다.

| ID·심각도·초기 위치 | 재현·영향·근거 | 수정/필요 회귀 |
| --- | --- | --- |
| V001 / Medium · scripts/dr_storage_verify.py:178 | 손상 case의 readback_sha=None도 baseline과 다르다고 판단해 묶음PASS. 불일치 근거가 없어도 FAIL 시나리오 검증 성공으로 인수 | 유효64hex SHA·읽기 정수/범위·AES256 필수. None/nonhex/누락/0/bool/과대 bytes 거부. 충돌 원본/close 실패·암호화 실패 지점의 불가 필드도 검사. reviewer 독립 재현 |
| V002 / Low · scripts/dr_storage_verify.py:180 | 모의 inventory bytes292.0과292의 dict equality가 같아 integer schema 위반 허용 | inventory 및 binding byte count strict int. float/bool/null 거부 회귀 |

최종 신규23+기존 probe25 **48PASS/실패0/skip0**다. 이전 보완 중간 실행47PASS도 있었으나
최종 로그는 추가 close/충돌 회귀를 포함한48개다. 초기 실패를 최종 PASS로 덮지 않는다.
[초기 공유용 로그](initial-tests.redacted.log)는 traceback 로컬 절대 경로만 치환한 파생본이다.
원본/공유본 SHA·크기·변환 규칙·초기 소스 SHA는 validation에 연결한다.

## 실패·보안·수명주기

- **입력/크기/경로:** exact5파일, index의 경로 allowlist·중복 거부, strict JSON과 제한 읽기를 사용한다.
  stat 및 open후 fstat·bounded read를 확인한다. UNC를 파일 I/O 전 거부하고 파일/부모의 link/reparse를 확인한다.
  공유 폴더·동시 수정 파일/악성 동일권한 actor를 격리하는 sandbox가 아니므로 안정된 로컬 copy에서 실행한다.
- **trust:** index SHA를 bundle의 자체 주장으로 수용하지 않고 필수 인자로 받는다. CI의 생성 직후 계산은 내부 일관성 회귀일 뿐
  독립 provenance 인증이 아니다. producer source 라벨·실제 실행 소스·서명/승인 진위는 구분한다.
  verifier는 공유 형식의 결정적 입력/fixture 함수를 재사용한다. 별도 구현자 QA나 공급자 attestation으로 확대하지 않는다.
- **상태/실패:** index 자체가 맞아도 request/Plan/Target/버전/필수 읽기 근거가 다르면 거부한다.
  all_cases_match/expected를 그대로 신뢰하지 않고 별도 v1 목록·API 순서/개수와 비교한다.
  wrong source/누락/예외는 안전 코드와 HOLD이며 raw provider data/파일 경로·내용을 출력하지 않는다.
- **관측:** 각 attempt/호출과 case 순서를 UTC로 비교한다. 벽시계 역행도 거부될 수 있으며
  현재 시각과 TTL·실환경 최신성·다른 trial의 정합성을 보장하지 않는다.
- **재시도/리소스:** verifier는 local read만 하고 producer/HTTP/SDK/외부 process를 호출하지 않는다.
  결과가 FAIL/NV여도 원본/객체를 삭제·재업로드·수정하지 않는다. 실행/업무 세션·DB/VM/socket/timer 생성·cleanup은 해당 없음이다.
- 검증 report 자체는 승인/실보관 성공 증명서가 아니다. 실제 store의 authority/원본/최소권한 읽기·비용/보존/Owner가 여전히 미검증이다.

## 실행 기록·한계

Windows Python3.12.14. [최종48개](tests.log)와 [전체 runtime](runtime-all.log)를 실행했다.
전체 수/결과·skip은 validation과 로그를 기준으로 한다. 공통 contract·Terraform 코드는 바뀌지 않아 로컬138/Mock6+8+22를
이번에 반복하지 않았다. parent `d94123a` CI43147228209의 PASS는 과거 근거이고 새 HEAD CI는 게시 후 별도 확인한다.
기존 게시 묶음은 index SHA `5b5b3b931ec0297fa635e4f078b7b365d4bd858aeef0dfc8434364dcf0e4b77c`,
source 라벨 `cac3d9e8e8fdf31343692a8042bfc4c321f9ed44`로 검증했다. 새 live caller를 구현/실행하지 않았다.
tests의 reparse 검사 일부는 가짜 stat attributes를 주입한 경계 시험이고 실제 Windows junction을 생성한 시험은 아니다.
모든 자동 시험은 로컬/Fake이며 실제 AWS/IAM/Slack/서울 비의존 읽기/2B 인수/DR은 미실행이다.

inventory 재현은 repo root에서 한다.

```python
from pathlib import Path
import hashlib, json
v = json.loads(Path('runbooks/evidence/2026-11-12-LBT-60-stage2b-storage-verification/validation.json').read_bytes())
for row in v['inventory']:
    raw = Path(row['path']).read_bytes()
    assert len(raw) == row['bytes'] and hashlib.sha256(raw).hexdigest() == row['sha256']
```

## 독립 리뷰

구현과 분리된 `/root/review_slack_evidence_publication`이 같은 base/parent·SSOT·실패 경계를 검토했다.
V001을 독립 재현하고 수정 후 신규23개를 직접 실행해23PASS/실패0/skip0를 확인했다.
최종 패스에서 고정 묶음의 -S CLI 결과를 직접 재현했고 누적95파일(inventory94+self1)·94개 크기/SHA·
최종 소스2개 SHA·337개 정적 점검·초기 파생 로그의 경로치환만 수행됐음을 독립 대조했다.
부모87파일 중 문서/CI/Plan/attributes4개만 바뀌었고 과거 Evidence/producer/TF runtime은 불변이다.
48/370 PASS·skip0는 제출 원본 로그를 대조한 것이며 reviewer가 전체370개를 다시 실행한 것은 아니다.
상대링크·credential/개인경로·diff 검사도 통과했다. reviewer 보조 검사의 cp949 기본 읽기 오류는 UTF8 지정으로
수정한 환경 문제였고 제품/테스트 실패가 아니다. 최신 main을 fetch해 base 불변도 확인했다. 추가 차단 finding은 없다.

판정은 **오프라인 묶음 검증기 구현·모의 검증 및 기존 Draft PR 증분 게시 범위에 적합**이다.
실제 AWS/IAM/보관·독립 읽기·예산/Owner 수락·실행 승인·희철 인수는 후속으로 남는다.
이 audit는 실제 실행/merge/배포·외부 메시지 승인이나 희철의 인수를 대신하지 않는다.
