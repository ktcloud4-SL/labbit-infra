# Stage 2A 증분 검토

## 고정 기준과 범위

- 목적: LBT-60 Stage 2A-06의 실제 자원/보존 원본 확인 및 최종 인수 공백 정리. 2B/2C 또는 전체 DR AC를 낮추지 않는다.
- 브랜치 `codex/docs/LBT-60-dr-stage2-preparation`, 시작 HEAD `649b7efe2ca315de6228638a5e3cf5e2866f785d`, PR base/main `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`.
- 시작 working tree clean. 이번 변경은 `.gitattributes`·Slack Runbook 최신 안내·이 Evidence 묶음만이다. Python/Lambda/Step Functions/Terraform/CI/Plan/기존 시험 원본 변경 없음.
- PR 누적179개 파일의 목록/파일 SHA/실행 소스 및 심층 검토 이력은 [직전 validation](../2026-11-18-LBT-60-listbucket/validation.json)과 [audit](../2026-11-18-LBT-60-listbucket/audit.md)를 상속한다. 이번 reviewer가 누적 코드를 전부 다시 심층 검토했다고 주장하지 않는다. 전체 PR 파일 inventory와 선행179개 파일의 바이트 보존/의도된2개 변경은 새 validation으로 대조한다.
- 로컬 `.local/stage2a-20261118/readback.py`, `verify_originals.py`, `publish.py`는 AWS CLI 읽기 응답을 수집·안전 필드로 추출·복사한 일회성 helper다. 배포/런타임 의존성이 아니다. 고정 metadata 요청과 변환 동작은 새 `raw/*.json`의 command/시각/결과 및 이 기록에 남긴다. State 원문과 로그 message는 공유하지 않는다. helper 자체는 source SHA와 함께 제한 로컬에 남긴다.

## 원문·적용 범위

- 사용자: “2A 남은 작업 이어서 진행… 실제 AWS 상태부터 확인… 다른 작업 영향 변경은 먼저”. 실제 변경/전송은 없었다.
- Jira LBT-60 본문 및 댓글11217/11218(11/17 갱신)/11229(11/18 10:06 KST) 직접 조회. 2A03 PASS_SCOPED, 역할 분담 수락과 자원별 최종 승인 미인수 구분, 2B Reader 미검증, 4NV/HOLD 확인.
- Confluence62881813 **v8 (2026-11-18T00:49:52.904Z)** 직접 조회. 최상단의 2A06 BLOCKED와 과거11/12 내역을 구분.
- 사용자의 추가 확인 요청에 따라 같은 페이지 footer댓글64782338(답글없음, 추가page없음), G5/G6인수표63275012v10과 Rovo검색2개를 확인했다. PM의 역할 분담·필요한Evidence30일 방향은 이미 기록돼 있어 재승인 필요 항목으로 취급하지 않는다. 구체적인 금액/최종UTC/자원별 협의 결과와 분리한다. 첫 footer조회는 repliesPerComment최대값 오류로 실패했고25로 바로잡은 조회는 성공했다.
- 사용자가 이전에 전달한 희철 회신의 “담당·비용·보존 기한에 대해서는 광근님께 결정 요청드리겠습니다”와 이번 확인을 반영했다. PM문의는 희철 기존 진행 건이다. 서빈의 실무 실행/자료 준비 책임과 PM문의 담당을 혼동하지 않으며, 별도 PM/사용자 중복 승인 질문을 추가하지 않는다. 사적 원문 직접 조회는 미실행으로 구분했다.
- CONTRIBUTING.md 직접 확인: main직접push 금지, Secret/credentials/state 원문 게시 금지, 공통 DR 변경의 관련 리뷰. 새 IAM/네트워크/DR 실행 변경은 없다.
- 연결 Slack의11/12이후 LBT-60 검색에는 결과가 없었고, 사적 Discord 추가 결정은 이번에 직접 확인하지 못했다. 검색0건을 승인 부재의 절대 증명으로 쓰지 않는다.
- HTTP/OpenAPI·Connector·Realtime·DB migration·Runtime·Backend owning SSOT: 이번 파일 diff는 metadata 관측과 문서만이며 해당 계약/consumer를 변경하지 않아 상세 적용 없음. 네 필수 gate는 기존 판정을 유지한다.
- AWS 공개 비용 태그 활성화/Secrets Manager 가격 원문 확인. 일반 가격 예시를 이번 Osaka의 확정 청구액으로 변환하지 않았다.

## 수정 전 findings

