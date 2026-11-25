# 최종 범위 한정 인수 기록 — Pre-merge audit

## 기준·전체 변경 범위

사용자 요청은 LBT-60의 최종 인수 결과를 기존 Draft PR56에 반영하는 것이다. PRE_MERGE_AUDIT 전체와 CONTRIBUTING을 읽었다. 저장소는 ktcloud4-SL/labbit-infra, 작업 브랜치는 codex/docs/LBT-60-dr-stage2-preparation, publication parent는 `23df69b4ddc4e2560cd1b49c908ff2fb62c1bd7b`, PR merge-base는 `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`, 확인한 main은 `2f34902b2c805bd39429ff0e49fd8f725a4f83f5`다. 게시 HEAD는 이 기록을 포함한 커밋이며 정확 CI는 PR에 연결한다.

[전체 inventory](inventory.json)는 base부터 parent까지 모든 PR 파일과 이번 staged/unstaged/untracked 증분을 구분한다. 수정하지 않은 누적 구현·테스트·Terraform·계약·Evidence는 각 파일의 Git blob 및 로컬 SHA로 연속성을 검사하고 [선행 상세 audit](../2026-11-18-LBT-60-stage2b-operations-handoff/audit.md), Reader·2C audit/QA를 계승한다. 이번에 전체 제품 코드를 새로 재감사하거나 모든 과거 실환경 실행을 다시 했다고 주장하지 않는다. 원본 State·Secret·SDK ZIP·비추적 실환경 helper는 게시·실행하지 않는다. 이번 `.local` 생성 보조는 inventory/manifest 생성용이며 검증 재현에는 필요하지 않다. 게시된 verify.py는 읽기 전용이다.

새 증분은 추가 인수 기록·출처, 현재 운영문서 4개의 상태 연결, 바이트 보존 속성, 두 CI job의 로컬 기록 검증뿐이다. 기존 runtime/Adapter/Lambda/ASL/Terraform/입력 Plan은 수정하지 않았다. 외부 HTTP·Connector·Realtime·DB migration·Worker 기능 및 앱 runtime owning 계약은 동작 변경이 없어 이번 증분의 재검증 대상이 아니다. 이전 제품 변경의 검토는 누적 inventory와 선행 audit 범위로 남기며 그 인수 범위를 확대하지 않는다. Stage3 별도 브랜치·PR57은 수정하지 않는다.

## 직접 확인한 SSOT와 추적성

Jira LBT-60 본문·최신 댓글 11234/11235/11236/11241과 Confluence63275012 HTML을 직접 읽었다. Jira updated는 2026-11-19T09:38:41.523+0900, 최신 결정11241 updated는 09:38:41.492+0900이다. Confluence는 확인한 11/18 스냅샷에 운영 인수 대기 상태가 남아 있어 최신 증분은 Jira11241을 우선하며, 문서를 외부 수정하지 않았다. 보관한 댓글은 connector 정규화 JSON이며 HTTP 응답 원문 바이트·전자서명 인증으로 취급하지 않는다.

| 요구사항·원문 | 구현·문서 연결 | 자동 확인 | 실제 검증·공백 |
| --- | --- | --- | --- |
| 2A 최종 scoped QA /11234 | acceptance-status.stage2a, README 인수표, Slack 문서 상단 | 출처·상태·기존 봉인 바이트/기한 비교 | 과거 제출 readback/계획·Slack 독립 수신 QA 계승. 새 AWS·전송 없음 |
| 2B 최종 한정 운영 인수 /11241 | stage2b.status 및 owner_delegation/historical_reader_exception | Jira 원문 정규화 스냅샷과 비교, false/미보존/추가요구 종료 검사 | 기존 Reader2건과 운영 Evidence 한정. 과거 승인 원문·UTC 작업창·RequestId는 여전히 미확보 |
| 30일 미래 USD5=1+4 /11241 | budget·README 관리표 | 원문 USD5/1/4, 소급배분false·실비용NV·UTC 미생성 비교 | 실제 비용 귀속·하드캡 검증 아님. 신규 Owner 관리 목표 |
| 정확 UTC·수동 보존·담당 /11241 | retention 및 2A 후속 일정 | 원문 날짜, QA 미완료 유지·7일 재검토·자동삭제false 검사 | 기한 도래 자체가 폐기 승인 아님. 권한·보관 설정의 새 실제 readback 없음 |
| 2C 제출 Evidence·내부 건강 /11235·11236 | stage2c 및 후속 운영문서 | 출처 scoped, 기존 진단·Phase·Reader 파일 SHA 연속성 | 원래 Lag101/221/41 FAIL, 내부200×3 한정. proxy timeout·외부/업무 기능 미검증 보존 |
| 전체 인수·DR로 승격 금지 /11241 | completeStage2bAccepted=false, safety·not_accepted | 필수4 NV·LagFAIL·HOLD·false 값, 기존 코드/Plan 불변 검사 | Single Writer·실제 복구·Failback·공식RTO/RPO 인수 아님 |
| 원본 이력 불변 | 새11/19 패킷·기존11/18 패킷 분리 | 이전 누적 파일 해시, 새 manifest·링크·Git 바이트 속성, 기존 Reader 검사 | unsigned manifest이며 AWS 원본 진위·로그 전량 완전성까지 증명하지 않음 |

