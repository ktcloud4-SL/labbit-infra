# LBT-60 · 2B Plan 입력 오프라인 audit

2026-11-12 KST. 사용자 PRE_MERGE_AUDIT.md 전체와 CONTRIBUTING을 읽고 적용했다.
실제 AWS 조회/업로드/변경·Slack 전송 없이 가능한 후속 준비로 Plan 입력 검토기를 추가한다.
기존 Draft PR56 게시와 실제 실행 승인·희철 독립 인수는 구분한다.

## 기준·전체 diff

- base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `4d6a94b5bb4a917ff6bb2c917ee53facd7d68a5b`,
  branch `codex/docs/LBT-60-dr-stage2-preparation`. publication HEAD는 이 기록이 포함된 commit이다.
- [validation.json](validation.json)은 base 이후 전체 변경 파일별 목적·크기·SHA를 기록하고 자신만 제외한다.
  신규 inspector/test/runbook·CI/Plan·관련문서/attributes·이번 Evidence를 포함한다.
  parent 누적103파일과 이전102개 inventory를 재대조하며 전체 diff의 계약/실행 영향도 확인한다.
  기존 심층 검토는 [선행 SDK audit](../2026-11-12-LBT-60-stage2b-storage-transport/audit.md)와 연결한다.
- probe/MemoryS3/verifier/SDK transport·Lambda/SFN/공통 판정·TF 선언과 과거 Evidence 바이트는 불변이다.
  이 infra repo에 제품 HTTP/Connector/Realtime/DB migration/runtime owning 경로가 없으며 업무 runtime을
  바꾸지 않아 해당 제품 E2E·DB/WSS/VM lifecycle은 이번 직접 검증 대상이 아니다.
- Python3.12.14, 기존 test dependency/SDK fixture 환경을 사용한다. 새 도구 자체는 표준 라이브러리와
  tracked probe/verifier 순수 입력/로컬 읽기 함수뿐이며, 개인 helper·profile·credential은 재현 의존성이 아니다.

## 최신 SSOT·추적성

