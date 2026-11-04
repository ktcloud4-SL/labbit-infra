# LBT-57 DB 승격·이전 Writer 격리·Single Writer 준비안

2026-10-29 / **REVIEW DRAFT · NOT EXECUTED**. 사용자 승인 범위는 준비/설명이며 AWS 조회·변경/운영DB연결·SQL실행/승격/배포를 하지 않았다. 점검SQL은별도localhost PostgreSQL16.15에서조회동작만검증했다. G4 진행 중, Sprint03 G5 준비·별도승인 후 실제 검증한다. Terraform PR38의 Replica 생성 코드와 구분되는 수동 Runbook 초안이며 자동 Fencing 기능은 아니다.

## 1. 현재 코드와 추천 수단

기준 Infra commit18af39d8c1ebf52e7c12b9c064891d149b809cc0. 서울 `seoul/03-data/main.tf`는5432를VPC10.0.0.0/16에서허용하고 DSN에 RDS master인 labbit_user를사용한다. 실제AWS와현재배포role은이번에조회하지않았다. Osaka foundation은nodeSG만Replica접속허용,ReadReplica/삭제보호/IAM참조를제공하며승격·서울Fencing을자동실행하지않는다.

권장안: **업무·Worker 차단 → 서울 앱 DB 신규접속 격리 → 기존 앱 DB 세션 종료/재연결 거절 증명 → 최종WAL·Replica대조 → 승인된승격 → Osaka 제한검증 → Reconciliation → 별도업무/Worker개방**. DB계층과Provider계층 Fencing은독립증거를요구한다. 기존Workerlease만으로리전분리·기수락Provider작업종료를보장하지않는다.

## 2. 실행 전에 채울 입력 (현재 전부 실물 미확인)

진희님 코드/기술 검토 회신은 아래 §7에 반영했다. 회신 수신과 실제 AWS/DB 검증은 구분하며, 실물 미확인 상태는 유지한다.

- RunID/실행·검증·승인자,UTC/KST시각,시험창/CD동결범위·예산·중단권한.
- old/new account/region/DB ARN·identifier·DbiResourceId·endpoint·engine/version·복제source/lineage·KMS·snapshot참조. 서울이재생성됐다면새identity로다시작성.
- 서울 RDS에 붙은 **전체**SG와허용규칙/경유경로(RDSProxy/pooler/VPN/직접연결/배치/migration/admin),실제DB사용role·client주소·Pod/Job소유자. 하나의SG만막아도다른SG가허용하면차단실패.
- 복제·RDS관리통신영향을확인한격리SG설계와기존SG복원목록. 승인된전용DR관리실행위치/접속경로와관측권한·세션종료권한(실제RDS에서검증필요).
- 관리경로는서비스노드와분리된SG/주소/credential로제한. 현재운영앱과관리자role이같을수있어role이름만으로세션/권한을구분하지않는다. 식별불가하면HOLD. app운영권한분리는보안/DB Owner후속협의이며이번에임의변경하지않는다.
- 승인된업무검증record/ledger식별자·기대값·검증범위·canary정리방법(BackendOwner지정). 새제품테이블/schema를임의도입하지않는다.

## 3. Gate별 순서와 증거

