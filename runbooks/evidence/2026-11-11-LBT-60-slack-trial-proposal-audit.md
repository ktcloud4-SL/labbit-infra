# LBT-60 · Slack 단독 시험 배포안 audit

2026-11-11 Windows/PowerShell. 사용자 요청은 Slack 단독 시험 배포안을 준비하고 변경 내용을 먼저 제시하는 것이다.
이번 범위는 **로컬 작성·오프라인 검증**이다. AWS API/실제 plan·apply, 자원/권한 변경, Secret 값 등록,
S3 업로드, Lambda 호출, Slack 전송, 원격 push/PR 수정은 하지 않았다. 앞선 읽기 전용 조사 결과와 구분한다.

## 고정 범위·최신 원문

- 저장소: ktcloud4-SL/labbit-infra, branch codex/feat/LBT-60-dr-precheck-executor.
- PR base: f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd.
- HEAD/remote: 94eab9cacab115dc510f6636325cc30e2b33e531. 이번 후보는 미커밋 로컬 변경이다.
- 확인한 main: 960470ebbe8221fb8152df10a0f26a7bc5439f42.

사용자의 PRE_MERGE_AUDIT.md와 CONTRIBUTING.md를 읽고 base부터 HEAD 및 staged/unstaged/untracked 전체를 대조했다.
기존 누적 변경 163개 파일 중 160개는 HEAD 및 이전 inventory와 같은 바이트다. 기존 파일의 새 변경은
.gitattributes, CI, 기존 Slack runbook의 링크 추가 3개다. 새 root·문서·audit·receipt를 검토하고, 같은 바이트의
런타임·기존 Terraform·과거 Evidence는 [이전 누적 audit](2026-11-11-LBT-60-trial-handoff-samples-audit.md)와
선행 audit의 검토를 재사용했다. 과거 전체 파일을 이번에 새로 줄 단위 재검토했다고 주장하지 않는다.
파일별 목적·해시와 이전 검토 재사용 여부는 동명의 validation.json inventory에 기록한다. receipt 자체는 재귀 해시를 피하려고 제외한다.