[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문과 최신 댓글11215
(2026-11-12 11:51:16 KST), [Confluence 62881813](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813) v2를
이번 작업에서 직접 확인했다. 2A 독립 수신/보존·비용 인수 대기, 2B 설계만 인수·실행 미승인·4NV/HOLD 경계는 같다.
repo Plan·배포안·S3/IAM/SDK/probe/모의 CLI/검증기 producer-consumer와 연결했다.
새 기술 API/가격 변경은 없고 순수 로컬 JSON 검사이므로 외부 기술 웹 재조회는 해당 없음이다.

| 요구사항·원문 | 구현/정확한 위치 | 자동 테스트·실행 Evidence | 실제 검증·공백 |
| --- | --- | --- | --- |
| AWS/Slack 없이 후속 준비 | inspector.inspect/main, CI -S | socket/참조 open 금지·입력불변·site-packages 없이 CLI | 실제 AWS API/업로드/변경·Slack0. 로컬 디스크 copy 전제 |
| Plan exactbytes·요청 결합 | EXACT_PLAN_BYTES/REQUEST_PLAN_BYTES/SOURCE_LABEL/CANDIDATE_BUCKET/TRIAL | 공백 추가 SHA 불일치·소스/bucket/Trial 변경·미정Trial을 요청이 대신 확정하지 못함 | source 라벨·외부SHA의 출처/실제 Git/승인 진위는 미검증 |
| 승인/팀 수락 미기입 구분 | reference_state·기존9개결정+teamref | null/placeholder/기입 분리·참조값 비출력·조회없음·잘못된값 거부 | 현재10개MISSING. 참조 유효성/형식 의미·실제 ARN/승인권한/TTL은 검사하지 않음 |
| 선택설계/비활성/4NV | markers·strict equal·POLICY subset | false와0 구분·30.0/5.0/bool 거부·KMS/강제삭제/QA/GO 변조 거부 | full Plan/policy 검사 아님. POLICY 밖 필드·state·test_cases 실측 미확인 |
| 읽기·JSON·오류·실행 분리 | 기존 read_local/strict_json 재사용, 고정 결과 | 중복키/NaN/Infinity/oversize/잘못된요청·누락파일/UNC safe error, --live 거부 | 같은권한 악성교체·mapped network drive 자동탐지 제외. SDK 실행 gate와 연결하지 않음 |
| 근거 과대해석 방지 | 모든 report NV 또는FAIL·HOLD·false | 모든10개참조 기입·정적요청 일치 후에도 NV/HOLD | 실제 승인/실조회/독립QA·DR·RTO/RPO 미검증 |

최종 구현 라인과 실행 소스 SHA는 validation의 implementation_locations/source_binding에 연결한다.
현재 Plan의 [검토 출력](inspection.json)은 Plan 원본SHA와10개MISSING·미정Trial을 기록한다.
도구가 승인 원문을 확인하거나 새로운 승인 계약을 확정했다는 의미가 아니다.

## Findings·실패·보안·수명주기

초기18개와 최종18개 테스트는 모두 PASS·failure/error/skip0다. 초기 소스·로그 SHA와 결과를 보존한다.
코드 분석과 독립 재현 범위에서 확인된 결함은 없다. 따라서 finding에 따른 코드 수정은 없다.
초기 suite가 이미 PASS였다는 사실과 아래 미검증 경로는 구분한다.

- **입력/상태:** strict JSON·크기 제한·고정 marker/false·정수 정책값을 확인한다. 잘못된 입력은 안전 code와FAIL,
  유효 검토안은 NV다. 과거 PASS나 기입된 참조로 실행/QA 권한을 올리지 않는다. CLI exit0은 입력 검사가 끝났다는 뜻이다.
- **범위/계약:** POLICY에 나열한 일부 값만 검사한다. 요청이 없으면 candidate bucket 형식을 검사하지 않고
  어떤 경우에도 소유권·정책 적용·권한·보관 성공을 조회하지 않는다. 참조는 비민감 문자열의 존재만 분류한다.
  선정 SSE-S3/KMS 제외2개를 승인으로 합산하지 않는다. 해당 입력 형식은 로컬 검사 제안이며 팀 공통 승인 schema가 아니다.
- **보안:** 참조값/원본 JSON·오류·로컬 경로를 report에 출력하지 않고 고정 field/state/hash만 반환한다.
  참조 URI/승인 문서를 resolve하지 않는다. credential/웹훅/토큰을 입력하지 않으며 완전한 secret 탐지기는 아니다.
- **파일/동시성:** 원본 파일은 읽기만 한다. UNC/link/reparse 거부와 inode/size 확인을 기존 함수에서 재사용한다.
  안정된 로컬 디스크 copy가 전제이며 같은 권한 악성 교체·드라이브의 원격 매핑은 보증하지 않는다.
  공유 클라우드 상태·claim·socket/session·timer·writer/DB/VM 자원 생성/예약이 없어서 cleanup·재시도/재시작 실행은 해당 없음이다.
- **해시/관측:** 외부SHA도 신뢰 경로로 전달받아야 한다. CI 자체 계산은 내부 일관성만 확인한다.
  source 문자열은 실제 commit attestation이 아니고, 원문 승인·유효기간/관측TTL·Phase 순서도 검증하지 않는다.
  별도 SDK gate/승인 시스템이나 실제 실행 명령으로 연결하지 않으며 모든 cloud/approval/independent flags는 false다.

## 실행·독립 검토·판정

[초기 시험](initial-tests.log)·[최종18개](tests.log)·[전체 runtime](runtime-all.log)을 실행했고
test count/skip과 초기·최종 소스 SHA를 validation에 연결한다. 전체 runtime은408개이며 failure/error/skip0다.
모두 offline/Fake 경계다. 기존 SDK 테스트도 Stubber/fake HTTP만 실행하며 실제 account/네트워크 시험은 없다.
공통 contract/TF 코드는 불변이라 로컬138/Mock6+8+22를 반복하지 않았다.
parent CI43150164976의 PASS는 과거 근거이며 새 HEAD CI 결과를 게시 후 별도로 대조한다.

분리 reviewer `/root/review_slack_evidence_publication`이 신규18개를 직접 실행해18PASS/skip0를 확인했다.
참조 존재/승인 진위 분리, exactbytes 해시, 요청 결합, secret 비출력·무조회·항상NV/HOLD를 독립 검토했다.
전체408개는 제출 로그 대조이며 reviewer가 재실행한 것은 아니다. 최종 누적112파일(inventory111+self1),
111개 크기/SHA·최종2소스SHA·초기소스/로그SHA·408개 정적 항목 수를 독립 대조했다.
parent103 중 attributes/CI/Plan/연결문서5개만 변경됐고 과거 Evidence/모듈/TF는 불변이다.
현재 Plan으로 inspection.json의10MISSING·Trial미정·NV/HOLD도 정확히 재현했다. 상대링크·credential 패턴·
개인경로·diff 검사와 최신 SSOT 대조가 통과했고 확인된 결함은 없다. main fetch로 base 불변을 확인했다.

저장소 root에서 `python -m unittest discover -s scripts/tests -p test_dr_storage_plan.py -v`로 신규 시험을 재현한다.
inspection.json의 Plan SHA와 별도 검토한 원본 SHA를 대조한 뒤 runbook의 `-S` CLI에 전달한다.
inventory 재현은 다음과 같다(자기 자신인 validation.json은 제외한다).

```python
from pathlib import Path
import hashlib, json
v = json.loads(Path('runbooks/evidence/2026-11-12-LBT-60-stage2b-storage-plan/validation.json').read_bytes())
for row in v['inventory']:
    raw = Path(row['path']).read_bytes()
    assert len(raw) == row['bytes'] and hashlib.sha256(raw).hexdigest() == row['sha256']
```

판정은 **로컬 Plan 입력 검토 구현·오프라인 검증·기존 Draft PR 증분 게시 범위에 적합**이다.
실제 Owner/PM/Principal/작업창·생성/쓰기/부정 시험 승인과 실 AWS 보관·희철 QA·2A/2B/2C 인수는 여전히 남는다.
이 도구/audit/CI는 실행 준비 완료·운영 승인·2B/DR 완료를 대신하지 않는다.