| Gate | 실행 주체·준비할 행동 | PASS 근거 / HOLD |
|---|---|---|
| G0 대상확정 | Infra/검증자: 위입력·원복목록·백업/복원·권한과replica실존확인 | 과거endpoint/Ready재사용금지;account/DB/복제source불일치HOLD |
| G1 신규작업 Freeze | Backend+Delivery: old업무HTTP/WSS/내부우회/API쓰기·Workerclaim/dispatch/migration·Job/CD재기동차단 | 실제거절/실행없음증거. 외부503/Pod0/DNS변경만으로PASS불가 |
| G2 Provider 상태정리 | Backend+Connector: accepted/queued/running/UNKNOWN별actualProviderUUID/generation·결과대조 | 이미수락된작업은Workeroff후에도진행가능. 불명확하면승격/신규Mutation HOLD |
| G3 old DB Fence | Infra/Data: 아래격리+세션종료+negativeconnect검증 | 기존/신규쓰기경로모두닫히고지속통제됨. old리전연결불가만으로PASS불가 |
| G4 복제정합성 | Infra+Backend:쓰기freeze후최종marker/flushLSN고정,동일lineageReplica에서replay적용·marker/schema대조 | finalLSN NULL/lineage불명·업무commit확인불가·미완료tx불명시HOLD;ReplicaLag0단독PASS금지 |
| G5 승격승인 | 운영승인자: G0~4 독립증거수용후정확한Osaka대상만RDS수동승격 | 비동기복제손실허용정책미합의/oldfence미입증시HOLD. API응답유실이면상태재조회,중복승격재전송금지 |
| G6 DB 제한검증 | Infra+Backend:승격완료후newidentity/복제분리/in_recovery=false,실제appcredential로RW검증 | allow된canary commit→별도새sessionreadback;관측SELECT만으로쓰기성공주장금지. oldfence계속유지 |
| G7 Reconciliation→개방 | Backend/Connector→Delivery/운영:승격DB에서reconciliation-only,신규Mutation거절유지;이후단계별승인 | provider대조·SingleWriter·기수락작업확인후HTTP/WSS/Worker각각개방. role변경은Backend새process/Recreate,WSS중단측정 |

### G3: 추천하는 old DB 쓰기 차단 조합

1. Backend/Delivery가업무접근·모든writeproducer를차단하고예상재시작/Argo·Job이자동으로다시열지못하게통제한다. 명령성공과실제동작중지를구분한다.
2. **old RDS 접속허용목록을격리용으로교체/축소**하는승인된변경을준비한다. 전체attachedSG의합집합에서앱/Worker/migration/Proxy경유5432접근을없애고전용DR관리관측경로만남긴다. 격리SG를추가만하고기존VPC전체허용SG를남기면무효다. SG/관측경로는아직미생성·미구현이며Terraform또는승인된긴급변경방식을Owner와확정해야한다. live예외를Terraform/Argo가원복하지못하도록실행윈도조율과drift계획이필요하다.
3. SG차단이실제적용되고대상/동작을확인한후,관리경로에서기존앱·배치·migration세션을소유자/IP/PID/backend_start로정확히식별해승인된DB관리절차로종료한다. `pg_cancel_backend`는현재query취소일뿐접속차단수단아님. `pg_terminate_backend`성공신호만믿지말고해당session소멸/transaction종료를재조회한다. RDS내부/복제/관리세션을통째로종료하지않는다. 관리role·권한제약으로종료불가하거나사용자세션을구분못하면HOLD.
4. 원래앱경로/DBcredential을사용한 **기존connection의쓰기실패 + 새로운connection거절**을승인된fixture/위치에서확인한다. 단순TCPtimeout은보조증거이며잘못된DNS/credential로실패한것이아닌지대상식별·변경전대조가필요하다. 모든쓰기경로와preparedtransaction을확인,합의된짧은관측창동안재접속·writeproducer없음재관측. 관측창길이는첫실증후정한다.
5. 전용관리접속은읽기조회용운영통제로제한하고다른쓰기를금지한다. 관측가능성/금지유지가입증되지않으면HOLD. source가기술적으로RW Primary인사실과서비스쓰기접근을막은사실을구분해기록한다.

**피할 단독 수단:** DNS변경,Secret참조삭제/교체,Pod0,SG규칙1개삭제,Workerlease만으로Fencing판정하지않는다. 현재앱/masterrole공유가능성때문에 `ALTER ROLE NOLOGIN`/비밀번호교체를맹목적기본안으로사용하지않는다(기존세션과복제·Osakacredential영향별도). `default_transaction_read_only`는세션설정/권한에따라해제가능하므로강제보안차단을대체하지않는다. 광범위NACL/RDS재부팅·중지·source삭제도기본Fencing으로제안하지않는다.

