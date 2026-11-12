# LBT-60 · Slack 실환경 시험 Evidence 게시 pre-merge audit

2026-11-12 KST. 목적은 기존 Draft PR56에 이미 실행한 제한 2A 시험의 Evidence를 게시하는 것이다.
이번 게시 과정에서 AWS 조회/변경·Slack 전송·외부 QA 메시지 발송은 하지 않는다. 사용자는 PR 반영과 메시지 초안만 요청했다.
`PRE_MERGE_AUDIT.md` 전체 및 저장소 CONTRIBUTING.md를 읽고, 아래 검토와 별도 reviewer 검토를 수행한다.

## 기준·전체 diff·적용 범위

- 저장소 `ktcloud4-SL/labbit-infra`, branch `codex/docs/LBT-60-dr-stage2-preparation`, Draft PR56.
- base `78a48c9b27a55128e6fc25e34087d44f11987cb2` / 게시 전 HEAD·실제 실행 소스 `da2dfb994d675b25f61b3f5d11ed39a0749298b9`.
  이 기록과 validation은 위 parent에 추가할 문서/Evidence를 검토한다. 최종 Git commit은 자기 자신을 해시할 수 없어 원격 PR HEAD로 식별한다.
- base→parent의 기존 8개 파일 전부와 staged/unstaged/untracked 새 게시 자료를 포함한다.
  파일별 변경 목적·SHA·base 대비 상태를 동반 validation inventory에 기록한다. validation 자신은 self-hash에서 제외한다.
- 기존 준비/게시 audit·validation 4개는 11/11 당시 역사 기록이다. 이전 준비 시점의 미배포·이전 PR51 상태와 누적 inventory를
  현재 상태로 해석하거나 지우지 않는다. 정적 preparation Plan도 운영 승인서/실행 receipt로 바꾸지 않는다.
- `.gitattributes`는 이 Evidence의 원본 바이트를 Windows/Linux에서 보존한다. runtime·ASL·IAM 정책·Terraform HCL·test·dependency 변경은 없다.
  TF root README 변경은 현재 실행 결과 링크뿐이다. 제품 HTTP/Connector/Realtime/DB migration/runtime 계약 변경은 적용 대상이 아니다.
  socket/VM 재시작·concurrency 동작은 이번 변경에서 새로 구현하지 않으므로 해당 없음이다.

## 최신 SSOT와 추적성

Jira LBT-60 본문·최신 댓글11212까지 직접 조회했다. 전체 Drill·G5/G6/RTO/RPO 인수와 제한 Slack 시험을 구분한다.
Confluence [62881813 v2](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813)의 2A-01~06/승인 Gate가
이번 QA 비교 기준이다. [60850179 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179)은 초안/과거 상태를
포함하며 최신 1단계 오프라인 인수·실환경 실행 상태를 소급 변경하지 않는다. 새 AWS 기술 사양/가격은 추정하지 않았다.

