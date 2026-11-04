# LBT-57 · 배포 후보 App·이미지·Migration 연결 감사

2026-11-04. 사용자 요청은 기존 PR38에 이미 게시된 Backend digest·Migration 기준을 연결하는 것이다. AWS apply/DB 쓰기/승격·GitOps96 수정·main merge·팀 메시지 전송은 수행하지 않는다. 사용자 PRE_MERGE_AUDIT와 CONTRIBUTING을 읽고 적용했다.

## 버전·전체 diff 범위

- Infra base `2b494893bb13fe75f10442868e039739e15648bb`, 시작 HEAD `f04a2934ff887bd01cc416ddd08e8fc6002d1326`, branch `codex/LBT-57-seoul-redeploy`, 게시 대상 `feat/LBT-57-osaka-pre-g5`/PR38. 시작 원격 PR HEAD와 main `ca66c4de14d9f66d9b14a99b0a8416005cdf4a82` 일치 확인.
- [기존 전체197파일 감사](2026-11-04-LBT-57-ssm-admin-audit.md) 및 [195해시](2026-11-04-LBT-57-ssm-admin-results.json), [ALB 게시 보완](2026-11-04-LBT-57-publication-audit.md)를 승계한다. 이번 전체 파일 목록·bytes/LF SHA256은 [현재 결과](2026-11-04-LBT-57-product-baseline-results.json)에 기록한다. 이전 구현을 전부 새로 전독·실환경 재시험했다는 뜻은 아니다.
- 기존195해시 중186개 일치, 8개는 이번 수정 범위, ALB 1개는 publication 감사의 main 원본 SHA256과 일치한다. 이전 감사 자체2개도 수정하지 않는다. 새 입력/module/test/감사/result를 포함한 전체 diff 및 staged blob을 별도 대조한다.
- 파일별 목적: `.gitattributes`는 후보 bytes 보존; `runbooks/inputs/...json`은 확인된 제품 후보와 출처; `scripts/dr_product_baseline.py`는 후보 schema·정확한 조합 비교; 두 generator는 후보→Fixture→Job 연결; 테스트3파일은 성공·불일치 거부와 회귀; runbooks3파일은 실제 사용 절차·후보/실행 경계; 이번 감사/result는 추적성과 실행 범위. 나머지 전체 파일은 이전 감사의 목적·검증 한계와 해시 일치로 승계한다.

## 최신 요구사항·SSOT 추적성

LBT-57 최신 Jira 본문/댓글(updated `2026-11-04T11:39:15.428+0900`)과 공동 실행 패킷53149698 **v25**를 재조회했다. 재생성할 기존 Seoul RDS에 Migration·합성 데이터를 넣고 Osaka Source로 사용한다. 원래 삭제된 데이터 RPO와 구분한다. 과거 댓글의 Draft/옛 SA 소유권은 당시 이력이며 최신 사용자 결정(GitOps SA 생성/Infra 연결)과 실제 PR 상태를 대체하지 않는다.

