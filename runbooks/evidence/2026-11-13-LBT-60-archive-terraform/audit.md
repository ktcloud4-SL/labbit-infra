# LBT-60 · Archive 전용 Terraform·실행안 audit

2026-11-13 KST. 개인 PRE_MERGE_AUDIT.md 전체와 CONTRIBUTING.md를 적용했다.
승인 범위는 **Archive 전용 Terraform/권한·실제 수집/보관 실행안 준비·Mock·기존 Draft PR56 반영**이다.
실제 AWS 조회/생성/변경/업로드/삭제·Slack 전송·PR merge는 금지 범위로 유지했다.

## 기준·전체 변경 범위

- repo `ktcloud4-SL/labbit-infra`, branch `codex/docs/LBT-60-dr-stage2-preparation`.
  merge-base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `5eaf63a122584d57500d04278b0081ad81edbd19`.
  publication HEAD는 이 기록을 포함한 commit이며 미커밋 실행 소스는 [validation.json](validation.json)의 바이트/SHA에 고정한다.
- 최신 main `eab14c79b7b8fbc63f3c19831eafde4e78c61dc4`의 #54 합성데이터5파일은 경로 중복이 없다.
  push 후 새 merge ref의 최신 CI를 별도로 확인한다. parent CI 성공을 이번 변경 성공으로 소급하지 않는다.
- 누적 diff inventory는 base부터 staged/unstaged/untracked까지 파일별 목적·크기·SHA를 기록하며 자기 자신만 제외한다.
  parent124파일은 [선행 audit](../2026-11-13-LBT-60-cloudwatch-archive/audit.md)와 inventory123개에 연결해 다시 대조한다.
  이번 직접 심층 검토는 새 Terraform/테스트/제안 JSON/문서와 기존 main.tf·example·README·운영 문서·attributes 연결이다.
  변경하지 않은 parent 코드의 재심층 분석은 이전 audit에 의존한다는 한계를 남긴다.
- 이전 실제2A·synthetic rehearsal Artifact index 전체를 바이트/SHA로 재검증한다. 과거 Evidence는 수정하지 않는다.
  Lambda·ASL·공통 판정·SDK/CloudWatch/probe·원래 scope Plan은 parent bytes와 동일하다.
- 제품 HTTP/Connector/Realtime/DB migration/runtime owning SSOT 경로는 이 infra repo에 없으며,
  이번 diff는 제품/DB/VM 복구 동작을 변경하지 않는다. 해당 제품 E2E를 인수했다고 주장하지 않는다.

## 최신 SSOT와 추적성

[LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 본문·최신11217 댓글(updated 11/13 09:37:55 KST),
[공식 인수 문서](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813) v7과 사용자 제공 최신 희철님 QA 제안을 확인했다.
Jira의 **2A-03 PASS_SCOPED**가 이전 문서의 수신 미확인보다 최신이다. 2A-06과 CW 실제 보존·2B는 미완료다.
QA 제안은 별도 Archive prefix·권한/독립 Reader·later-of30일·11/18목표·승인된 fallback과12자원 제안 분리다.
새 요구를 실제 생성/조회/업로드/삭제 승인이나 기존 Plan 입력 자동 충족으로 해석하지 않았다.

| 요구사항·근거 | 구현 위치·자동 분기 | 이번 실제 실행 Evidence | 공백·판정 |
| --- | --- | --- | --- |
| 현재 요청: AWS 작업 금지, 준비·Mock만 | archive-variables.tf:1 opt-in, proposal 모든execute=false, CI Mock | [Mock42](mock-tests.log), init backend=false, validate/fmt | registry download만, 계정 API0. 실제 배포 미실행 |
| 합성 경로와 Archive 분리, Slack IAM 확대 금지 | archive.tf:4 prefix, :56 역할3, :65 정책3; main.tf:66 기존정책 concat | default0/storage10/archive16, 기존22와 신규20 Mock | 동일 버킷 공유·물리 격리 아님. 실제 IAM효과 NV |
| 수집자는 지정 로그 읽기만 | archive.tf locals collector group/stream 및 NotAction/NotResource | collector exact-group/stream/action Mock | retention·S3·Secret·Unmask 없음; 실제 읽기 NV |
| Writer 조건부 생성·재조회, 삭제·타prefix 거부 | archive.tf writer allows/denies/bucket denies | writer·bucket condition Mock | WORM/관리자 삭제 방지 아님. 실제 403/412/409/VersionId NV |
| QA 독립·정확한 버전, 선택 inventory범위 | archive-variables.tf:32 trust, archive.tf QA GetObjectVersion/optionalprefixDeny | overlap/foreign/wildcard/sender/missing 거부, QA/inventory Mock | human independence/AssumeRole/SCP/Boundary/서울 비의존 접근 NV |
| 승인·보관·실행 단계 분리 | proposal null references, 실행안 0–8 gate/receipts | 정적 JSON·원래 scope SHA·링크 대조, reviewer 직접 확인 | 승인 문자열 authenticity 미검증; 실제 transport/durable receipt 미구현 |
| 30일 late-start, QA7일검토·자동삭제 없음 | 실행안 보존 절, proposal preservation | 날짜 예제·원본 scope 정합성 정적 대조 | 정확 UTC/Owner/비용/보관처 미확정, CW30일 적용 NV |
| 11/18 목표·fallback·12자원 별도결정 | 실행안 일정/처리 제안, 기존 원본 불변 | 최신 QA 메시지·Jira/Confluence 대조 | fallback 아직 미식별; KEEP7/HOLD1/DELETE4는 실행승인 아님 |
| 4NV/HOLD/false, DR 전체승인 분리 | archive output:87, 기존 safety, proposal/문서 | output안전조건 Mock·runtime회귀 | 보관 준비만. Slack/2B/2C/DR/RTO/RPO 확대인수 안 함 |

## 수정 전 findings와 해결

사용자 commentary로 발견 사실과 수정·회귀 방향을 먼저 알린 뒤 수정했다.

| ID·심각도 | 초기 미커밋 위치·재현 | 영향·수정·회귀 |
| --- | --- | --- |
| F-AR-01 / P2 | tests/archive.tftest.hcl 초기 :30 및 여러 variables 단일행 블록. fmt 실행 | 여러 block속성을 쉼표로 연결해 HCL parse실패. multiline속성으로 변경. fmt/validate/전체42 Mock 통과 |
| F-AR-02 / P2 | 같은 파일 trust 비교(최종:178). JSON tuple과 list를 직접 ==, 최초 test8개 후 trust run실패 | 같은 원소인데 타입차이로 false. Terraform1.15.8 진단 출력도 value marks panic. trust를 set비교로 수정, 전체42 통과. Terraform 자체 panic은 upstream 도구 한계로 구분 |
| F-AR-03 / P3 | initial-fmt.log:119 원본 끝 빈 줄. staged diff --check | 원본 바이트를 수정하지 않고 새 Evidence 경로의 blank-at-eof 경고만 제외. 코드/문서 공백 검사와 로그 SHA는 유지 |

[초기 fmt 로그](initial-fmt.log), [초기 test 실패·panic](initial-test.log), 최종 Mock 원본을 함께 보존한다.
로그의 원래 줄바꿈·끝 빈 줄도 보존하며 이 Evidence 경로만 attributes에서 끝 빈 줄 검사를 제외했다.
초기 fmt 이전 미커밋 소스 전체 snapshot은 남기지 못했으므로 해당 초기 line은 발견 당시 기록이고 final SHA와 구분한다.
독립 reviewer는 수정 후 코드/최종42 Mock을 검토했다. 도구 panic의 전용 재현/업스트림 수정은 이 PR 범위 밖이다.

## 실패·보안·수명주기 검토

- 누락/빈 승인·잘못된 ID·foreign/root/session/wildcard/sender·QA중첩은 입력 validation에서 거부한다.
  신규20은 그중 누락/경로/foreign/wildcard/sender/중첩을 실행하며 root/session/빈trust는 동일 정규식/length 코드 검토다.
  기존22의 root/session거부는 기존 합성 역할 회귀이며 새 Archive 테스트로 허위 합산하지 않는다.
- 역할별 action allowlist와 범위 밖 명시적 Deny가 다른 Allow추가를 제한한다. optional inventory는
  missing/다른prefix도 Deny한다. Mock은 JSON 구조 검사이며 실제 IAM 평가기/서비스 권한 시험이 아니다.
  관리자 policy제거·SCP/Boundary·trust변경은 별도 잔여 위험이다.
- 기존 합성 정책3개/defaultfalse와 열 resource구조는 보존하고 opt-in일 때만 bucket조건2개·IAM6개를 추가한다.
  live collector·upload/provisioner/data source·Secret권한·retention리소스는 추가하지 않는다.
- Collection ID는 계정 내 root전체에서 고유하게 운영한다. 역할 이름이 archive_id를 포함하지 않아 충돌할 수 있고,
  ID변경/false전환은 IAM제거·prefix권한상실을 유발할 수 있다. 기존 collection 보호 정책을 덮어쓰거나 종료수단으로 쓰지 않는다.
  S3 prevent_destroy는 IAM제거까지 막지 않는다. 실제 state충돌/병렬collection 지원은 미검증/후속이다.
- 조건부 생성·버전관리·삭제 권한 배제는 관리자 삭제/WORM/시간강제보존 아님. 30일·월5USD는 운영관리 제안이다.
  retention/정리/삭제·Secret폐기·Webhook회전은 별도 승인이며 변경하지 않았다.
- 응답 유실/부분 조회/페이지상한/시간초과/프로세스종료/credential만료는 실제 수집기의 설계·회귀 조건으로 실행안에 명시했다.
  현 메모리 코어를 durable live collector로 과장하지 않는다. 지연 유입·이미 삭제된 원본의 완전성은 입증하지 못한다.
- 원본 로그·Secret/토큰·Webhook은 새 Git파일에 넣지 않는다. 신규/누적 파일 credential pattern·링크·JSON 검사와
  실제/합성 Artifact 원본 해시를 확인한다. regex 검사가 모든 민감정보 탐지를 보장하지는 않는다.

## 실행·재현·독립 리뷰·판정 경계

Windows Python3.12, Terraform1.15.8, AWS provider5.100.0 lock을 사용했다.
원 root의 실제 backend 초기화 없이 `.local/archive-terraform-offline`에 tf/lock/tests만 복사했다.
AWS_*/TF_VAR_*/TF_CLI_ARGS*를 제외하고 EC2 metadata 비활성화 후
`init -backend=false -input=false -lockfile=readonly`, `validate`, `test -no-color`를 실행했다.
provider registry 다운로드는 계정 API 호출과 다르다. final Mock 소스8개는 복사본과 작업 트리 SHA일치로 묶었다.
새 checkout에서는 [README 오프라인 재현](../../../aws/terraform/environments/osaka/dr-evidence-storage/README.md)의 명령을 사용한다.

[Mock42](mock-tests.log)는 Archive20+기존22, failure/skip0다. [전체 runtime](runtime-all.log)은429개,
failure/error/skip0다. 제품 실환경·AWS IAM/CloudWatch/S3·retention·권한 거부·원격 버전·독립 readback은 미실행이다.
공통138·예제4·나머지TF6+8·패키징/readiness·합성CLI는 해당 코드 불변이며 새 HEAD CI로 후속 확인한다.
모의 시험만으로 실제 보관/DR 실행·희철 인수 완료로 처리하지 않는다.

분리 reviewer `/root/review_archive_terraform`는 audit·최신 SSOT·전체증분의 Terraform/테스트/JSON/문서를 직접 검토했다.
최종42 Mock 원본과 tested8파일 SHA를 독립 대조했고 추가 차단 finding을 발견하지 않았다.
Collection ID 충돌/수명주기 주석 권고는 문서에 반영했다. 누적 변경은 선행 audit/inventory 대조에 의존하며
전체 parent124파일을 새로 심층 분석했다고 주장하지 않는다. 실제 독립 QA 인수를 대신하지 않는다.

판정 범위는 **준비 코드·실행안·오프라인 검증·기존 Draft 증분 반영**이다.
실제 배포·조회·업로드·보존/독립 인수는 미완료이며 live runner/durable페이지 저장 보완이 필요하다.
관련 담당자 IAM/DR review·입력/승인 확정 후에만 실제 실행한다. 4NV/HOLD/Draft를 유지한다.
