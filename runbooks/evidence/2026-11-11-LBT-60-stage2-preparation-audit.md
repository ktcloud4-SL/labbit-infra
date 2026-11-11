# LBT-60 · 2단계 실환경 시험 준비 audit

2026-11-11 Windows/PowerShell. 요청은 2단계 사전 준비다. 실제 AWS 조회/리소스 생성/권한 변경,
Secret 값 조회·등록·Slack 전송을 하지 않는다. 기존 Draft PR HEAD도 바꾸지 않고 로컬 후보로 남긴다.

## 범위·SSOT·전체 diff

- Repository ktcloud4-SL/labbit-infra / branch codex/feat/LBT-60-dr-precheck-executor.
- Cumulative base f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd, parent HEAD5e1adf5debb16fccb52d282ca718f4b8ff75a2d5.
- Remote branch와 HEAD 일치 및 main960470ebbe8221fb8152df10a0f26a7bc5439f42 확인.
- PRE_MERGE_AUDIT.md·CONTRIBUTING.md를 다시 읽고 staged/unstaged/untracked 전체와 consumer 경계를 확인했다.
- 최신 Jira [LBT-60 댓글11209](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11209)는
  exact HEAD5e1adf5를 1단계 오프라인 PASS_SCOPED로 인수한다. 독립 JSON114조건/합성 해시30개/참고2개 검토는
  담당자 보고이며 개인234개 CI는 미실행이다. 이번 작성자가 개인 QA를 실행한 것으로 주장하지 않는다.
