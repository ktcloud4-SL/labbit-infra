# LBT-57 DB 전환 준비 addendum audit

2026-10-29. 기준HEAD18af39d8c1ebf52e7c12b9c064891d149b809cc0 / branchfeat/LBT-57-osaka-pre-g5. 이번추가는운영Runbook·SELECT-onlySQL·로컬로그뿐이며Terraform/제품코드/원격PR/AWS는변경하지않았다. 기존120파일전체audit는final-draft-audit.md와source-manifest의기준그대로이며새자료를기존PASS로검증했다고표시하지않는다.

PRE_MERGE_AUDIT전체읽음,CONTRIBUTING및SeoulSG/DSN/RDS,OsakaReplica/currentoutputs,기존runtimeDSN계약과LBT56댓글10824/LBT59댓글10926·10929(10/29최신),사용자가전달한Backend직접회신을대조했다. 공식AWS승격/SGtracking/RDS SG와PG16admin/statistics를이번직접조회(운영runbook링크). HTTP/WSS/migrations제품계약변경없으며앱쓰기/Providerfencing은외부후속소유자경계로유지,제품회귀는이번문서/SELECT추가에해당없음.

| 요구 | 추가준비/검증 | 남은공백 |
|---|---|---|
| 이전Writer쓰기차단 | RunbookG1~3에모든producer/SG합집합/기존session종료/새접속deny/preparedtx/권한HOLD | 실제격리SG·관리경로·종료권한·negativeprobe구현/실증없음 |
| DB승격 | G4~6동일lineageWAL·업무marker·승인·복제분리/role·canarycommit/readback설계 | AWS API미호출,승격·canary미실행 |
| SingleWriter | old지속격리+new승인쓰기검증,물리RW와서비스쓰기구분,old불명HOLD | SingleWriter실증미완료,Reconciliation-only/acceptedUNKNOWN판정후속 |
| 점검수단 | SQL4SELECT/noquerytext/noDSN/no종료함수;로컬PG16.15Primary4조회PASS | AWS/RDSrole권한/Replica/recovery=true분기미실행 |

수정전확인된새제품결함은없다. 구현누락은기존Replica생성PR의명시된범위이므로임의완료/결함으로바꾸지않고구현과제·미검증으로분리했다. 기존SG만으로접속종료보장못함/앱master계정공유제약을사용자에게알리고제안작성. 불명확재시도/SG원복/승격후재apply/Provider중복실행방지를Gates에반영했다.

로컬테스트: 기존disposablePostgreSQLdata를loopback127.0.0.1:55457로기동,psql-X ON_ERROR_STOP=1로4개SELECT실행exit0,pg_ctl fast stop완료. DB/role/테이블/사용자데이터변경SQL없음. localhostmetadata만로그에기록,DSN/password/query본문없음. 실제source/candidate접속이나부하·RDSfailover/fencing미실행. skip테스트없음,미실행범위명시. SQL상태조회는자동PASS판정기가아니다.

독립reviewer /root/review_db_fencing_prep가두파일전체·소스경계읽고SG·세션·masterrole·2PC·WAL·failback검토,4SELECT정적검사/whitespacePASS,추가P0/P1/P2없음. 독립reviewer는DB실행안함;작성자가로컬Primary실행수행. 그후문서에로컬검증범위표현만추가했으며원격승인·push·G5실행은하지않았다.

판정: **DB전환준비안/점검SQL은로컬에서정리·검토했다. 실제Fencing구현완료·DB승격가능·SingleWriter PASS·G5완료·전체PR merge가능판정아님.** 구체SG/관리경로/권한·업무marker·손실정책·승인자와관측창을Owner와확정후실제구현·승인된실증필요. 현재DraftPR38은기존상태유지.