| ID·심각도 | 시작 HEAD 파일·라인 | 재현·근거 | 영향·대응 |
| --- | --- | --- | --- |
| F-2A-01 / P3 문서 현재성 | runbooks/operations/aws-dr-slack-trial.md:3~5 | 시작 HEAD는11/12 최신 안내, 독립 수신 대기. Jira11217 및 오늘 부재/State8과 다름 | 최신 날짜·직접 근거를 최상단에 추가. 과거 기록·7일 후보는 역사로 보존하고 현재값으로 재사용 금지 |
| R-2A-02 / 운영 주의, 코드 결함 확정 아님 | aws/terraform/environments/osaka/dr-slack-trial/main.tf:130·137·156·185의 Sender 선언, 실제 State8 | 원래 provision_trial=true면4 Sender 자원이 다시 선언됨. 현재8개에 과거 tfvars를 적용할 경우 재생성 예상. 실제 plan/apply 미실행 | Runbook에 과거 생성 절차 재사용 금지. 기존 Terraform 수정/실제 변경 없음 |
| GAP-2A-03 / 인수 공백 | Jira11218/11229·Confluence62881813v8; 비용 raw | 자원별 최종 PM 승인·UTC기한·실비용/배부 근거 미인수, Purpose/Jira Inactive | 승인/비용을 날조하지 않고 BLOCKED. 구체적 보존·검토일·상한 후보를 승인 전 안건으로만 제안 |

위 내용은 문서 수정 전에 사용자에게 보고했다. 확인된 소스 구현 결함/실제 서비스 장애를 주장하지 않는다.

## SSOT 추적성

| 요구사항/AC | 원문·버전 | 변경/근거 | 자동 검증·실제 실행 | 남은 공백/판정 |
| --- | --- | --- | --- | --- |
| 2A03 실제 수신·중복 관측 | Jira11217 | README/원문 링크. 이번 새 Slack 조회/전송0 | 기존 희철 독립 수신 인수를 재사용, 새 시험으로 세지 않음 | PASS_SCOPED 범위 유지 |
| 12자원 현재 생존/처분 | Jira11218·Confluencev8 | README12행·raw4부재·State8·historical4삭제 | 실제28 CLI 중 관련 metadata; 목록/응답/삭제로그 정합성 검사 | 현재 상태 확인. 당시 최종 조직 승인 원문 미인수 |
| 원본 보존·무결성 | 2A06·11/12 snapshot | raw4개 고정VersionId/크기/AES256/SHA | 실제GetObject4/4 SHA 일치; S3보호·목록 확인 | admin3 실행자 확인, admin5독립Reader 대체 금지 |
| CloudWatch 보존·잔존 | Jira11218 11/17 정정 | raw logs/log-streams/event-presence | 실제 retention30, 3스트림/15이벤트/각marker4개 | 메시지 원문 미공유·HTTP/page별원본 미수집; 완전성·2B인수 미증명 |
| 담당·정확UTC·비용 | Jira11218/11229·Confluencev8 | README담당과승인상태, 비용raw·결정안 | 실제CostAllocationTags Inactive, CE0/Estimated 범위 확인 | PM자원별 승인/비용배부자료/최종UTC 미인수, BLOCKED |
| 비간섭·변경 전 알림 | 이번 사용자 요청 | raw명령allowlist·읽기만; TF/Plan/runtime 무변경 | 새 AWS 쓰기/Invoke/SecretValue/업로드/삭제0 | 영향 변경이 필요한 경우 별도 알림 후 진행 |
| 4NV·HOLD·범위 분리 | Jira11229·계약기존 | README 현재gate·2B/2C구분 | 문구·변경범위 검증 | 실제DR/RTO/RPO·2BReader·2C미인수 유지 |

## 실패·보안·수명주기

