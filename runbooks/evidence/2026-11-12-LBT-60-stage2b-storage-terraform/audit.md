# LBT-60 · 2B 저장소 Terraform 오프라인 구현 audit

2026-11-12 KST. 사용자 PRE_MERGE_AUDIT.md 전체·repo CONTRIBUTING 및 기존 소비자/배포안을 확인했다.
요청은 2B Terraform 구현·오프라인 Mock 검증·기존 Draft PR56 반영이다. 실제 계정 API·배포·설정 변경·Slack 전송은 제외한다.

## 검토 버전과 전체 범위

- base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `09fbbd97722df38cfe428ef60ac715eb9370154a`,
  branch `codex/docs/LBT-60-dr-stage2-preparation`. 새 HEAD는 최종 Git commit으로 식별한다.
- base→HEAD 전체 누적 diff, staged/unstaged/untracked 및 ignored 실행 의존성을 대조한다.
  [validation.json](validation.json)은 누적 파일별 목적·SHA256·크기와 실행 소스 해시를 담는다. 자기 자신만 self-hash에서 제외한다.
- 신규 standalone root의 main/variables/outputs·mock test·safe example·README·동일 provider lock,
  CI 추가와 Plan/배포안·연결 문서를 포함한다. 기존2A 원본/receipt·지난 audit/validation은 그대로 보존한다.
- 기존 Slack/consumer HCL·Lambda/ASL·업무 코드·dependency 버전은 변경하지 않는다.
  root는 data source·import·외부 스크립트·업로드/Invoke를 포함하지 않는다.
- HTTP/Connector/Realtime/DB physical schema·제품 runtime 계약은 해당 경로가 이 infra repo에 없고
  이번 변경이 업무 통신/데이터/기동을 바꾸지 않으므로 적용 제외다. 저장소 producer/consumer 경계는 적용 대상으로 검토했다.

## 최신 SSOT 및 추적성