### G4~6: WAL·승격·Single Writer 확인

- 정상계획전환에서는final업무marker의commit확인후모든쓰기producer/tx를freeze하고source flushLSN을기록한다. finalLSN이후업무commit이없음을보장하는통제가필요하다. Replica의receive만아니라**replayLSN >= finalLSN**과업무marker/schema·승인된업무데이터대조를확인한다. 동일source/복제history·승격전timeline일때만LSN비교가의미있다. WAL은관리/내부동작으로전진할수있으므로숫자정지만요구하지않는다.
- 장애로source finalLSN을얻을수없다면그상태를명시하고승인된최대손실정책/RPO·독립Fencing증거가필요하다. 현재확정정책/증거가없으면HOLD;통신단절을무손실·쓰기차단으로간주하지않는다.
- 승격은RDS의정확한region/DB를확인한별도수동승인행위다. 이문서는실행script를제공하지않고일괄자동화하지않는다. 승격은복제를끊고재부팅할수있으며원래Replica로되돌리는작업과다르다.
- `aws-osaka-db-checks.sql`은검토된대상에서나중에실행할SELECT-only점검이다. `pg_is_in_recovery=true`는승격전Replica,승격후false와sessionread_only=off는후보상태일뿐**실제appcredential의승인된commit/readback**이추가로필요하다. 승인된임시testrecord를기존합의된경로로쓰기/새session조회후정리한다. /readyz·RDSavailable만으로Writer확정금지.
- Single Writer PASS는**old쓰기경로격리+기존session/tx해소+지속재개차단**과**new의검증된쓰기허용**을묶어독립검증자가판정한다. source는격리돼도 `in_recovery=false`일수있다. '두DB중물리적으로RW가딱하나'를입증했다는표현금지;서비스관점의단일쓰기권한/경로를검증한다. 관리자break-glass포함우회변경은별도승인·감사하고기존PASS를재판정한다.

## 4. 최소 Evidence 양식 (실행 전 NOT VERIFIED)

| 필드 | 기록할 값 |
|---|---|
| identity/time | runID,old/newDBARN·DbiResourceId·region,실행자/검증자/승인자,시각 |
| old fence | 전체SGbefore/after참조,허용관리경로,모든producer차단,기존session전후·newconnectdeny증거ID |
| provider | accepted/UNKNOWN작업원장·UUID/generation/결과참조,미해결0또는대상별처리승인 |
| consistency | freeze시각/finalLSN/lineage/newreplayLSN,commitmarker·schema/업무대조증거,손실판정 |
| new writer | promote승인/요청·상태ID,newrole/endpoint·credential참조,appcanarycommit/readback증거ID |
| release | SingleWriter독립판정、reconciliation-only/새Mutation거절/업무·Worker개방승인 |

실제DSN/password/token/전체SQLquery/개인정보payload는Evidence에남기지않는다. 세션관측권한이불충분해행·컬럼이숨겨지면0건으로PASS하지않는다. 읽기전용SQL은운영DB에미실행이다. 로컬PostgreSQL16.15 Primary에서4개조회모두성공했고,Replica/recovery=true분기는실행하지않았다. 로컬PostgreSQL종료를확인했다.

## 5. 되돌리기·Failback·미완료

승격전HOLD면기존Primary상태유지;차단을해제할때도old가유일한서비스Writer인지증거재검토·승인한다. 승격후DNS만old로되돌리거나oldSG를열지않는다. new를유일서비스Writer로유지하며역복제/재보호를새로계획한다. Promote후Terraform의replicate_source_db선언과실제상태가달라지므로**기존root를무심코apply/destroy하지말고**state/DB역할/복제이력을Owner와재검토한다.