## 수정 전 findings와 처리

F-ACCEPTANCE-STATUS-01 / P3: parent23df69b의 `runbooks/operations/aws-dr-stage2c-followup-qa.md:54`가 최종 운영 QA·PM 예외 판단을 대기로 표시한다. Jira11241 이후 최신 상태로 읽으면 이미 종료한 판단을 다시 요구하고 범위 한정 인수를 누락한다. 정적 원문 대조로 확인했고 사용자에게 수정 전 보고했다. 현재 문서의 인수표·마지막 문단과 관련 준비문서 상단을 새 최종 기록으로 연결한다. 원래 봉인 패킷·과거 PENDING은 수정하지 않는다. 회귀 확인은 출처/현재 링크/미보존 및 false/HOLD 유지 비교다.

F-S2-COUNT-01 / P3: 독립 reviewer가 새 README.md:35의 초안 `계획·배포 receipt 16개`를 Jira11241의 `16개 신규 자원 계획/배포 receipt`와 대조해 수량 대상을 잘못 표현한 점을 확인했다. 자원 수를 receipt 수처럼 과장하므로 사용자에게 수정 전 보고하고 `신규 자원 16개의 계획·배포 receipt`로 바로잡았다. 출처·기존 인계 README와 수량 대상을 다시 대조했으며 실제 Evidence나 인수 범위는 바꾸지 않았다.

F-S2-MANIFEST-01 / P3: 독립 reviewer가 새 verify.py:33의 basename 제외 때문에 미등록 하위 `sources/validation.json`도 coverage에서 빠지는 것을 Mock으로 재현했다. 실제 패킷 누락은 발견되지 않았지만 파일 목록 검증의 공백이므로 사용자에게 수정 전 보고하고 루트 상대경로가 정확히 manifest.json/validation.json일 때만 제외하도록 수정했다. 하위 두 동명 파일을 각각 추가한 실제 임시 복사본이 manifest coverage 실패로 종료되는 회귀2개를 추가해 양 CI 플랫폼에서 실행한다. 오프라인 sealing 보조도 같은 제외 범위로 일치시켰다.

F-S2-CI-EXIT-01 / P2: 독립 reviewer가 workflow 초안60~62행의 Windows 단일 run 블록에서 첫 verifier nonzero가 뒤 unittest 성공의 LASTEXITCODE=0으로 가려질 수 있음을 확인했다. 사용자에게 수정 전 보고 후 두 플랫폼 모두 verifier와 회귀를 단일 명령의 독립 step으로 분리했다. 로컬 구조검사에서 4개 step의 각각 정확한 단일 명령을 확인한다. 첫 검사의 손상·HOLD 오승격 실패가 후속 회귀 성공 때문에 job PASS로 바뀌면 안 된다. 실제 원격 실패 주입은 이번 범위에서 하지 않으며 exact-HEAD CI와 reviewer의 실패 전파 재현을 구분한다.

그 밖의 미확보 RequestId·승인 원문·정확 작업창, 실비용 귀속, IAM inline 실제 조회/정책 실효, CloudWatch 전량 완전성, DR 기능은 확인된 신규 코드 결함이 아니라 명시된 증거·인수 한계다. 이번 변경에서 이를 임의 PASS로 바꾸지 않는다.