- [LBT-200](https://samsunglions.atlassian.net/browse/LBT-200) 최신 본문/Assignee 경훈을 직접 확인했다.
  기존 Alertmanager 업무이며 이번 시험 채널/Webhook 관리자로 자동 배정하지 않는다.
- [공통 계약60850179 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
  [스터디63045633 v6](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/63045633),
  [인수표63275012 v1](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/63275012)을 재조회했다.
  스터디의 QA대기 및 인수표의 이전 HEAD는 당시 기록이며 최신 제한 인수는 댓글11209를 우선한다. 외부 문서는 이번에 수정하지 않는다.

이전 누적179파일 중176개는 parent와 이전 receipt SHA 바이트가 동일하다. 기존 수정은 .gitattributes,
operations/aws-dr-first-read.md, operations/aws-dr-slack-trial.md 세 개다. 새 Plan/audit/receipt를 포함해 총182파일이며
receipt 제외181개 inventory에 목적·해시·이전 검토 재사용 여부를 기록한다. 과거 동일 바이트 런타임·TF·계약·시험·Evidence는
stage1 audit와 선행 누적 audit를 재사용한다. 모든 과거 줄을 이번에 새로 읽었다고 주장하지 않는다.
실제 제품 HTTP/Connector/Realtime/DB migration/Application Runtime 변경은 없으며 관련 운영 계약은 기존 구현과 동일하다.

## 요구사항 추적성

| 요구사항·근거 | 구현/검토 위치 | 실행·검증 | 실환경·남은 공백 |
| --- | --- | --- | --- |
| 사용자: 2단계 준비, 실제 변경/전송 금지 | dr-stage2-preparation.plan.json:1, slack-trial.md:118 | 양쪽false·null 승인입력·문서용JSON 확인, 실제 호출0 | 채널/Principal/승인/비용/작업창 미확정 |
| 독립 Slack 첫 시험·기존 설정 보호 | 기존 TF main.tf12개, SDKZIP·이전 후보tfvars 그대로 | ZIP/SHA·멤버와 현재runtime/판정 소스 대조; runtime/TF parent동일 | bucket/state 충돌·quota·IAM/SCP/Boundary·Secret 생성후ARN 미검증 |
| 주체별 권한 분리 | slack-trial.md:142 배포/업로드/Invoke/Secret등록/runtime/수신 | reader와writer범위·정확한ref·조건부생성 요건 문서 검토 | 정책 적용·실제 권한 성공을 입증하지 않음 |
| 실제 수신과 transport 결과 분리·중복/불명 보존 | slack-trial.md:156, Plan test_cases/receipt_rules | 기존 sender18PASS/skip0 + fake4종·같은키2회결과 동일·fake시도1회, disabled무접근 | SLACK_ACCEPTED는 fake결과; 실제 채널 수신/HTTP0 |
| 비용·작업창·중지/정리 | Plan proposed_calls·approval_inputs, slack-trial 권한/중지 절 | 총4회·30분·로그7일 후보, 상한/통화/작업창/정리Owner null 확인 | 금액 견적/예산승인 아님; Secret/S3/로그 보관은 작업창 후에도 비용 가능 |
| 후속 2B/2C와 분리 | first-read.md:124 | S3/KMS→Lambda/SFN 계획·승인·Evidence 경계 대조 | Slack SSE-S3 성공으로 KMS/SFN PASS 처리 금지 |
| 1단계 인수 범위·4NV/HOLD | LBT60#11209, Plan receipt_rules·두runbook | 코드변경0·참고합산없음·알림성공≠GO 재확인 | SingleWriter/기능/DR전환/공식RTO/RPO 모두 후속 |

## 수정 전 finding·회귀

| ID·심각도 | 위치·재현 | 영향·수정·재검증 |
| --- | --- | --- |
| S2-LOCAL/P3 | ignored prepare_stage2_slack.py 최초folder/RUN의 긴 경로, Windows에서 FileStore notification 생성 | WinError206으로 ENQUEUE_FAILED, helper가 notice_key를 읽어 KeyError. 사용자에게 먼저 보고 후 짧은 .local/s2-ID·s2-local-ID로 변경. 기존runtime미수정, 새로운 출력폴더에서4종/disabled 리허설 PASS. 최초로그는 KeyError이며 별도 path-diagnostic 로그에서 Win206/ENQUEUE_FAILED를 재현. 실패로그·불완전폴더는 보존 |
| S2-AUDIT/P3 | ignored audit helper의 review.plan.json raw비교, 최초43행 | 원문 Plan과 contract.encoded 정렬본은 내용은 같고 바이트가 달라 AssertionError. 사용자에게 먼저 보고 후 같은 canonical 직렬화 바이트와 대조하도록 수정. 최초실패/내용동일 진단은 대화 tool 출력에 보존하며 별도 초기raw로그는 없음. 원본/입력내용 변경 없음 |

독립 reviewer 권고에 따라 정상2회만 적던 호출 계획에 비활성 확인 전/후 각1회도 더해 총4회 후보로 명시했다.
이는 호출 승인이나 실제 장애 주입 계획이 아니다. 추가 confirmed runtime defect는 없다.

## 실패·보안·수명주기

- Plan은 실행기가 소비하지 않는 검토용 JSON이다. 승인 null·기본false·HOLD를 임의로 통과시키지 않는다.
  로컬SIMULATION 묶음은 실환경 업로드/증거가 아니며 실제 사용 시 새 RUN/owner/시각으로 다시 만든다.
- 로컬 업로드 후보는 manifest/선택notice 두 개뿐이다. claim/result는 별도 fake 폴더에만 있고 업로드 후보에 혼입하지 않는다.
  sender의 claim/result·UNKNOWN을 지우면 중복 억제가 사라질 수 있으므로 성공/불명 모두 보존한다.
- 실제 Secret ARN suffix·채널·Principal을 추측하지 않는다. 후보실계정값은 기존 ignored tfvars로만 관리한다.
  Webhook URL/Secret payload/토큰/개인키는 생성·조회·저장하지 않았다. JSON webhook_url은 스키마키일 뿐 값은 없다.
- SSE-S3/버전관리는 KMS·원본 발행자 인증·불변 보관을 입증하지 않는다. Seoul backend가 생성과정의 의존성인 점과
  Osaka sender의 S3/Secret 실행 경로를 구분한다. 실제 Seoul 장애 중 가용성은 미검증이다.
- 배포자/backend/IAMPassRole, 입력업로드/Invoke, Secret등록, 수신확인 권한을 분리한다. 정책 JSON 선언만으로
  IAM/SCP/Boundary·조건부 생성 강제 여부를 입증하지 않는다. 예산/보존/접근 검토 없이 실행하지 않는다.
- provision_trial=false는 정리 스위치가 아니다. 기존 prevent_destroy를 보존하며 중지는 enable_delivery=false,
  compute/데이터/Secret/Webhook 정리는 별도 대상·Owner·보존 승인으로 진행한다. 이번 생성자원은 없어 cloud Cleanup 해당 없음.
- 429/timeout/권한 실패 실주입은 승인하지 않았다. 모의 결과·실제 인수·미검증을 분리한다. Task/HTTP200은 업무승인 아님.
- 새 런타임 코드·라이브러리·migration·배포/trigger·네트워크·소켓 수명주기 변경은 없다. 로컬 준비/audit helper는 작성했으며 실패 출력/부분폴더도 보존한다.

## 시험·Evidence·독립 검토·판정

이번 실제 실행은 sender18 PASS/skip0과 ignored helper의 로컬4종(fake accept/timeout/429/NotSent) 및
disabled무접근이다. 같은키 재호출이 기존결과를 유지하고 fake transport가 각1번만 호출됨을 확인했다.
boto3.client와 실제 Slack post를 차단한 상태다. 모의 SLACK_ACCEPTED 문자열을 실제 수신으로 집계하지 않는다.
기존322/138/예제4/TF6+8/패키징/readiness는 HEAD5e1adf5 CI42980484944의 과거 근거다.
이번에 전체를 재실행하지 않은 이유는 런타임/TF/기존test 바이트 변경이 없고 새 변경이 준비문서/정적Plan뿐이기 때문이다.
초기실패1건을 보존했으며 최종 리허설 PASS로 숨기지 않는다. 실제 AWS/Slack0, commit/push/PR/Confluence쓰기0이다.

표준 재현 진입점은 기존 test_slack_delivery.py의18개와 workflow.begin/synthetic_request/notifications.payload/deliver다.
ignored helper는 추가 로컬 입력묶음 생성용이며 신규 운영 CLI가 아니다. 정확한 helper/로그/성공묶음 해시는 receipt로 고정한다.
성공묶음에는 candidate tfvars/backend·검토Plan/미확정항목·원본2개·메시지미리보기·Invoke후보·빈수신양식·fake결과가 있다.
개별판정/manifest해시·이전176개 재사용 범위를 독립 reviewer가 대조한다. 이 리뷰는 실제 권한/배포/수신 시험이 아니다.

독립 reviewer /root/review_stage2_preparation은 새 diff·SSOT·consumer 경계와 기존176개바이트를 직접 대조하고
sender18을 별도 재실행했다(skip0). 새 Plan/자료의 출처·권한분리·후속범위·미확정값을 확인했으며 최종 receipt는 별도 확인한다.
검토 범위의 **로컬 2단계 준비 자료**는 준비됐으며 실행 허가를 뜻하지 않는다. 실제 실행 전 채널/인증 관리자·Principal·
버킷/state/보존·작업창·비용·생성/등록/전송 승인과 최신 AWS 환경을 확인해야 한다. 기존 PR은5e1adf5 Draft 그대로다.
