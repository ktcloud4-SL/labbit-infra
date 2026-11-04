# LBT-57 Seoul 재배포 준비 — 수정 전 findings

2026-11-03. PR base `2b494893bb13fe75f10442868e039739e15648bb`, HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`, main `ca66c4de14d9f66d9b14a99b0a8416005cdf4a82`. 로컬 branch `codex/LBT-57-seoul-redeploy`. 기존 Source 전용 root/SQL/SSM 후보는 다른 worktree에 보존하며 이번 실행 경로에서 제외한다. 오늘은 생성/apply/push/외부 메시지 없이 기존 Seoul 01→02→03 기준으로 내일 11/04 배포를 준비한다. 원래 G5/G6 목표 11/05·11/06과 실제 실행 승인·비용은 구분한다.

| ID·심각도 | HEAD의 파일·라인 | 재현 조건·영향·근거 | 수정 및 회귀 검증 |
|---|---|---|---|
| S-01 / P1 | `aws/terraform/environments/seoul/03-data/dr-prerequisites.tf:4`, `main.tf:96` | 기본 배포 백업0 → Osaka warm-standby의 Source backup>0 precondition 불충족. LBT-57/D-24 및 기존 DB transition §7의 명시입력7일과 불일치 | 전역 기본0 보존, DR 후보7·엔진16.15 명시입력, DR 실행 시0일 거부. 기본/DR양수/0/범위 밖 Mock plan |
| S-02 / P1 | `aws/terraform/environments/seoul/03-data/main.tf:15–20` | VPC 전체10.0/16이5432접속 가능. 사용자 전달 주희 보안기준은 허용된 노드/관리SG만 허용 | 실제 cluster state nodeSG·전용관리SG 참조, SG VPC 대조. CIDR 허용 제거·오염된 SG/VPC 거부·fence2회귀 |
| S-03 / P1 (기존 실행 경로) | `scripts/deploy-seoul.ps1:18,25,38` | 스크립트 실행 즉시 auto-approve. 오늘 준비만 수행하는 요청에 사용할 수 없음 | 기존 일반 배포 스크립트는 실행하지 않음. 별도 plan-only stage runner와 단계별 reviewed plan/apply 수동 절차 제공. apply/destroy/lock쓰기 없는 명령 검증·오류 중단 |
| S-04 / P2 | `aws/terraform/modules/rds/variables.tf:40`, `seoul/03-data/main.tf:92–101` | 기존16.9가 고정 기본이고 root에서16.15 후보를 공급할 수 없음. 16.15는 지원 확인 후보이며 최종 승인값 아님 | root 엔진 입력 추가, 공유 기본16.9 보존, DR 후보16.15/auto-minor=false 검증 |

수정 전 독립 reviewer도 S-01~04를 확인했다. 추가 제한: 기존03-data는 password/DSN을 Terraform state에 저장하며,02-cluster는 common SecretVersion을 조회한다. 이 작업에서 기존 credential 계약을 재설계하지 않고 raw state/plan/Secret은 공유하지 않는다. EKS가 없는 오늘02/03 전체 실제 plan은 의존 state와 실제 API 때문에 완료할 수 없으며 Mock/validate와 구분한다. 기존 테스트용 DB 삭제보호false/최종Snapshot생략은 전역 변경하지 않고 DR opt-in 후보에서 보호한다. 암호화/private는 upstream 실제 기본·plan을 확인한 후 명시한다. 관리SG 생성만으로 Tailnet 경로가 연결된 것으로 기록하지 않는다.

SSOT 직접 조회: Jira LBT-57(updated2026-11-03), LBT-49, Confluence D-24(page6815749,lastModified10/29), G5/G6 패킷53149698 최신§15. GitOps SA생성labbit/backend·Infra PodIdentity/Namespace/SPC 최종합의는 재선택하지 않는다. PM 최종image digest/migration freeze·진희 비용검증·실제 Tailnet경로·Ledger보관/clock 상세는 후속 인수다. 신규 합성 데이터의 측정은 삭제 원본의 복구/RPO와 분리한다.

## 구현 중 발견·수정한 항목

| ID·심각도 | 발견 당시 위치·조건 | 영향 / 수정·회귀 |
|---|---|---|
| S-05/P1 | 새03-data/main.tf 관리egress(중간diff)는normalDBSG만참조. db_quarantine시RDS는normalSG를제거 | 격리후관리접속끊김. reviewer가수정전보고, 실제attachedSG선택으로수정. 기존fence2회귀+compiledRDSnormal/quarantine검증 |
| S-06/P2 | 새03-data/outputs.tf source_handoff(중간diff)는기본실행도synthetic=true | 기존일반DB가합성시험으로잘못분류. DRtrue일때만출력, default검증 |
| S-07/P2 | 새prepare-seoul-dr.ps1 초기안의init은대체workspace를명시거부않음 | 새workspace를init하면원격state/lock쓰기가능. reviewer가공식Terraform코드근거보고. env/localworkspace·TFCLIARGS·TF_DATA_DIR거부/기존statehead확인후init. 독립스텁실패분기검증 |
| S-08/P1 (내일서울경로) | HEAD233 seoul/02-cluster/alb.tf:187이후main의Ingress65줄없음 | #38기준그대로재배포하면최신main의Seoul진입경로누락. 사용자수정전보고후ca66c4de파일복사후fmt 정렬, fmt 정규화 원문대조/validate. 실제ALB/health는미실행 |
| S-09/P2 | 새03-data/main.tf 중간diff의DRflag가삭제보호/skipfinalsnapshot을함께결정 | 정리위해DRflagfalse로바꾸면finalSnapshot도생략. 수정전보고후source_deletion_protection별도입력,DRtrue유지해보호만해제하는compiledcleanup회귀 |

테스트/초기화 실패도 보존: 최초 RDS 상위모듈에존재하지않는final_snapshot_identifier입력→init1;6.13.1의final_snapshot_identifier_prefix로수정. 최초Mock의내부module직접assert참조오류→2pass/1fail/9skip,이후CIDRnull을length로읽은테스트오류→3pass/1fail/8skip. 내부RDS는별도JSONcompiledplan검사로확인하고null허용목록은빈허용으로검사. 최초스텁은빈TFCLI환경변수/스코프하네스문제를수정. 최종모든변경후Mock13pass/0fail/0skip,compiled5계약과스텁16case는최종소스로재검증한다. 초기실패를실환경실패로표현하지않는다.