Jira [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문·댓글11215(11:51:16 KST 설계 증분 인수까지),
Confluence [2A 독립 QA 기준](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813) v2를 직접 조회했다.
2A 부분 PASS_SCOPED·독립 수신 미확인·비용/Owner/보존/PM 인수 보류를 유지한다.
사용자가 선택한 2B 설계와 역할 수락/PM 생성·예산·고영향 실행 승인 및 공식 G5/G6는 구분한다.
공식 [S3 조건부 쓰기 정책](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html)과
[Terraform provider Mock](https://developer.hashicorp.com/terraform/language/tests/mocking)을 직접 확인했다.

아래 경로의 Terraform 파일은 `aws/terraform/environments/osaka/dr-evidence-storage/` 기준이다.

| 요구사항·원문 | 구현/문서 위치 | 이번 자동 검증·실측 Evidence | 공백·판정 |
| --- | --- | --- | --- |
| 사용자: 별도 root, 기본 비생성, 실제 AWS 변경 금지 | main.tf:1, variables.tf:1, CI:79·README 오프라인 절차 | Mock default 0·enabled 10, 모든 run command=plan/mock provider. 계정API·backend 연결0 | 코드/Mock 범위만 충족. 실제 deploy 없음 |
| 계정/리전·정확한 새 bucket/Trial | main.tf:10·locals, variables.tf:8/18/29 | foreign-account/bucket·Slack 재사용·path/wildcard/overlong Trial 거부 | 이름 가용성/실소유자·실제 backend/key 미검증 |
| writer/QA 최소권한·신뢰 분리 | main.tf:97/106/124/133, variables.tf:38/50 | exact-trust/action/prefix, root/wildcard/foreign/session/overlap 거부·inventory exact prefix | 실 Principal·AssumeRole·SCP/Boundary·세션 조건/서울 비의존 경로 미검증 |
| 생성 전 역할 수락·예산/보존 승인 | variables.tf:69, README 입력표 | 누락/blank approval refs 거부 | 문자열은 승인 진위 확인이 아님. 실제 참조/수락 null 유지 |
| SSE-S3·공개차단·Owner·Versioning·TLS | main.tf:25~94 | Mock protected_storage·bucket policy 범위/Condition 검사 | 실제 S3 상태/거부·원본 readback 미실행. KMS 범위 제외 |
| 조건부 생성 강제·기존 producer 호환 | main.tf:66/106, storage.py put_once | absent/other header Deny 구조, writer StringEquals*·ObjectCreationOperation true, 암호화header 필수정책 없음 | 실제403/412/409 동작은 미검증. Mock이 IAM evaluator가 아님 |
| 30일+QAhold·자동 삭제 금지·월5 USD 설계 | main.tf prevent_destroy6개, outputs.tf:12, README/배포안 | force_destroy=false·출력값/expiry false, no Lifecycle/KMS/Budgets 자원 검토 | 30일 시간강제·WORM·billing hard cap 아님. PM/Owner/정리 승인 대기 |
| 기존 2A Evidence·4NV/HOLD 유지 | 정적 Plan·outputs.tf:12·기존 raw/index | 원본 SHA/parent 비교, 기존 저장소/Slack Fake25 PASS | 기존 실측 송신 source da2dfb9, 이번 AWS/Slack 재시험0 |

## 수정 전 finding과 재검증

| ID·심각도 | 위치·재현/근거 | 영향·수정·필요 회귀 |
| --- | --- | --- |
| T-001 / Low (테스트 구성) | 초기 offline.tftest.hcl:164, 생성 true에서 필수5개 입력을 동시에 비우고5개 expect_failures 지정 | writer validation 실패에 의존하는 QA validation 오류가 해당 실행에서 보고되지 않아 `Missing expected failure`;5 PASS/1 FAIL/12 SKIP. 사용자에게 수정 전 보고 후 누락 입력5개를 독립 run으로 분리. 각각 거부함을22개 최종 테스트에서 확인 |

최초 [실패 로그](initial-mock-tests.log)를 보존했다. 당시 코드는 미커밋 상태였고 별도 전체 소스 hash는 수집하지 못했다.
실패 지점/선언과 실행 결과는 로그에 남아 있으며 최초 실패를 PASS로 덮어쓰지 않는다.
최종 실행은 validation의 소스 파일 SHA로 묶이며 [Mock22개 최종 로그](mock-tests.log)와
[기존 Fake25개 로그](runtime-regression-tests.log)를 별도로 연결한다.

## 실패·보안·수명주기 분석

- **입력:** creation false에서는 모든 identity/승인 null로0개다. true에서는 각 필수값을 검증한다.
  동적 bucket/prefix는 엄격한 문자/길이/계정 제한, Trial prefix는 고정 경로에서 생성한다. 예제는 자동 로드되지 않는다.
- **trust/권한:** 정확한 같은 계정 IAM user/role만 허용하고 역할 간 trust 집합을 분리한다.
  writer PutObject/GetObject·QA GetObject/GetObjectVersion 및 선택적 ListBucketVersions 이외의 권한은 주지 않는다.
  상위 관리자·추가 정책 부착·Principal의 양측 권한/조직 정책 효과는 실제 검증 전이며 독립성 보증으로 확대하지 않는다.
- **저장소 우회:** IAM 조건부 Allow에 더해 bucket의 모든 Principal 대상 명시적 Deny로 보호된 prefix의
  조건 누락/다른 값 Put을 거부하도록 구성했다. ObjectCreationOperation은 AWS 문서 의미에 맞춘다.
  writer의 조건은 단일 객체 생성 경로를 허용하고 multipart 초기화는 허용하지 않는다. Copy/멀티파트는 이 시험 범위 밖이다.
  기존 producer에 없는 AES256 요청 header를 강제하지 않고 기본 암호화 및 추후 실제 객체 확인으로 한정한다.
- **생성/부분 실패:** role inline policy는 bucket 보호가 구성된 뒤 연결된다. apply 중 일부 자원이 생성된 뒤 실패한 경우
  실조회/state를 확인한 후 같은 승인 범위에서 조정해야 한다. 이름 충돌 시 기존 자원을 import하거나 다른 prefix로 자동 우회하지 않는다.
- **정리/변경:** S36개 prevent_destroy·force_destroy=false, 삭제 권한·자동 Lifecycle 없음.
  false/destroy를 종료 절차로 사용하지 않는다. HCL 제거·관리자 변경까지 막는 WORM 기능이 아니다.
  trial_id 변경은 역할 교체와 이전 prefix 접근 상실이므로 QA/보존 인수 없이 회전하지 않도록 문서화했다.
  Object Lock·30일 시간 강제·PM 미승인 자동 정리·claim/result 선삭제는 도입하지 않았다.
- **예산:** 월5 USD와 1/3/5 대응은 관리 절차다. 신규 Budgets/태그 활성화·운영 중단·Evidence 자동 삭제는 없다.
  실제 비용/보존 Owner·UTC기한·승인/정리 책임은 실행 전 별도 확정한다.
- **재시도/동시성:** 이번 root는 재시도/실행기/저장소 호출 코드를 바꾸지 않는다. 기존 bounded readback·동일/상이 bytes 충돌·
  증거 손상·부분쓰기·보고서실패·Slack 재전송 금지는 Fake25로 재확인했다. 실환경 경합/409/응답 유실은 미검증이다.
- VM/PTY/socket/session·DB migration lifecycle은 이번 변경 대상이 아니므로 해당 테스트는 제외한다.

## 실행한 검사·재현·한계

Windows, Terraform1.15.8/provider5.100.0. 새 root에서 `fmt -check -recursive`,
`init -backend=false -input=false -lockfile=readonly`, `validate`, `test -no-color`를 실행했다.
provider registry 설치는 있었으나 AWS 계정 API·실제 backend·실계정 plan/apply는 호출하지 않았다.
**최종 Mock22 PASS/실패0/skip0**, **Python3.12.14 기존 Fake25 PASS/실패0/skip0**다.
동일 명령은 root README·runtime 로그의 테스트 이름으로 재현 가능하고 저장소 requirements를 사용한다.
로컬 ignored provider cache/SDK/test dependency는 실행 환경일 뿐 새 비공개 입력/credential은 필요 없다.

이번 로컬에서 기존2개 root의 Terraform Mock6+8·전체 runtime322/contract138은 반복하지 않았다.
변경된 CI는 기존 전체 suite에 새 root22개를 추가하며 새 HEAD 결과는 push 후 별도 확인한다.
과거 CI43143872483은 parent09fbbd9 근거이며 이번 구현 테스트로 소급하지 않는다.

validation inventory 재현은 repo root에서 Python으로 다음과 같이 한다.

```python
from pathlib import Path
import hashlib, json
v = json.loads(Path('runbooks/evidence/2026-11-12-LBT-60-stage2b-storage-terraform/validation.json').read_bytes())
for row in v['inventory']:
    raw = Path(row['path']).read_bytes()
    assert len(raw) == row['bytes'] and hashlib.sha256(raw).hexdigest() == row['sha256']
```

실제 AWS/IAM 정책 효과·생성/원본 보관·버전 고정 독립 읽기·SSE-S3 readback·비용/수신·2C/DR은 미실행이다.
2A 전체 인수 및 기존4NV/HOLD는 유지하며, Mock PASS를 실제 저장소/DR PASS로 확대하지 않는다.

## 독립 리뷰

분리된 reviewer `/root/review_slack_evidence_publication`에 동일 base·parent·전체 diff·최신 SSOT·
초기/최종 테스트와 입력/권한/수명주기 경계를 전달했다. reviewer는 fmt/validate/Mock22개를 직접 재실행해
22 PASS/실패0/skip0를 확인했다. 누적71파일=inventory70+self1·70개 SHA/크기·실행소스8개 SHA·
정적266개 점검·상대링크·credential/diff 검사·기존 Evidence 불변과 초기/최종/Fake 로그를 독립 대조했다.
확인된 새 차단 finding은 없다. T-001 수정 후 테스트 공백이 해소됐고 초기 실패/skip도 보존했다.
최신 main을 fetch하여 base 불변을 확인했다. 최종 리뷰 문구 갱신 후 audit SHA를 inventory에 다시 반영했다.

판정은 **오프라인 2B 저장소 IaC·Mock 및 기존 Draft PR 게시 범위에 적합**이다.
실제 backend/정책·SCP/Boundary·보관/독립 읽기·비용/Owner 인수 및 생성/쓰기/정리 승인은 남아 있다.
희철 독립 QA·PM 승인·2A/2B 전체 인수와 구분하며 이 audit로 merge/apply/전송을 승인하지 않는다.