직접 다시 조회한 SSOT는 [공통 계약 60850179 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
[인계 61276178 v12 §14](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/61276178),
[LBT-60 최신 댓글 11201](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11201),
[잔여 Gate 인수표 63275012 v1](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/63275012)이다.
PR 반영 직전 재조회에서 개인 독립 QA 230/230 CI 성공과 팀 샘플 인수를 확인했다는 담당자 보고를 확인했다.
이는 Jira/인수표 원문 확인이며 이번 작성자가 개인 저장소 CI 원본을 직접 재실행·검증한 결과는 아니다.
인계 v12의 개인 CI 미확인 표기는 당시 기록이고 최신 상태는 댓글 11201/인수표를 우선한다.
네 가지 NOT_VERIFIED와 HOLD, Slack 결과와 DR 승인 분리를 유지한다. LBT-60 전체 AC 완료가 아니다.
기존 인증은 앞선 턴에 조회한 [LBT-200](https://samsunglions.atlassian.net/browse/LBT-200),
infra main 960470e의 00-observability-secrets/03-data 및 GitOps 02668bb의 CSI/Alertmanager 설정을 참조했다.
이전 실제 메타데이터 조회를 이번 실행 결과에 포함하지 않는다.

전체 변경 및 consumer와 HTTP/Connector/Realtime/DB migration/Application Runtime의 적용 경계를 대조했다.
제품 API/VM/DB 동작은 바꾸지 않으며 기존 slack_delivery/handlers/notifications/storage의 소비 계약을 재확인했다.
Secret payload는 webhook_url이고 세 route는 같은 새 Osaka ARN을 사용한다. 합성 STARTED는 SIMULATION이다.

## 요구사항 → 구현 → 검증

| 요구사항·원문 | 구현·경계 | 자동 검증·실행 근거 | 실환경·공백 |
| --- | --- | --- | --- |
| 사용자: Slack 단독 배포안, 변경 내용 우선 제시 | 새 dr-slack-trial root, README, aws-dr-slack-trial.md | mock JSON plan 기본 0개·생성안 12개 | 실제 plan/apply·원격 변경 없음 |
| 사용자: 실제 자원/권한/전송 금지 | provision_trial=false/enable_delivery=false, mock의 모든 run은 plan | 존재하지 않는 AWS_PROFILE·metadata 비활성으로 8 PASS, 후보 입력 양쪽 false | 실제 배포자 권한 미검증 |
| 공통 계약: 결과·Gate·알림 분리 | 현 sender 바이트 재사용, 별도 state/role/bucket/Secret | sender 18 PASS, SIMULATION begin→fake transport 1회, 같은 키 재호출 시 추가 POST 없음 | 실제 채널 수신·새 S3/Secret/Lambda 미검증 |
| 독립 범위·최소 권한 | main.tf의 12 resource block: S3 6+Secret+log+role+policy+Lambda+invoke config | mock의 scoped GET/PUT·단일 Secret 3 route·잘못된 prefix/account/Secret/ZIP 거부 | 자동 trigger·SFN·4 task Lambda·DB/EKS 권한 없음 |
| 자원 보전·Secret 비노출 | versioning/SSE-S3/public block/TLS/owner, prevent_destroy, Secret 30일 보호 | mock 보관/암호화 조건 및 lifecycle 소스 확인 | 실제 보존/삭제·버킷 이름·quota·비용 미검증 |
| 기존 배포·판정 영향 제한 | 패키저/판정 코드 변경 없음, CI에 새 root 검사 추가 | package 4 PASS, YAML 파싱·CI step 확인, 기존 160파일 동일 바이트 대조 | 이번 로컬 후보의 원격 CI 미실행 |

## 수정 전 finding과 재검증

| ID·심각도 | 당시 위치·재현 조건 | 영향·수정·회귀 검증 |
| --- | --- | --- |
| ST-01/P3 | 새 root main.tf:105, 최초 fmt에서 한 줄 nested block | HCL 문법 거부. 사용자에게 먼저 보고하고 개행 수정, fmt/validate/mock 8 통과. 최초 출력은 대화 기록에 있으며 별도 raw 로그는 없음 |
| ST-02/P3 | tests/offline.tftest.hcl:43, collection과 tuple 비교 | 올바른 암호화 계획에서도 assertion 실패, 최초 7 PASS/1 FAIL. 먼저 보고한 뒤 one(rule)의 scalar 비교로 수정. 최초 로그·plan 진단 보존, 최종 8 PASS |
| ST-03/P3 독립 리뷰 | README.md:23-26, 저장소 루트에서 bare terraform 실행 | 새 root를 검사하지 못하는 재현 문서 오류. 먼저 보고한 뒤 네 명령 모두 -chdir 추가, reviewer 수정 확인 |
| ST-04/P3 최신성 | 이 audit의 수정 전 23-24행, PR 반영 직전 Jira 재조회 | 개인 QA 미확인 표기가 최신 댓글 11201과 불일치. 먼저 보고 후 근거 링크·보고 수준을 정정하고 receipt 재생성 및 독립 대조. 실행 코드·판정·테스트 입력 변경 없음 |

수정 후 검토 범위에서 추가 확인된 차단 결함은 없다. ST-02는 테스트 표현식 오류이며 자원 보호 구현 결함은 아니다.
기존 .local/deployment-sdk.zip에는 Slack 모듈이 없어 로컬 mock은 global SDK 경로만 기존 검증 패키지
trial-phase-sdk-final.zip으로 바꾼 fixture를 사용했다. 코드 전용 ZIP 부정 사례는 유지했다.
원본 테스트·대체 fixture·ZIP/sidecar 해시를 receipt에 기록했으며 과거 ZIP은 덮어쓰지 않았다.
CI는 현재 소스에서 표준 경로에 새 ZIP을 만든 뒤 새 root를 시험한다.

## 실패·보안·수명주기

- provision_trial=false는 최초 생성 gate이며 배포 후 정리 스위치가 아니다. 배포 후 false로 되돌리면
  bucket/Secret prevent_destroy가 계획을 거부한다. 중지는 enable_delivery=false로 한다.
  compute 종료·claim/result/Secret 보존·Webhook 폐기는 별도 정확한 대상 및 소유자 판단이 필요하다.
- Secret은 메타데이터만 만들고 version/URL/복사 작업은 포함하지 않는다. 서울 Secret/state/Pod Identity는 바꾸지 않는다.
  새 오사카 Secret 하나를 세 route가 공유한다. AWS 관리 키·SSE-S3를 사용하며 CMK/NAT는 추가하지 않는다.
- sender는 manifest/notice/claim/result GET, claim/result PUT, 정확한 Secret GET, 전용 로그 권한만 가진다.
  wildcard prefix·타 계정 버킷·서울 Secret 이름은 거부한다. 업로드/Invoke/배포자의 권한을 부여하는 코드는 없다.
- trigger/schedule/공개 invoke/SSM/DB/DNS/Argo 작업은 없다. 활성화해도 명시적 Invoke 전에는 전송하지 않는다.
  claim과 UNKNOWN의 보수적 한 번 시도 동작은 기존 런타임이다. 비동기 함수 재시도 0은 모든 중복이나 exactly-once 보장이 아니다.
- ZIP·sidecar 해시/SDK/모듈 확인은 로컬 일치 근거다. 서명·실제 Lambda/Linux·클라우드 발행자를 입증하지 않는다.
  버전관리는 불변 보관이나 삭제 불가 보장이 아니다. 관리자 변경·실제 인증/네트워크는 미검증이다.
- 기존 root/ASL/판정/provider 버전은 바꾸지 않는다. backend는 별도 키 후보이며 init은 backend=false로만 실행했다.
  provider 다운로드는 했으나 AWS 조회·원격 state lock/write는 없다. mock teardown은 실제 자원 삭제가 아니다.
- 제품 VM/PTY/Connector/Worker/DB/기존 서비스 동작을 바꾸지 않았다. 이 변경으로 서비스 정상·DR 안전을 입증하지 않는다.

## 실행·독립 리뷰·판정

작성자 실행: Terraform fmt/validate·mock 8, sender 18, package 4, fake SIMULATION 절차 및 JSON plan 개수, YAML 확인.
실제 cloud/HTTP/Secret 값/S3 업로드/Lambda 호출은 0, 실행한 테스트의 skip은 0이다.
8/18/4는 서로 다른 검사이며 reviewer 재실행분을 중복 합산하지 않는다. 로그 해시는 receipt에 기록한다.
full 315/contract 138/examples 4/기존 TF mock 6은 이번에 재실행하지 않았다. 현 런타임·기존 TF가 이전 commit과 같아
이전 audit/CI 결과를 과거 근거로 재사용한다. 새 root를 과거 TF 결과만으로 검증했다고 하지 않는다.
원격 CI/push/PR 수정은 하지 않았다. 기존 PR의 CI 성공은 94eab9c의 결과이며 미커밋 후보의 결과가 아니다.
위 미실행 기록은 배포안 오프라인 검증 시점 기준이다. 이후 사용자가 기존 Draft PR 반영을 명시 승인했다.
원격 반영·CI 결과는 해당 커밋과 PR Checks로 따로 확인하며 실제 AWS 생성/권한/전송 금지는 계속 유지한다.

독립 reviewer /root/review_slack_trial_proposal은 구현과 분리해 새 root·문서·기존 consumer/SSOT를 확인하고
sender 18/mock 8을 직접 재실행했다. ST-03을 제기하고 수정도 확인했다. 이전 동일 바이트 전체를 새로 줄 단위 검토한 것은 아니다.
최종 audit/receipt의 해시·개수·미검증 경계는 별도 최종 확인 대상으로 한다.

판정은 요청한 **로컬 배포안 검토 범위**에 한정한다. 확인된 미해결 결함은 없으며 실제 배포/권한/전송 승인은 없다.
남은 것은 채널/Webhook 관리자·이름/소유자·보존/비용·backend/IAM/quota 확인, 실제 plan/배포·Secret 등록·수신 시험이다.
새 v0.2 통합·네 가지 NOT_VERIFIED·Single Writer·공식 RTO/RPO 검증을 완료 처리하지 않는다.
