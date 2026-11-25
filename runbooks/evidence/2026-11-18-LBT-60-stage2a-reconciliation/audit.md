# Stage 2A Terraform 보존 구성 정합화 · pre-merge audit

## 고정 범위

- 사용자 요청: 기삭제 Sender4개 Terraform 코드 정합화·보존/정리 문서 수정·오프라인 테스트 후 기존 Draft PR56 반영. 실제 AWS 실행/정리 요청 아님.
- 저장소 `ktcloud4-SL/labbit-infra`, 브랜치 `codex/docs/LBT-60-dr-stage2-preparation`.
- 시작 HEAD `20ba5a9fb6523a5b367089cb9c1e278f6ac6b3ec`, PR base/main `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`. 시작 tracked working tree clean.
- 새 diff: `.gitattributes`, dr-slack-trial main/예시/README/Mock tests, 최신 보존 절차, Slack Runbook 최상단, 기존 closure README 후속 주석, 이 audit/검증 자료. Python/Lambda/SFN/DB/EKS/서울/GitOps/2B Terraform 소스 변경 없음.
- `validation.json`에 전체 PR 파일 목록·SHA/크기, 시작 HEAD 대비 변경 목록, 이전 cumulative215개 inventory 보존 비교 및 이번 tested source 해시를 기록한다. 자기 파일 hash는 순환 참조를 피하려 제외한다.
- 216개 선행 PR 변경의 상세 검토는 [직전 audit](../2026-11-18-LBT-60-stage2a-closure/audit.md), [ListBucket audit](../2026-11-18-LBT-60-listbucket/audit.md) 및 해당 inventory를 상속한다. 새 delta와 호출자/출력 consumer는 직접 검토했으나 누적 전체 코드를 다시 심층 검토/실행한 것은 아니다.

## 최신 원문과 적용 여부

- `PRE_MERGE_AUDIT.md` 전문 및 저장소 CONTRIBUTING 직접 읽음. 적용되는 별도 하위 AGENTS/TESTING 없음. State/Secret 원문 게시 금지, main 직접 push 금지, DR 관련 리뷰 적용.
- Jira LBT-60 본문/최신 댓글11230·11231 직접 조회. Confluence62881813 **v10 / 2026-11-18T03:15:27.153Z** 직접 조회.
- Jira11231은 PM 운영안 진행 동의를 **사용자 전달 근거**로 기록한다. 실제 삭제/Secret 폐기/DR GO의 포괄 승인 아님. 사적 Discord 원문은 미조회.
- 사용자 전달 희철·진희 검토: 보존일/관리 비용 목표, QA·사용처 확인 전 정리 금지, apply 동결·Secret30일/삭제방지·State 처리·비활성 태그 제외. 7일 Secret 예약 제안은 기존 구현을 변경하는 확정 사항으로 보지 않는다.
- HTTP/OpenAPI·Connector·Realtime·DB migration·App runtime/Backend 계약은 변경 경로가 없어 상세 적용 없음. 보존 모드의 Sender 부재/출력 null은 root·시험·과거 운영 소비 경계에서 확인했다. 시험 과거 output 문자열을 현재 함수 존재 근거로 사용하지 않는다.
- Terraform test/State 공식 문서와 AWS Secret 삭제 원문을 읽었다. `mock_provider` 시험과 실계획, State 제거와 실제 자원 삭제, 복구 기간과 사용 가능 보존 기간을 구분한다.

## 수정 전 findings

사용자에게 재생성 위험과 ZIP 의존/출력 조정 필요성을 알린 후 수정했다. 아래 line은 시작 HEAD 기준이다.