- 명시적 ResourceNotFoundException/NoSuchEntity 4건 및 Lifecycle/ObjectLock 명시적 미설정2건을 성공22건과 구분했다. AccessDenied를 부재로 대체하지 않는다. CLI exit254 자체만으로 삭제를 판정하지 않는다.
- State는 HEAD와 최신GET의 별도 요청이며 원자적 스냅샷/VersionId고정GET이라고 과장하지 않는다. 원문 SHA와 관리 식별자만 남긴다. 이2A조회는2C State이관 검증이 아니다.
- S3원본은 각 VersionId 지정과 expected bucket owner를 명시했다. SHA기대값은 기존11/12 snapshot, 전체4개 모두 비교했다. ETag를 SHA256으로 대체하지 않는다.
- log 조회는 고정된11/12 창의 잔존 확인. CLI 자동 페이지 수집은 활성화됐지만 페이지별requestID/raw응답과 완전 수집을 입증하는 CollectionJournal은 새로 만들지 않았다. parsed응답digest의 원본messages는 이 묶음만으로 재계산할 수 없다는 한계가 있다.
- Secret metadata만; Webhook값/credential/TFstate원문 미게시. bucket policy의 Principal*는 TLS Deny이며 공개Allow가 아니다.
- 현재8개 보존은 계속 보관/Secret비용 발생 가능. 일반 publicblock/versioning/TLS는 관리자삭제를 막는WORM이 아니다. 미래 날짜·1USD는 제안/검토기준이고 자동삭제/하드캡/PM승인 아니다.
- Sender부재는 정확한2A함수에만 한정한다. 다른 Slack앱/서울Alertmanager/2C함수가 전송 불가하다고 주장하지 않는다.
- 취소/UNKNOWN/재시도/동시성/재시작 구현은 무변경. 상태관측은 시점성으로 이후 변화를 보장하지 않는다. 리소스 재사용/자동cleanup/복구 명령 경로를 추가하지 않았다.

## 테스트와 두 번째 검토

이번에는 실행 코드가 바뀌지 않아 Python506/계약138/TF Mock10 등을 다시 실행하지 않았다. 직전 HEAD의 성공과 **오늘 새 실제 AWS 조회/자료 검증**을 구분한다. 새 payload/원본 SHA·28receipt·예상 부재6·State8·정확 ResourceSet·논리적보호조건·문서링크·민감정보 및전체 파일diff를 검증한다. skip된 동작 테스트를 통과로 표시하지 않는다.

독립 reviewer `/root/review_stage2a_closure`는 최신 Jira/Confluence 원문과 이번 새 문서/Evidence를 별도로 검토하고 차단 결함 없음으로 보고했다. Receipt28/28 및 inventory215/215(자기포함216파일) SHA·크기를 독립 재계산했고, 선행179중177보존/의도변경2/신규37을 대조했다. 리뷰어 시점의 자료검사는166개였고, 생성된 verification/validation 파일까지 포함한 부모의 최종 재검사는168개 통과다. 두 경미 문구(State 요청 비원자성/TF행위치)를 수정했다. 리뷰어 검사에서 cp949 디코딩/목록형식 가정으로 발생한 초기 helper 오류2건은 UTF-8/list구조로 바로잡아 재검사했으며 제품/자료 결함이 아니었다. 최종 audit/validation 메타데이터 갱신은 부모가 수행했다.

리뷰어의 범위는 이번 새 문서/Evidence와 선행 inventory 보존이며179파일 심층 재실행은 아니다. 실제AWS 재호출·admin5독립Reader·runtime/TF재실행은 하지 않았다. 로컬 자료 검증 범위를 충족했으나 **2A 전체 완료나 운영 실행 승인으로 해석하지 않는다**. 최초 검토 시점에는 로컬 미커밋 상태였고 원격 push/PR 갱신·Jira/Confluence 수정·외부 전송이 없었다.

### 사용자 후속 회신·게시 범위

사용자가 전달한 희철 최신 회신은11/12 PM 역할/필수Evidence30일/로그30일 방향을 재확인하면서 자원별 종료UTC·구체적 비용은 별도 확정되지 않았다고 명시했다. README에 이 사실과 증분 QA 요청 상태를 추가했고 기존 PM 답변 자체를 다시 기다리는 것으로 표현하지 않는다. 이후 사용자가 “순서대로 진행”을 요청해 **검토한2A 자료를 기존 Draft PR56에 게시**하는 범위를 승인했다. 이 증분 게시의 commit은 이 기록을 포함한 commit이며, 입력 AWS 조회의 tested source는 여전히649b7ef다. Jira/Confluence 수정·희철에게 직접 메시지 전송·새AWS변경은 이 게시에 포함하지 않는다. 실제 push/CI결과는 PR 최신HEAD와별도게시기록에서 확인한다.

## 판정

실제 AWS 상태/원본 확인과 검토 가능한 처리표를 준비한 범위다. **2A-06은 최종 담당·기한·비용·승인 근거 인수 전 BLOCKED**, 2B독립Reader·2C실통합·4NV/전체HOLD는 유지한다. Audit는 push·PR·merge·외부 메시지·AWS변경 승인이 아니다.