| 요구사항·AC | 구현/이번 게시 경계 | 자동 검증 | 실제 Evidence·실행 소스 | 공백·판정 |
| --- | --- | --- | --- | --- |
| 2A-01 disabled 외부 무접근 | 기존 slack_delivery.py:144 이후 guard, raw/disabled-probe.* | test_disabled_handler_never_initializes_store_secrets_or_http | da2dfb9 실제 Lambda DISABLED, request ID/UTC/system log | 실환경 접근 부재 직접 감사 추적 없음, 응답 단독 입증 금지 |
| 2A-02 HTTP 수락과 수신 분리 | 기존 slack_delivery.deliver/notifications._dispatch, trial/channel receipt 분리 | test_live_success_is_acceptance_only_hold_and_persistent_dedup, Fake SDK | 실제 S3 upload/readback·Secret·Lambda·HTTP200/SLACK_ACCEPTED; delivery_verified=false | 지정 수신자 인수와 다름 |
| 2A-03 채널 1건 | channel receipt·screenshot·RUN/timestamp | 공유 파일 SHA/정합성 대조; screenshot 육안 확인 | 11/12 02:11:20Z 메시지, assistant 인증 브라우저 관측 | 인간/독립 QA acceptance=false, 제한 permalink Git 제외 |
| 2A-04 중복 억제 | 기존 notifications._dispatch:109 이후 claim/result 경로, 전후 원본 | sender 성공/response-loss/claim-crash/statuses 테스트 | 두 Invoke 동일 key, claim/result SHA·VersionId 동일, 채널 1→1 | HTTP POST 직접 계수 미수집. 전역 exactly-once 보장 없음 |
| 2A-05 stop | raw/final-lambda.readback.json·stopped.*·final-disabled.plan.log | disabled guard 테스트, 종료 결과 교차 확인 | enable=false, 후속 DISABLED, 당시 final plan No changes | 정확한 readback 수집 UTC 누락. LastModified를 조회 시각으로 쓰지 않음 |
| 2A-06 종료/보존·비용 | raw/state-resources.txt·deployment receipt·IAM readback·trial closure | 12리소스 목록/Secret metadata·최소권한 원문 검토 | S3 버전·Secret·비활성 Lambda/IAM·로그7일·Webhook 보존, destroy 없음 | 실제 비용·정량상한·보존/폐기 Owner/기한·정식 PM 승인 근거는 인수 필요 |
| 소스·Evidence 무결성 | tested-source/index/raw·정적 Plan·기존 runbooks | 파일 SHA/bytes, S3 원본 쌍, semantic hash·RUN/owner/UTC·ZIP source 대조 | ZIP SHA=Lambda CodeSha256; runtime12개가 da2dfb9 Git blob/현재 소스 일치 | 해시는 공급자 서명/독립 진위 인증이 아님 |
| 4NV/HOLD·범위 분리 | README/trial-receipt와 기존 판정·Finalize 경계 | 전체 runtime/contract 회귀·공통 예제, SSOT 대조 | 실제 시험은 SIMULATION 알림 전달 경로만 | 2B/2C·Fencing/승격/DNS/Failback·공식 RTO/RPO 미검증 |

## 수정 전 findings와 대응

| ID·심각도 | 원본 위치·조건 | 관측·영향/기준 | 수정·검증 |
| --- | --- | --- | --- |
| PUB-01 / Low | da2dfb9 runbooks/operations/aws-dr-slack-trial.md:3 및 root README:3 | 새 실행 이후에도 현재형 미배포 표기로 읽힐 수 있음 | 사용자에게 수정 전 보고. 11/12 상태 링크와 11/11 역사 구분; 원래 기록 보존 |
| PUB-02 / Low | ignored live-trial.receipt.json:12 및 channel-receipt.json:7 | 개인 경로 그대로 복사하면 다른 PC에서 읽기 불가, 제한 permalink 게시 규칙 위반 | 원본 미수정, 파생 공유본/원본SHA/변환 내역/상대 참조. 전체 게시 diff secret/path/permalink scan |
| OBS-01 / 미검증 공백 | raw/final-lambda.readback.json:5, reviewer 지적 | LastModified는 설정 변경 시각. 수집 UTC 별도 미기록 | 수정 전 사용자 보고 후 trial-receipt.final_readback_observed_at_utc=null 및 README 한계 표시. 새 조회로 과거 시각을 꾸미지 않음 |

제품 코드 결함으로 확인한 finding은 없다. PUB-01/02는 게시 전 보완했다. OBS-01 및 승인/보존/비용/수신 확인 공백은
미해결 사실로 기록하고 전체 2A PASS를 선언하지 않는다. 후속 QA가 필요한 원본/권한은 별도 인수 대상이다.

## 보안·실패·재시도·수명주기

- byte-identical raw 복사와 파생 receipt를 명확히 구분한다. manifest/notice의 S3 재조회와 claim/result 전후 원본을 모두 보존한다.
  최초 비활성 시 Secret 등록이 정책 차단됐던 기록과 후속 분리 등록 성공·임시파일 수동삭제 후 부재 확인도 숨기지 않는다.