| 요구사항·AC | 원문·버전 | 구현·영향 경계 | 자동 검증·실제 실행 | 실환경·공백 |
|---|---|---|---|---|
| 재현 가능한 Source Product/DB 후보 | LBT-57, 패킷v25 §23 | 후보 JSON의 App40자리 revision·Backend OCI index digest·Migration10개 | 실제 App checkout의 Git blob별 SHA256 재계산, CLI Fixture→Job 생성 | PM freeze/G5 GO·AWS DB 실행은 아님 |
| DB schema는 App owning SSOT, 미병합 SQL 제외 | [App4d74 db/migrations](https://github.com/ktcloud4-SL/labbit-app/tree/4d74a4a83307a9b55d7c1d644ee440da06b696b9/db/migrations), README·embed.go | 000001~000010 name/version/checksum 전체, `migration_baseline` | 실제 commit·SQL bytes 확인; 누락·추가·이름·checksum·다른 commit 거부 | #172/000011은 미병합이므로 제외. SQL/제품 schema 자체 수정 없음 |
| 동일 이미지의 별도 migration-before-rollout·production DSN FILE | [runtime/contract.yaml@4d74](https://github.com/ktcloud4-SL/labbit-app/blob/4d74a4a83307a9b55d7c1d644ee440da06b696b9/runtime/contract.yaml), [서울 Migration Job@5b2885b](https://github.com/ktcloud4-SL/labbit-gitops/blob/5b2885b4c576e23ef10a5a159e9b64ac933bb1b7/environments/aws-seoul/apps/migration-job.yaml) | Job migration image=digest, `/app/labbit-migrate up`, 기존 CSI·DSN FILE 유지 | 후보 명령·Job metadata·image pin 검사, 기존 hardening/DSN/SQL 경계 회귀 | 실제 image pull/파일권한/플랫폼·CSI·hook 중복 통제·DB migration은 후속 |
| 확인된 build와 입력 조합 분리 | [Backend delivery Run41768655703](https://github.com/ktcloud4-SL/labbit-app/actions/runs/41768655703/job/126372921760) | `sha-4d74a4a` build가 게시한 OCI index `4af864...`, Apprevision label 출처 기록 | build/push 로그의 digest와 revision 확인. 후보 동등성 검사 | child manifest `4d7a421...`와 구분. Registry attestation/현재 pull 검증 아님. App Security Scan 실패를 전체CI PASS로 표시하지 않음 |
| Fixture 바꿔치기·혼합 방지 | 사용자 이번 지시 | 두 generator의 후보 독립 load/match, Fixture 후보bytes SHA, Job annotation/package migration metadata | self-consistent canonical SQL/hash를 다시 만든 다른revision/digest/schema도 Job 생성 거부 | 후보 파일 자체의 리뷰·최종 선택은 Owner 영역이며 cryptographic 승인 시스템 아님 |
| Linux/Windows 공유 동일성·원본 보존 | 기존 Evidence byte 규약, reviewer 경계 지적 | 후보 path `-text -ident -filter -working-tree-encoding` | git check-attr4개 unset·staged 원본 hash 대조 | 후보 변경 시 새RUN/새출력·리뷰 필요 |

HTTP/Connector/Realtime 계약은 이번 코드가 제품 요청·Provider 처리·프로토콜·제품 schema를 바꾸지 않아 변경 대상 아님. 기존 전체 diff에 대한 적용 검토는 앞선 감사대로 승계한다. Jira/Confluence는 읽기만 했고 업데이트하지 않았다.

## 수정 전 findings와 보완

| ID·심각도 | 시작revision 위치 | 재현·영향·근거 | 보완·회귀 |
|---|---|---|---|
| PROD-01 / P2 | `f04a` scripts/generate_osaka_synthetic.py:197 | commit/digest 독립 입력으로 확인된 후보와 다른 조합도 offline package 생성 가능. 이번 사용자 요청의 기준선 연결 누락(기존 generic generator 자체의 실행 권한 결함 주장은 아님). 코드 분석 후 사용자에게 먼저 보고 | `--product-baseline`에서 후보 digest 선택+실제 checkout 전체migration 대조. 다른Appcommit·명시다른digest·누락/추가/schema변조 거부 |
| PROD-02 / P2 | `f04a` scripts/prepare_seoul_db_jobs.py:52 | self-consistent Fixture SQL/hash만으로 다른 제품조합 Job 생성 가능. 후보와 독립 대조 없음. 코드 분석 후 먼저 보고 | 기본 checked-in 후보와 독립 재대조, 후보bytes SHA 요구; 조합과manifest를 함께 재생성해도 거부 |
| PROD-03 / P2 이동성 | 변경중 후보 JSON·기존 .gitattributes | reviewer가 raw SHA 사용+autocrlf 범위 누락을 지적. Windows/Linux checkout의 줄바꿈 변환 시 동일commit의 후보 SHA 불일치 가능(실제 공유 실패를 관측했다는 주장은 아님) | 후보 byte 변환 금지, check-attr 회귀. 검토 중 보완 후 사용자에게 경계·처리 결과 공유 |

PROD01/02는 이번 후보 사용 경로에서 해결했다. generic Synthetic API는 기존 offline 실험을 위해 후보 미지정 생성도 유지하지만, **EKS Job 생성은 기본 후보 검사를 생략하지 않는다.** custom `--product-baseline`은 다른 승인 후보로의 명시 전환을 위한 입력이며 실행 승인 수단이 아니다.

## 실패·보안·수명주기

- 잘못된 revision/digest/Migration 번호·이름·전체 set·checksum, 중복/정렬, JSON schema/명령·승인flag를 거부한다. git committed bytes로 migration hash를 계산해 Windows checkout의 CRLF를 실행 이미지의 LF hash로 오인하지 않는다.
- 모든 후보/Fixture 검사와 CA/이미지 검사는 output mkdir 이전이다. 실패 시 새 DB/K8s 자원 없음. 기존 출력 폴더 덮어쓰기는 계속 거부한다. 출력 중 OS 쓰기 실패의 부분 폴더는 재사용하지 않고 새 경로를 선택한다. Atomic bundle publication이나 유료자원 생성은 이번 범위 아님.
- 새 후보는 새RUN/출력으로 생성하고 기존 Ledger/UNKNOWN 원본을 덮어쓰지 않는다. 자동 재시도·hook·apply·cleanup·새 Secret/SA 생성 없음. 기존 migration advisory lock·SQL canonical guard·명시 수동 단계·filtered 로그 유지.
- 원격 registry에 대한 신뢰 증명은 코드 equality의 범위 밖이다. OCI index는 build로그 근거이며 노드 플랫폼·이미지 내용/uid100 실행·TLS·DB 결과는 실제 구축 후 확인한다. 고정 checksum10개는 실제RDS에 적용됐다는 표시가 아니다.
- 관리 EC2/SSM·네트워크·IAM·Terraform·RDS 수명주기 코드는 이번에 바꾸지 않는다. 이전 audit의 수명주기/격리/Failback 제한 유지. 연결·goroutine·서버상태 동시성·제품 operation 재조정은 새 code의 외부작용이 없어 신규 적용 대상 아님.
- 실credential/DSN·AWSstate/plan·DB원본은 추가하지 않는다. GitHub build로그는 필요한 비민감 digest/revision 근거만 사용한다. candidate에는 비밀값 없음.

## 실행·Evidence·독립 리뷰

- Python 전체 **86 PASS / 실패0·skip0**. 새 candidate6개, Job 회귀2개와 기존78개. 입력 불일치, 실제 임시Gitcommit/SQL, Fake psql 쉘경계·MockSSL/기존 unit 경계를 포함한다. 최종 소스 실행결과는 result JSON과 파일 해시로 고정한다.
- 실제 App `4d74` detached checkout과 공식 RDS CA bundle로 **실제 CLI2단계 exit0**. Fixture4파일→Job5파일 생성. DB hostname·Python/Postgres 도구digest는 **명시 Fake값**으로 출력 경로는 ignored `.local/product-baseline/`이며 apply하지 않는다. App Gitblob·Backend후보는 실제 확인값, CA 파싱은 실제 수행; registry clientimage 검증·EKS/DB 실행으로 확대하지 않는다.
- 재현: 후보의 정확한 App commit checkout, runbook의 두 CLI 명령과 새 UUID/출력, 승인된 도구image 실제digest·실endpoint/공식CA를 준비한다. unit은 Python3.12, Git, Git Bash 및 기존 `.local/synthetic/python-deps`의 YAML 의존성이 필요하다. 로컬 절대경로/실행 rawlog가 기능 필수입력은 아니다.
- Terraform 변경 없음. 앞선 validate·Mock26/compiled10/CLI stub16 및 과거 로컬Postgres 증거는 이전 tested source 해시 일치 경계로 승계하며 이번에 다시 실행했다고 하지 않는다. Infra CI 신규 성공 근거 없음.
- 독립 reviewer `/root/pr38_fencing_readiness_review`가 새13파일diff·producer/consumer·후보 hash·실Appgitblob·상속 manifest를 검토했다. 전체203파일set·201해시/자기참조2제외, 기존186일치+8수정+ALB1예외를 독립 재계산했고 Appcommit·Migration10개를 대조했다. Python86/skip0도 별도 실행했다. 확인된 미해결 P0/P1/P2 없음. 최신 Jira/Confluence/build로그는 부모 조회 범위를 승계하며 reviewer가 독립 조회했다고 하지 않는다.
- staged13파일 목록과 전체201 Git blob hash(텍스트 LF 정규화·후보 원본bytes)를 대조했고, private key/AWS key·credential/state/plan artifact는 포함하지 않았다. `git diff --cached --check` 통과. 최초 merge-tree에 tree객체를 직접 넘긴 CLI 오사용은 exit1이었고, 참조 변경 없는 임시 commit으로 같은 staged tree를 검사해 main과 합성 병합 exit0을 확인했다. 코드 실패나 실제 branch merge가 아니다.

## 남은 실행 인수

PM 최종 제품 freeze/비용·시험창/G5 GO, 진욱의 #96 충돌·이미지 정렬/자동 migration hook 중복 제어, 실제 RDS endpoint·CA와 도구image digest, Registry/EKS·SSM·DB 연결/Migration·Replica/SingleWriter·Failback·G5/G6는 후속이다. 새 입력 연결은 위 조건의 완료·승인을 대체하지 않는다.

**판정: 이번 제품 후보 연결 변경은 PR 리뷰 가능.** 요구사항→후보/구현→자동검증/Evidence→독립검토가 연결됐고 미해결 code finding 없음. 최종 게시 SHA는 PR 본문에 기록한다. LBT-57 전체 완료·실환경 성공·G5 GO·main merge 판정이 아니다.