현재남은일: 격리SG/DR관리경로의구체구현·app/관리credential경계·종료권한·negativeprobe설계와준비,freeze/WAL업무marker·손실정책·관측창·승인자확정,Backend/Connector/Delivery최소변경,실제RDS복제/승격/SingleWriter/rollback실증. 문서·SQL준비는이수단들이이미구현·검증됐다는뜻이아니다. 기존3medium구성·AWS·DB·DNS·GitOps설정은변경하지않는다.

## 6. 근거·담당자 인계

### 2026-10-30 담당자 확인 요청 (요청 당시 기록; 진희님 회신은 §7, 광근님 확인 대기)

- **진희님:** 현재/재생성 Seoul DB 식별자와 실제 DB role·전체 SG·Proxy/배치 접속 경로를 확인해 주세요. 앱 접속을 모두 제거하면서 전용 DR 관리 경로와 복제를 유지할 격리 방식, 세션 조회/종료 권한, 기존·신규 접속 차단 검증 위치를 서빈과 검토 부탁드립니다. 현재 데이터 보존 필요 여부 및 필요 시 snapshot/KMS·복원 가능성, 다음 생성 시 backup 7일 입력도 확인 부탁드립니다. LBT-57 구현과 증거 정리는 서빈이 담당합니다.
- **광근님:** API·내부 요청·Worker·Job/migration의 모든 쓰기 중단과 재기동 방지 수단을 확인해 주세요. 기존 lease/reconciliation 재사용 범위와 추가 구현, accepted/UNKNOWN 작업의 Provider 대조·재개 조건, Recreate 종료 중 작업 처리, final commit marker 및 승격 후 app credential canary commit/새 연결 readback·정리 방법을 확인 부탁드립니다. Worker off만으로 전체 쓰기 차단된다고 판정하지 않습니다.
- 두 분 확인 후 실제 격리 구현과 검증 입력을 구체화합니다. 손실 허용 기준·승인자·관측창은 운영/Drill 협의 항목이며, 불명확하면 HOLD합니다. 이번 요청은 구현안 리뷰이며 승격·배포 실행 요청이 아닙니다.
- 최신 LBT-59 댓글 #10931(10/30 09:14 수정)을 대조했습니다. 실제 Output·CSI/SA·활성화 전 별도 Delivery 결합 검증이 필요하며, 이번 DB 문서/SQL 추가는 Terraform Output 계약을 변경하지 않습니다.

