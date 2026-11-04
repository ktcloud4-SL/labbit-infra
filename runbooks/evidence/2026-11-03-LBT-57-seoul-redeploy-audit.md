# LBT-57 · 기존 Seoul 기준 재배포 준비 Audit

2026-11-03. 사용자 PRE_MERGE_AUDIT.md 전체 절차를 적용했다. **오늘 범위는 기존 서울 코드의 로컬 설정·검증·실행서 준비**다. AWS 생성/apply·DB 쓰기·GitOps Sync·push/PR수정·merge·담당자 메시지 전송은 하지 않는다.

## 기준과 전체 diff

PR38 base `2b494893bb13fe75f10442868e039739e15648bb`, 실행 HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`, 최신 main `ca66c4de14d9f66d9b14a99b0a8416005cdf4a82`. branch `codex/LBT-57-seoul-redeploy`, 새worktree `tmp/lbt57-seoul-redeploy-20261103`. 변경은 미커밋/미push이며 실제tested source는 [results](2026-11-03-LBT-57-seoul-redeploy-results.json)의 파일별byte/LFhash로식별한다.

기존base→HEAD152파일은 기존SApublish audit/results와전체file-review를승계하고원본LFhash/파일집합을재대조했다. 이전기능/성능/Helm/AWS시험을이번전수재실행한것으로기록하지않는다. 이번delta는기존서울3root/provider·nodeSGoutput·DBroot/공유RDS모듈/테스트,main에서승계한ALBIngress,새후보입력·plan-only runner/회귀/compiledchecker·런북/감사다. 전체파일목록·목적·승계또는직접검토와hash는results에포함한다. Source전용10.30코드/SQLFixture/SSM후보가있는다른worktree의미커밋변경은보존하고이번집합에서제외했다.

공유RDS모듈의실제consumer는Seoul03하나로rg확인했다. 기본engine16.9/backup0/MultiAZ호출값/기존일반cleanup기본은보존했다. Osaka Source consumer는실제Source backup>0/encrypted를요구하므로새Source인수와연결했다. 기존db-network-fence의전체SG교체/management연결·SA최신소유권경계를직접검토했다. 최신main서울ALB파일은terraform fmt 공백 정렬을 제외하고 원문과 동일하며main전체를임의병합한것은아니다. 실제원격반영/병합시최신main과다시통합검토해야한다.

## 최신 요구사항 추적성

| 요구사항·AC | 직접확인SSOT·버전 | 구현 | 자동검증/실행 | 실제환경·공백·판정 |
|---|---|---|---|---|
| 기존서울기준내일배포/오늘비생성 | 최신사용자11/03요청;LBT49Core,LBT57updated11/03 | Seoul01→02→03,prepare-seoul-dr.ps1,실행런북 | 3rootvalidate;runner16스텁;Network실제plan25create/0change/0delete | 실제AWS메타데이터/기존원격state읽기,apply없음. **오늘준비범위충족** |
| PrimaryMultiAZ→CrossRegionReplica/PITR | [D24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749)lastModified10/29;LBT57 | rootDR입력→공유RDS→Osakawarm-standbySource인수 | Mock13/compiled5:16.15,gp3,backup7,MultiAZ/private/encrypted/보호;0일거부 | Seoul/OsakaofferingmetadataPASS. 실제생성·복제lineage/lag·PITR·승격미검증 |
| 7일명시입력/전역기본보존 | 기존DBtransition§7진희회신 | dr-source.example.json,dr-prerequisites,RDSinputs | compiled일반기본16.9/0·DR16.15/7분리,잘못된범위/engine거부 | 후보값이지실제적용값아님;진희비용확정필요 |
| private·허용node/관리SG5432 | 사용자가전달한주희최신회신 | 02nodeSGoutput→03clusterstate/실SG VPC검사;node/관리SGIngress | MockforeignVPC거부;CIDR허용없음;normal/quarantinecompiledSG부착·관리egress | 관리relay/route/ACL/TLS미실행. 10.30승인후보대신기존10.0사용명시 |
| SA최종소유권유지 | 최신사용자합의;[packet§15](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/53149698)11/03최신부록 | GitOps생성labbit/backend·InfraPodIdentity/NS/SPC유지 | DBMockbackendSA참조;기존233공식render근거승계 | 실제PodIdentity/CSI/DB접속/GitOps96통합미실행. 새합의요청않음 |
| 제품migration/Secret주입 | 광근최신회신;로컬labbit-appc71933f의runtime/contract.yaml·README,db/migrationsREADME,cmd/labbit-migrate직접확인 | 런북LABBIT_DATABASE_DSN_FILE/rollout전labbit-migrate;기존DSNSecret참조보존 | 제품schema/runner변경없음. 로컬App참조는최종배포freeze가아님 | 최종digest/migration은광근후속인수,오늘SQL/E2E미실행 |
| Synthetic와삭제원본RPO분리/Ledger | 광근·희철최신회신;packet§7/15 | DRopt-in일때source_handoffsynthetic=true/originalRPO=NOT_MEASURED | 일반기본handoffnull;후보분류검증 | 실제write/ACK/복구대조·clock·외부원본폴더미실행/최종인수필요 |
| 삭제보호/backup·finalsnapshot유지 | D24Failback/재보호;사용자준비범위 | source_deletion_protection별도/DRtrue유지cleanup;runbook정리순서 | compiledcleanup별도PASS;정확한prefix+id+hex연결PASS | 실제Snapshot/restore/key권한/cleanup미실행. 기존S3force_destroy/Secret즉시삭제전체범위검토필요 |
| 비용/GO와코드검증분리 | 광근회신진희비용검증;LBT57/packet | 런북서울6노드/NAT1/기타03자원·Osaka·보존비용포함 | 실제NetworkplanNAT1/6subnet검사,코드node수합계6확인 | 총견적·회차상한/가동시간·G5GO미확정. Source단독소계를총액으로사용않음 |

Jira본문/D24/packet은이번에직접조회했다. Jira최신댓글전체는이번본문도구응답에포함되지않아전수재조회했다고표시하지않으며,사용자가전달한최신담당자회신/합의를우선한다. CONTRIBUTING/하위지침유무를확인했다. HTTP/Connector/Realtimewire·DBphysicalschema·제품Backend구현은변경없음. 적용되는경계는RuntimeDSN/migration주입과Infra→GitOps/Replica인수이며제품전체계약/E2E를검증했다고확대하지않는다.

## Findings와 검증 경계

[수정전기록](2026-11-03-LBT-57-seoul-redeploy-findings.md)의S01~09를검토했다. S01/02/04/05/06/07/08/09는후보/코드수정후검증했고,S03은기존auto-approve스크립트를이번경로에서제외하고별도plan-only절차로대체했다. 기존일반스크립트의동작자체를고쳤다고표현하지않는다. RDS상위모듈입력오류·Mockassert내부module참조/nullCIDR·스텁하네스의초기실패/skip은같은findings기록에보존했다. 최종Mock13pass/0fail/0skip의8error diagnostic은expect_failures로확인하는정상부정사례이며실패 은폐가아니다.

- **실행:** 3rootvalidate,변경TFfmt-check/diff-check,Mock13,실제compiledMockRDS5계약,runner스텁16. 독립reviewer는별도하네스최종20케이스로다시검증했다.16+20을제품테스트36개로합산하지않는다.
- **실제외부조회/plan:** STS,Seoul/OsakaRDS,SeoulEKS/EC2,commonSecretmetadata,RDSoffering/EKS버전,기존3S3state의metadata·리소스수/출력명만수집. 실제Networkplan25create/0update/0delete. 전후S3version/ETag/serial동일,기존3state managed0/output없음. 전체rawstate/Secret값을결과에저장하지않았다.
- **의도적미실행:** 실제02/03전체plan(선행network/EKS/stateoutput현재없음),AWSapply/GitOpsSync/SecretValue공유/DB접속·migration·쓰기/복제·승격/Failback·cleanup·RPO/RTO·G5/G6. 이는Mockskip이아니며별도내일조건이다.
- **재현:** 결과에실행명령·소스byte/LFhash·provider/moduleversions·원문safe로그를포함. .localbinaryNetworkplan은비공개검토용이고내일재사용않음. 외부collector는검증오케스트레이션/필터용이며파일위치/hash를기록한다. 핵심재현은repo의prepare/checker/stub명령으로가능하다.

## 실패·보안·수명주기 검토

입력누락/engine·backup·snapshot형식/잘못된VPC,계정불일치·CIDR와remote state/workspace혼동을검사한다. 부분실패/UNKNOWN은같은state/식별자로실자원대조후재계획;자동재시도·새state중복생성·`-target`우회없음. 검토plan은lock=false로원격lock쓰기없고,실행은새lockedplan으로동시성보호한다. 오늘원격state변화없음을실제metadata로대조했지만내일동시변경을보장하지않는다.

DR격리시node접속제거/관리egress활성SG추종을검증하지만기존TCP세션/기수락UNKNOWN작업Fencing은별도DB·앱실증이다. 관리SG는연결ready가아니고실제승인relay부착이필요하다. credential은 기존 계약대로Terraformstate/plan에들어가므로로컬/privateS3접근통제·로그미공유를전제로한다. provider5용exportcredentials는메모리에서만설정후finally복원하며값을결과로내보내지않는다. EKS/Helm의CLI토큰도동일profile/region환경에서수행해야한다.

정리시DRflag를끄지않고삭제보호만해제하여엔진·backup·finalSnapshot을보존한다. promotion후기존root재적용·일괄destroy는금지하고Source/Replica역할/lineage·Failback/재보호·CMK와snapshot보존을다시판단한다. 기존03-data의force_destroyS3·Secret즉시삭제는실행전체범위의잔여위험으로명시했다. DB/리전밖Ledger원본보존은cleanup과분리한다. session/channel/브라우저UI동시성은이번Terraform설정/CLI준비변경에는해당없다.

## 독립 리뷰와 판정

`/root/seoul_premerge_review`가PRE_MERGE_AUDIT/CONTRIBUTING/관련SSOT,기존152승계manifest150LFhash/파일집합(불일치0),이번전체delta·공유consumer·실패/cleanup을검토했다. S05/06/07을발견했고수정후재검토했다. Mock13/compiled5를독립재실행하고별도임시repo/CLI스텁20을최종runnerhash에서PASS했다. 실제AWS조회/Networkplan은구현자수집근거를검토하며독립AWSapply/실제DB검증은없다. 최종문서·Evidence집합/hash정합검토는results의reviewer항목에기록한다.

**판정:** 로컬서울재배포준비범위의코드/문서/비파괴검증은감사조건을충족했다. 이는PR38원격수정·merge승인,LBT57완료,내일실제배포성공또는G5/G6GO를뜻하지않는다. 내일실제단계별lockedplan·승인CIDR/비용·실자원생성/인수·TailscaleDB접속이남는다. 관련담당자review와현재원격HEAD/main대조후사용자가승인한범위에서만후속작업한다.