| ID·심각도 | 파일·라인 | 재현 조건·영향 | 대응·회귀 |
| --- | --- | --- | --- |
| F-2AR-01 / P2 운영 재생성 위험 | `aws/terraform/environments/osaka/dr-slack-trial/main.tf:131,138,157,186` | 기존 State8/기삭제4에 과거 provision_trial=true 입력을 적용하면 Sender4가 선언됨. 실제 재생성은 수행하지 않음 | 별도 provision_sender 기본false,4count 공통guard, ZIP없는보존8·재계획8no-op·명시Sender 회귀 |
| F-2AR-02 / P2 보존 경로 결합 | 같은 파일 `:74,194` | package가Sender부재와무관하게ZIP을읽고output은sender[0]직접참조. 단순count분리만하면InvalidIndex/로컬ZIP유실로보존계획차단 | 조건부package·ZIPnull기본·Lambda출력null·명시sender_provisioned. null/유실ZIP보존 회귀 |
| F-2AR-03 / P2 로그 보존 입력 | `terraform.tfvars.example:10` 및 `main.tf:65` | 과거 예시7일 입력으로 현재30일 retention을 줄일 수 있음 | 기본/예시30,retention-only에서7일거부. Sender새시험의기존유효기간검증은유지 |
| GAP-2AR-04 / 실제 인수 미완 | Jira11231,Confluencev10 | 실제 전체 State/계획·SecretOwner·비용배부/최종QA 미인수 | 코드검증과 실제인수분리,apply동결유지,2A06BLOCKED |

F-01~03은 이번 코드/Mock 범위에서 대응했다. 실제 자원 생성/삭제·실청구 오류를 재현했다는 의미가 아니다.

## 요구사항 → 구현 → 검증

| 요구사항·원문 | 구현/문서 | 이번 자동 검증 | 실환경 Evidence·공백 |
| --- | --- | --- | --- |
| 기삭제4개 재생성 금지 / Jira11230,진희 | main.tf provision_sender/local.sender_enabled 및4count | default0, retained8/noZIP,obsoleteZIP, enableguard,명시Sender | 과거 State8/4부재는 closure raw; 새실계획없음 |
| 기존8개 식별자·보호 유지 | 기존 resource type/name/count index유지,Secret30/prevent_destroy,S3보호 | retained8정확count,암호화/버전,Mockapply8→plan8no-op | 현재AWS무변경증명아님. 공유backend접속0 |
| 로그30일 유지 | default/example30,보존모드조건 | default30·과거7일거부 | 새retentionReadback없음;기존11/18관측만참조 |
| Sender명시선택/전송분리 | enable_delivery requires trial+sender;권한내용불변 | sender없이enable거부,trial없이sender거부,최소권한/SDK코드ZIP거부 | 실제IAM/송신·Webhook유효성미검증 |
| 보존UTC·USD1진행동의 | aws-dr-slack-retention.md와closure최신주석 | 문서링크/날짜/gate/원본보존검사 | PM USER_RELAYED;비용실적미확정·관리목표이지하드캡아님 |
| Secret7일충돌·State정리 | 기존30일유지·폐기별도절차 | 구현현재값/변경없음 및문서검토 | 7일변경미확정,Owner/별도폐기승인필요 |
| 비활성태그제외비용확인 | 리전+서비스/기존자원대조,귀속불가분리 | 문서정합검사 | 실제CE/청구자료조회0,실비용NOT_VERIFIED |
|4NV/HOLD및2B분리|최신Runbook·closure주석|문구/전체diff확인|2B독립Reader대체불가·DR/RTO/RPO미검증|

## 실패·보안·수명주기

- 옵션은 기존8개 `provision_trial`와 Sender4개 `provision_sender`로 분리한다. enable은두옵션필요. 보존false는자동cleanup이아님. Sender가실존하는다른State에새기본값적용시삭제계획가능성을문서화했다.
- 같은8주소를유지하므로이번변경에import/mv/rm이필요없다. 실제동시변경/드리프트·잠금·lineage/serial은별도실계획Gate. State를먼저지우거나타root로이중인수하지않는다.
- 보존에서ZIPnull/유실은읽지않는다. 명시Sender에서검증된SDKZIP은기존precondition을유지한다. 별도Sender opt-in은승인시스템구현이아니라명시구성선택이다.
- 보존출력Lambda명null은현재부재를표현하며,이출력만으로공급자실상태를증명하지않는다. 새flag는명시모드표시이며외부소비자는null을처리해야한다. 저장소내현재소비경로는변경없고역사적입출력은보존한다.
- Secret은prevent_destroy/30일복구기간유지. 삭제예약즉시사용불가이므로원본보존기한과혼동하지않는다. Webhook별도폐기→Secret예약·코드/State/실제예약상태정합을후속승인에묶고강제삭제하지않는다.
- 원본raw/historical/verification/validation은수정하지않는다. closure README주석만현재상태갱신. 과거168자료검사/28AWS읽기는새테스트/새AWS조회로세지않는다.
- `USD 1`은추정합계보증/실제하드캡아님. 서비스별비용에타자원이섞일수있어귀속불가를명시한다. 타root/계정태그활성화없음.
- retry/UNKNOWN/실송신/원격Archive/DR실행소스변경없음. 합성Mock만실행하며외부실행0. IAM내용·공용설정·DB/DNS에새변경없음.