- claim의 token은 권한 없는 멱등성 nonce다. 실제 Webhook URL·Secret 원문·credential·tfstate·실제 tfvars·binary plan·ZIP은 게시하지 않는다.
  Secret ARN/VersionId·AWS 계정·시험 리소스 ID는 비밀값이 아닌 추적 metadata다. 제한 메시지 permalink는 파생본에서 제거한다.
- UNKNOWN/429/NotSent/Rejected 및 결과 저장 실패·claim 선점 후 중단은 기존 Fake 테스트로만 확인한다. 실제 장애 주입은 하지 않았다.
  claim/result 삭제·눈먼 재전송·기존 실행 기록을 성공으로 보정하지 않는다. 저장된 결과 재사용을 global exactly-once로 확대하지 않는다.
- 이미 생성한12개 자원은 보존 상태다. 이 PR은 destroy·전송 재활성화·IAM 변경을 실행하지 않는다.
  S3/Secret 자동 만료 없음·로그7일·prevent_destroy와 비용/담당 미확정은 잔여 위험이다. 별도 비용/폐기 인수 없이 “정리 완료”로 표현하지 않는다.
- prepared Plan의 승인 null은 그대로 둔다. 채팅 사용자 승인과 조직 PM/소유권·정량 예산 인수를 구분한다.
  단독 SSE-S3 시험은 정식 2B Evidence 불변 보관·독립 접근성·서울 장애 중 state 가용성을 증명하지 않는다.

## 테스트·독립 검토·최종 판정

동반 validation에는 이번 실행 명령·결과·실패·skip·모의/실환경 범위와 파일 inventory를 기록한다.
이번 로컬 runtime322개·공통 contract138개·예제4쌍이 PASS, skip0이다. 공유 원본36개와 변조 거부,
4개 바이트 쌍·Notice/RUN/Invoke·source 대조를 통과했다. README 재현 예제도 실제 실행했다.
기존 CI42987730038은 da2dfb9의 과거 결과이며 이번 게시 HEAD의 CI라고 소급하지 않는다.
오프라인 테스트/해시 재검증에는 AWS/Slack을 호출하지 않는다. 실제 결과는 이미 수행한 11/12 회차에서 가져온다.

초기 로컬 contract 실행은 하위 working directory에서 Python pointer의 상대 경로를 잘못 지정해 시험 시작 전에 실패했다.
올바른 ../../.local 경로로 고친 후 138개와 예제4쌍을 실행했다. reviewer의 최초 sender 실행도 SDK 경로 누락으로
4개 import error/14 PASS였으며 경로 지정 후18/18 PASS, skip0로 재실행했다. 코드 변경으로 고친 실패가 아니다.
추가 줄번호/README 검증 helper의 최초 호출은 Windows 기본 cp949 디코딩으로 원본 UTF-8 읽기에 실패했다.
명시적 UTF-8로 다시 실행해 줄번호와 README의36개 해시/4개 원본 쌍 검증이 통과했다. 공유 README 예제는 read_bytes를 사용한다.

독립 reviewer `/root/review_slack_evidence_publication`이 전체 PR diff와 최신 Jira/QA 원문, 원본36개·패키지/소스·Notice semantic SHA·
4개 Invoke 로그/ID를 작성자와 별도로 대조하고 sender18개를 실행했다. 원본/인수 경계에 새 차단 결함은 확인하지 못했고
OBS-01을 제안해 위와 같이 반영했다. 최종 전체49파일/validation inventory48개+self제외1개·실제 로그·
README 재현·credential 검사까지 reviewer가 재검토했고 새 차단 결함을 확인하지 못했다.

판정은 **제한된 시험 결과의 Draft PR 게시 범위에 적합**이다. 공유 Evidence와 인수 공백이 분리돼 있으며,
2A 전체 인수·LBT-60 완료·DR 승인·merge 승인·외부 메시지 전송을 뜻하지 않는다. QA 메시지는 사용자가 직접 전송한다.