## 실패·보안·수명주기

- 전체 운영 플래그·HOLD 오승격, 과거 Plan의 예산 소급변경, 과거 Reader RequestId/승인창 생성, 보존 기한의 자동 삭제 전환을 문서·JSON·출처 교차검사로 막는다. 만기·비용 초과 예상은 담당 재검토이며 자동 처분 없음.
- 원본 Evidence를 덮어쓰지 않고 날짜별 추가 패킷과 현행 문서 포인터를 사용한다. manifest는 정확 바이트를 기록하며 Git 속성은 Evidence의 자동 CRLF/필터 변환을 막는다. 일반 텍스트의 누적 SHA 비교만 CRLF→LF로 정규화하고 Evidence는 정확 바이트로 비교한다.
- verify.py는 표준 라이브러리로 파일만 읽는다. manifest/inventory 경로는 resolve 후 root 내부인지 확인하며 AWS·SDK·네트워크·임의 명령 실행은 없다. 토큰·Secret URL·키·kubeconfig·State·복호화 로그·전체 Plan을 추가하지 않는다.
- 새 producer/consumer 런타임 상태, 멱등성·재시도·동시 mutation·재시작·채널 수명주기는 변경하지 않아 동작시험 대상이 아니다. 유효하지 않은 JSON/누락·해시 불일치/경로 탈출은 검증 실패이며 외부 mutation 없이 종료한다. 이 도구의 성공은 보고서 일관성만 뜻한다.
- ASL/Lambda·오사카 앱·AWS 권한/보존 설정·S3 업로드/삭제·Slack을 호출하지 않는다. CI에도 읽기 전용 검사만 추가하고 기존 최소 permissions=contents:read를 유지한다.

## 검증과 독립 두 번째 검토

검증 결과는 [validation.json](validation.json)에 기록한다. 신규 기록 일관성/전체 inventory 연속성, 로컬 상대 링크, JSON 파싱, Git diff·바이트/민감정보 검토, 기존 Reader verifier·회귀를 구분한다. 기존 Linux/Windows CI는 parent23df69b의 Actions44308563534 성공을 확인했으며 신규 HEAD 결과를 같은 것으로 대체하지 않는다. 새 CI는 양 플랫폼에서 신규 로컬 verifier와 기존 모의/계약/회귀를 실행한다. 이번 새 실환경 관측 0, 재실행하지 않은 과거 실환경 검증과 런타임·Terraform Mock 결과는 선행 CI/QA 자료로만 연결한다.

독립 reviewer `/root/review_activation_impact`가 최신 Jira11241·Confluence를 직접 읽고 전체 inventory·새 증분·봉인 바이트·인수/예산/보존/false 경계를 작성자와 별도로 검토한다. 최종 결과는 validation.json 및 PR에 기록한다. 변경 범위의 문서화·로컬 검사에 대한 판정이며 전체 PR의 새 실환경·보안 재인수나 merge 승인이 아니다. 잔여 위험과 후속 의무는 README 및 acceptance-status.json에 보존한다.

**최종 로컬 판정:** 독립 reviewer가 세 finding의 해소를 확인했고 추가 차단 사항은 없었다. 최신 댓글4개의 body/created/updated, manifest11개, 상대 링크41개, 전체 누적480파일(기존467 중461 불변 + 기존6 수정 + 신규13)을 별도로 대조했다. 신규 검사1013 PASS·회귀2 PASS/skip0, 경로 탈출은 외부 read 없이 거부 확인. 작성자도 Git diff/staged byte·source/runtime/TF/Plan 무변경을 재확인했다. 이 문서·오프라인 검사 증분의 게시 검토는 충족됐으며 exact-HEAD 원격 CI는 게시 후 PR Checks에서 별도로 확인한다. 기존 Reader/2C 로컬 회귀의 symlink skip 각1은 권한 한계로 남기고 새 CI 결과로 대체 주장하지 않는다. AWS·외부 전송·원본 재수집·실제 DR·전체 운영 재인수 및 merge 승인은 수행·판정하지 않았다.