## 실행·Mock·미실행 구분

- Windows Terraform1.15.8 `fmt -check`, `init -backend=false -input=false -lockfile=readonly`, `validate` 성공.
- Mock **15 PASS / 0 FAIL / 0 SKIP**: 기존8개(명시Sender옵션보완)+보존/guard5개+별도합성State2개. schema를포함한전체verbose원본은제한없는합성로컬로그이고,공유에는test event요약·자원action을추출했다.
- `retention.tftest.hcl`은MockProvider가생성한가짜8개State→동일입력plan. JSON에서정확8개 `actions=[no-op]`,Sender0,출력no-op확인. **실제AWSState의Nochanges가아니다.**
- 최초빠른Mock15개통과후,원본JSON/영수증확보를위해동일소스로1회재실행했다. 두결과는합산하지않는다. Terraform제품실패0. 로컬요약용inline Python명령1회escaping오류는AWS/제품실패가아니며파일스크립트로대체했다.
- 기존SDK시험fixture `.local/deployment-sdk.zip` SHA `a021dd7e0aea64ee7e3bb7e4f72e910f406e157676cae65f5d08e3563857987a`와코드전용fixture를사용했다. 이번Python/Lambda소스는변경하지않았고이fixture를새배포라고주장하지않는다. CI는현재소스새fixture를생성한다.
- Python runtime506/공통판정138/다른root Mock은로컬재실행하지않았다. 변경이Terraform한root와문서에한정되어해당Mock·문서/무결성검사로검증했다. 원격CI수치는게시후별도확인하며기존HEAD성공으로새HEAD를통과처리하지않는다.
- **AWS API/원격State조회/실제plan/apply/업로드/삭제/Secret값조회/Slack전송0.** init의provider선택을위한registry접근은AWS접근과구분한다. childenv의AWS자격증명을제거하고빈설정/공유credentials파일·metadata차단을설정했다.
- 검증시생성한중복대형로컬로그삭제명령이자동승인검토에서차단됨(상세사유미제공). 우회삭제하지않고ignored에남겼다. PR에는포함하지않는다. 원본로그요약실패·로컬정리차단은Terraform/AWS성공실패와분리한다.

## 독립 검토와 판정

독립 reviewer `/root/review_stage2a_reconciliation`가최신SSOT·새전체delta·선행inventory를검토했다.
자격증명을제거한별도backend없는TF_DATA_DIR에서직접Mock15개를재실행해15PASS/0FAIL/0SKIP을확인하고,
같은보존재계획의정확8개no-op/Sender0·출력no-op을독립파싱했다. 현재delta에확정P0/P1차단finding없음.
선행216개누적범위는inventory보존과이전audit추적이며216개전체를새로심층리뷰한것은아니다.
최종 독립 대조에서 inventory229개 SHA/크기(자기 파일 포함230개), tested source4개, 상대 링크를 확인했다.
선행215개 중211개 보존·의도된 문서/속성4개 변경이 일치했다. 부모 최종 자료검사는273개 PASS이며 동작 Mock15개와 합산하지 않는다.

코드정합화·문서·Mock검증범위의PR반영후보이며사용자가기존Draft56게시를명시승인했다. 실제AWS적용은하지않는다.
**2A-06 BLOCKED / 2B 독립 Reader 별도 / 4 NOT_VERIFIED / execution_gate=HOLD / recovery_authorized=false 유지.**
최종운영인수에는실제무변경계획·Owner/비용/처리방침·희철최종QA가필요하다. 단순코드정리로2A전체완료를선언하지않는다.

## 외부 원문

- [Terraform tests](https://developer.hashicorp.com/terraform/language/tests), [Terraform State](https://developer.hashicorp.com/terraform/language/state/purpose)
- [AWS Secret 삭제·복구 기간](https://docs.aws.amazon.com/secretsmanager/latest/userguide/manage_delete-secret.html)