- [LBT56 #10824](https://samsunglions.atlassian.net/browse/LBT-56?focusedCommentId=10824),[LBT59 #10926/#10929](https://samsunglions.atlassian.net/browse/LBT-59?focusedCommentId=10929) 및사용자가전달한광근님회신. 최신조회10/29、Public503과내부DB/ProviderFencing분리.
- [AWS RDS promote](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.Promote.html):쓰기중단/Replica적용후승격,복제종료·재부팅.
- [AWS RDS PostgreSQL replica](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PostgreSQL.Replication.ReadReplicas.html):승격은단독Writer전환,원래Replica로단순복귀불가。
- [AWS security-group tracking](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/security-group-connection-tracking.html):규칙변경시기존trackedconnection이남을수있음。
- [RDS SG](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Overview.RDSSecurityGroups.html),[PostgreSQL16 administration](https://www.postgresql.org/docs/16/functions-admin.html),[statistics](https://www.postgresql.org/docs/16/monitoring-stats.html)로조회/권한/세션신호의한계확인。

서빈/진희Infra/Data=격리·승격·WAL/SingleWriter증거,광근Backend=업무write/claim/dispatch·reconciliation-only/작업상태,Connector담당=기수락Provider현실,진욱/희철Delivery=Public/내부접근·Recreate/이미지/라우팅/CD,희철Drill=통합증거,운영승인자=GO/HOLD/개방。확인후구현범위를정하며담당자를새로강제지정하지않는다。

## 7. 2026-10-30 진희님 회신 반영·공식 문서 재확인

**검토 회신 수신 / 실제 실행·권한·복제 상태 NOT VERIFIED.** 아래는 §3의 안전 조건을 구체화하며, 실행 명령이나 격리 구현을 추가하지 않는다.

### 복제와 SG

RDS PostgreSQL Cross-Region Replica는 snapshot 초기화 후 replication slot을 구성하고 **WAL streaming**을 수행한다. Aurora와 혼동해 'SG 5432를 전혀 거치지 않는 내부 스토리지 복제망'으로 설명하지 않는다. RDS는 Cross-Region 보안 채널과 필요한 보안 설정을 관리한다. 이 일반 설명만으로 우리 DB의 SG 변경 영향 유무를 단정하지 않는다. 앱 접근 허용 규칙과 관리·복제 관련 경로를 식별하고, 승인된 변경 후 replica 상태·replay 진행·최종 marker를 관측한다. 복제 불명/중단 시 G4 HOLD. 모든 앱 허용은 제거하되 필요한 복제 경로가 있다면 보존한다. 실제 네트워크 구현은 별도 검증 대상이다.

- [AWS PostgreSQL Cross-Region replication 절차](https://aws.amazon.com/blogs/database/best-practices-for-amazon-rds-for-postgresql-cross-region-read-replicas/)
- [AWS Read Replica 원리·Cross-Region 보안 채널](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html)

### read-only 보조 설정과 세션 종료

`default_transaction_read_only=on`은 트랜잭션의 **기본값**이며 세션/트랜잭션에서 재설정 가능하다. 기존 진행 중 쓰기 트랜잭션의 종료나 악의적/오설정된 앱의 쓰기 금지를 보장하지 않는다. SG 신규 연결 차단 + 식별된 기존 앱 세션 종료 + 재접속 거절/지속 통제를 대체하지 않는다.

`rds_superuser`는 PostgreSQL `SUPERUSER`와 다르다. PostgreSQL16의 `ALTER SYSTEM`은 superuser 또는 해당 parameter의 ALTER SYSTEM 권한을 요구하고 서버 설정 파일을 변경한다. RDS의 공식 설정 관리 방식은 parameter group 및 권한이 허용하는 `ALTER DATABASE`/`ALTER ROLE`/`SET`이다. 따라서 회신의 `ALTER SYSTEM ...; pg_reload_conf()`는 **실행 절차로 채택하지 않는다**. 지원/권한 실증 없이 실행 가능 또는 모든 버전에서 절대 불가라고 단정하지 않는다. read-only 보조 설정을 채택한다면 parameter 지원·scope·적용 방식·원복·Osaka 영향부터 별도 검토한다.

공식 문서는 `rds_superuser`의 `pg_stat_activity` 조회 및 세션 종료 권한을 설명한다. 진희님은 labbit_user의 해당 권한을 회신했으나, 재생성 후 실제 role/접속 권한과 조회 범위는 다시 확인한다. `datname='labbit_db'`만으로 다른 client session을 일괄 종료하면 다른 관리자 연결도 포함된다. 같은 role을 앱과 관리자가 공유할 수 있으므로 source/PID/backend_start·소유자를 대조해 **승인된 앱 대상만** 종료한다. PID 재사용/재접속도 재확인하고, 종료 응답 후 세션·트랜잭션 소멸을 확인한다. 식별 불가/권한 부족이면 HOLD. 현재 점검 SQL은 집계 조회용이며 종료 대상을 자동 산출하거나 종료하지 않는다.

- [RDS rds_superuser 권한과 NOSUPERUSER](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Appendix.PostgreSQL.CommonDBATasks.Roles.rds_superuser.html)
- [RDS parameter 관리](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Appendix.PostgreSQL.CommonDBATasks.Parameters.html)
- [PG16 ALTER SYSTEM 권한](https://www.postgresql.org/docs/16/sql-altersystem.html), [트랜잭션 기본값 override](https://www.postgresql.org/docs/16/sql-set-transaction.html), [종료 신호와 완료](https://www.postgresql.org/docs/16/functions-admin.html)

### 데이터 보존·snapshot·다음 생성 시 7일

진희님 회신 기준 현재 데이터는 테스트/모의훈련 데이터로 영구 보존 의무가 없다. **훈련/teardown 직전 수동 snapshot 1회 권고**를 준비 항목으로 수용한다. 실제 실행은 별도 승인 후이며 이번에 만들지 않았다. 예시 ID는 `labbit-seoul-rds-pre-dr-<run-id>`처럼 회차별 고유값을 쓰고 기존 snapshot을 덮어쓰기/삭제하지 않는다. 생성 요청 성공만으로 백업 완료라 하지 말고 정확한 source/region·snapshot ARN·`available`·KMS 접근/복원 입력·보존/삭제 책임을 확인한다. snapshot 존재는 restore 실증과 다르며, snapshot 이후 변경분 보존이나 무손실을 보장하지 않는다. 복구 시 새 DB·endpoint/Secret/SG 정합성과 비용을 재검토한다.

`source_backup_retention_days=7`을 다음 서울 생성 또는 승인된 작업 윈도우의 명시 입력으로 사용한다. 연결은 Seoul root → `backup_retention_days` → RDS `backup_retention_period`이다. 기본값0은 유지하며, 실제 source 보존기간 >0과 백업/복제 준비 상태를 확인한 후 Replica 생성으로 진행한다. 기존 DB 보존과 다음 DB의 백업7일은 별개다. 0↔양수 변경은 I/O 중단 가능성이 있으므로 승인된 윈도우에 영향 확인 후 수행한다.

- [수동 snapshot 생성·available·보존](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_CreateSnapshot.html)
- [삭제 시 백업과 수동 snapshot 보존 구분](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html)
- [Read Replica 생성 전제](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.Create.html)
- [자동 백업 활성화·보존기간 변경 영향](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.Enabling.html)

진희님 추가 기술 검토를 반영했지만 광근님 write freeze/marker/canary 확인, 구체 격리 SG·관리 경로·권한·probe 구현, 실제 RDS 검증은 여전히 남아 있다. 전체 담당자 확인 완료 또는 Single Writer PASS로 표시하지 않는다.

## 8. 2026-10-30 네트워크 격리 코드·운영 입력 준비

후속 준비로 `modules/db-network-fence`와 Seoul03-data의 opt-in 연결 코드를 추가했다. [구현 범위·운영 입력](aws-osaka-db-operations-inputs.md)을 참조한다. 위의 '격리SG 미구현' 기록 중 **Terraform 선언·연결은 준비됨**으로 갱신하며, 실제 SG 생성/적용·전용 관리 실행 위치와 권한·네트워크 probe·세션 종료/차단 실증은 미완료다.

기본 `db_quarantine=null`은 기존 SG 연결을 유지한다. 승인된 non-null 입력에서 전용 admin SG만 허용하는 격리 SG 하나로 RDS의 연결 목록을 교체한다. 선언값은 Single Writer 증거가 아니다. 격리 입력을 빼면 normal 접근이 복구될 수 있으므로 활성 입력 지속 공급·CD동결을 유지하고 승격 후 무심코 재apply하지 않는다.

상세 세션 식별 준비는 [SELECT-only inventory](aws-osaka-db-sessions.sql)로 제공한다. 이 SQL은 소유자를 자동 판단하거나 세션을 종료하지 않는다. 실제 owner 매핑과 종료 직전 PID/backend_start 재검증은 운영자가 수행한다. 광근/진욱 회신, 실제 Output/연결 검증, 실행·독립검증·승인자/손실 기준은 계속 확인 대기다.
