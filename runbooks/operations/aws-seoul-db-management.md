# LBT-57 · 전용 사설 관리 EC2 + SSM DB 접속

2026-11-04. **IaC/로컬 검증 준비 · AWS 미적용 · 실제 접속/Fencing 미검증.** 사용자 선택은 AWS 전용 관리 EC2+SSM이다. 로컬 OpenStack용 Tailscale을 요구하지 않고 기존 GitOps/EKS 노드의 SG·스케줄링을 변경하지 않는다. 초기 Migration·정적 합성 데이터는 [기존 EKS Job](aws-seoul-db-jobs.md)으로 실행한다.

## 구성과 경계

- Seoul `03-data/db-management.tf`의 `db_management_enabled=false` 기본값은 신규 관리 리소스를 만들지 않는다. DR 후보 JSON은 true이며 기존 서울 `01 → 02 → 03` 상태에 전용 EC2를 추가한다. Source/RDS/앱 schema·SA 소유권은 바꾸지 않는다.
- 기존 private subnet 첫 번째(현재 `10.0.16.0/20`)의 NAT 기본 경로를 검사한다. DB 격리 subnet에 노드를 두지 않는다. public IP/SSH key/ingress 없음, Amazon 표준 AL2023 x86_64, `t3.micro`, 암호화 gp3 8GiB, IMDSv2/hop1, 종료 보호 기본 true. T3 credit은 standard라 추가 unlimited credit 과금은 없지만 CPU 제한 가능성이 있다.
- EC2에는 **전용 management SG + SSM HTTPS SG만** 부착한다. 기존 management SG의5432 egress는 normal/quarantine의 활성 DB SG를 따른다. 별도 SG는 SSM API용 TCP443 egress만 허용한다. SG는 FQDN을 제한할 수 없으므로443은 `0.0.0.0/0`이며 SSM 전용 목적지 필터와 같다고 설명하지 않는다. 앱/노드 SG와 관리 SG를 공유하지 않는다.
- `관리 EC2 → 기존 NAT → SSM(HTTPS443)`와 `관리 EC2 → VPC local route → RDS5432`는 다른 경로다. DB 트래픽은 NAT를 거치지 않는다. 신규 NAT/VPC Endpoint/Public IPv4는 추가하지 않는다. NAT의 기존 고정비와 추가 처리량, EC2/EBS 비용은 발생한다. 생성/장시간 유지/정리는 별도 승인 대상이다.
- EC2 instance role에는 `AmazonSSMManagedInstanceCore`만 연결한다. DB Secret 읽기/DB 로그인·종료 권한은 이 역할에 추가하지 않는다. DSN은 승인된 운영자 자격증명으로 PC의 제한된 private 파일에만 준비한다. user-data/instance profile/Evidence에 DB password를 넣지 않는다.
- 전용 Session 문서 `Labbit-Seoul-RDS-Forward`는 **현재 Source RDS hostname:5432 → local15432**를 고정한다. `sessionType=Port`, `properties.type=LocalPortForwarding`으로 PC listener를 선택한다. host/remote port/command 사용자 매개변수가 없으며 임의 셸 문서가 아니다. hostname은 RDS module output에서 연결한다. 문서의 실제 AWS schema 수용과 Agent 동작은 아직 미검증이다.
- 생성하는 운영자 policy는 정확한 EC2·전용 문서에 StartSession을 허용하고 `ssm:SessionDocumentAccessCheck`를 요구한다. OpenDataChannel/Resume/Terminate는 `${aws:username}-*` 본인 세션 ARN만 허용한다. **현재 IAM 사용자(admin3)용**이며 assumed-role/SSO용 범용 정책이라고 하지 않는다. 기존 사용자/role에 자동 연결하거나 기존 admin 권한을 축소하지 않는다. 인수 후 승인된 IAM 관리자가 정책 부착·실제 유효 권한을 확인한다.

## 적용 전 준비 — apply 금지 상태

1. [재배포 절차](aws-seoul-dr-redeploy.md)의 전체 비용·scope·G5·시험창을 인수한다. 예시 `dr-source.example.json`은 검토 후보일 뿐 실행 승인이 아니다.
2. 실제 Network/Cluster output과 같은 VPC의 private subnet·NAT route·NACL/DNS를 대조한다. 코드 guard는 조회 결과를 검증하며 NAT available/SSM 통신까지 증명하지 않는다. 기존 S3 endpoint만으로 SSM 연결이 되는 것은 아니다.
3. `db_management_ami_id=null`은 plan 당시 Amazon 소유/available/표준 AL2023/x86_64/HVM/EBS 조건으로 최신 AMI를 찾는다. 최초 검토 plan의 실제 AMI ID·AMI root minimum·Agent 버전을 확인하고, **승인용 입력 사본의 `db_management_ami_id`에 그 ID를 고정한 새 locked plan**을 검토한다. 나중에 latest가 바뀌어 무심코 관리 노드를 교체하지 않는다. 삭제보호·격리 중 instance replace가 보이면 HOLD다.
4. plan 전체의 EC2/8GiB EBS/SG/IAM/profile/SSM document/operator policy와 기존 RDS·Secret·기타03-data 변경을 검토한다. 기존 node/ENI에 수동 SG를 붙이거나 공통 nodegroup 설정을 바꾸지 않는다. plan/state 원문에는 credential이 있을 수 있으므로 제한된 로컬 경로만 사용한다.
5. 실제 배포 승인 후 정확한 새 plan을 적용한다. `terraform output -json db_management`는 declared metadata이며 Online/연결 PASS가 아니다. SSM Agent3.1.1374.0 이상(실제는 최신 패치), EC2 status/SSM Online, PC CLI/Session Manager plugin, 실제 IAM user 및 policy scope를 확인한다. Agent patch는 검토된 AMI/별도 관리 절차로 수행하며 DB 작업 중 무승인 교체하지 않는다.

## 실제 접속 예시 — 현재 미실행

먼저 출력 instance ID·AMI·private subnet·SG 전체를 실제 AWS와 대조하고 local15432에 다른 Run이 없는지 확인한다. 아래 명령은 시행일 별도 승인 후 실행한다. Session-type Port 문서는 CLI를 사용한다. Source 교체 후에는 문서 최신 버전·Endpoint를 다시 확인한다.

```powershell
aws ssm start-session --profile labbit-admin3 --region ap-northeast-2 --target '<db_management.instance_id>' --document-name Labbit-Seoul-RDS-Forward --reason 'LBT-57 <RUN_ID> DB management'
```

별도 터미널에서 승인된 DSN 파일과 [공식 RDS CA](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.SSL.html)를 사용한다. Windows chmod0600만으로 ACL이 보호되지 않으므로 user/SYSTEM/Admin 제한 ACL을 먼저 확인한다. credential 폴더는 Evidence/data 밖이며 Git/seal/공유에서 제외한다.

```powershell
python scripts/prepare_eks_db_connection.py --dsn-file '<제한된 DSN 파일>' --output '<새 private connection 폴더>' --host '<실제 Seoul RDS hostname>' --database labbit_db --user labbit_user --ca '<공식 CA 파일>' --local-forward-port 15432
$env:PGSERVICEFILE = '<private connection 폴더>/pg_service.conf'
$env:PGPASSFILE = '<private connection 폴더>/pgpass'
psql -X -w 'service=lbt57'
```

`host=<실RDS>`, `hostaddr=127.0.0.1`, local15432, `sslmode=verify-full`을 사용하므로 TCP는 터널로 보내고 TLS hostname 검증은 실제 RDS로 유지한다. `expected_host`를 localhost로 바꾸지 않는다. helper는 DB를 조회하지 않는다. DB 조회/세션 종료 권한과 기존 앱과 공유된 master role의 위험은 따로 확인한다. 새 제품 DB role/migration은 이 변경에서 만들지 않는다.

## Fencing 인수

1. 광근 API/Worker/Job/Connector Freeze·accepted/UNKNOWN 처리, 진욱 Argo/자동 재생성 방지, 주희 workload 네트워크 차단 및 희철 Evidence 연결을 인수한다. 이 EC2는 업무 workload를 실행하지 않는다.
2. 실제 management SG 소속 **전체 ENI**가 이 관리 EC2에만 있는지 확인한다. 앱/Proxy/다른 노드에 붙었다면 HOLD. 실제 EC2 SG 전체와 instance identity를 고정하고 관리 TLS·`pg_stat_activity` source·권한을 먼저 검증한다.
3. 같은 Source state/engine/backup/보호/고정 AMI/management=true 입력을 보존한 별도 quarantine plan을 사용한다. `admin_security_group_ids`는 이 관리 SG 정확히1개, `workload_security_group_ids`에는 실제 EKS nodeSG를 포함한다. guard가 잘못된 admin/workload 입력을 거부한다. 실제 모든 앱/Proxy 경로의 식별까지 자동 보장하지는 않는다.
4. 격리 SG로 RDS의 **전체 SG 목록을 교체**한 뒤 관리 접속 유지, 앱 기존 연결 쓰기 실패·새 연결 거절을 별도 확인한다. 식별한 앱 source/owner/PID/backend_start의 세션만 승인된 [DB 전환 절차](aws-osaka-db-transition.md)로 종료하고 관리/복제/RDS 내부 세션을 일괄 종료하지 않는다. SG 변경만으로 기존 세션이 끊긴다고 가정하지 않는다.
5. 관리 연결 성공·세션0만으로 Fencing PASS/승격하지 않는다. Single Writer·최종 marker/WAL·Provider/UNKNOWN 처리·복제/Replay·승격 승인을 각각 확인한다. 장애 원인 때문에 서울 SSM/EC2가 접근 불가하면 이 경로도 사용할 수 없다. 통신 단절을 차단 증거로 삼지 않으며 별도 검증되지 않으면 HOLD다.

**리전 한계:** 이 변경은 Seoul Source 관리 경로다. Osaka DB 관리 접속은 Osaka의 승인된 private 관리 경로가 따로 필요하며, 이 EC2가 Osaka에도 자동 접근한다고 하지 않는다. 실제 리전 전체 장애 복구 경로가 완성됐다는 판정은 제외한다.

## 증거·Cleanup

- SSM port forwarding은 SQL 내용을 세션 로그로 기록하지 않는다. 접속 API/사용자·대상/Run 참조와 실제 DB/차단 증거를 [Ledger 계약](aws-osaka-dr-ledger.md)에 따로 연결한다. Endpoint/ENI/PID·credential은 제한 원본에만 두고 공유본에 비밀값을 넣지 않는다.
- UNKNOWN이면 같은 instance/DSN/DB 역할/격리 상태부터 재조회한다. 초기생성 `db_quarantine=null`·다른 AMI·node SG를 그대로 재apply하지 않는다. SSM 중단이 DB transaction rollback을 뜻하지 않는다.
- Failback·재보호·Evidence 인수 및 유지/정리 승인 전에는 관리 EC2를 제거하지 않는다. 승인된 정리는 `db_management_enabled=true`와 나머지 Source/격리/AMI 입력을 유지한 채 `db_management_termination_protection=false`만 별도 plan/apply해 종료보호 해제를 실제 확인한다. 이후 새 계획에서 관리 자원 제거 또는 전체03-data 정리를 구분한다. 관리 경로 해제를 DB 앱 접근 재개와 묶지 않는다.
- EBS delete_on_termination=true이며 실제 종료 후 volume·SG·profile/role/policy·SSM document 잔존을 확인한다. 관리 host에 DB credential을 저장하지 않으며 PC private 파일/SSM 활성 세션도 정리한다. 원본 Evidence와 RDS final snapshot/KMS 보존은 별도다. SSM 문서/policy를 공유 재사용한 경우 임의 삭제하지 않는다.

## 공식 근거와 미검증

[SSM 네트워크](https://docs.aws.amazon.com/systems-manager/latest/userguide/setup-create-vpc.html), [remote-host forwarding](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-sessions-start.html), [Session schema](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-schema.html), [IAM 자체 세션 예시](https://docs.aws.amazon.com/systems-manager/latest/userguide/getting-started-restrict-access-examples.html), [문서 권한 조건](https://docs.aws.amazon.com/service-authorization/latest/reference/list_ssm.html), [AL2023 Agent](https://docs.aws.amazon.com/systems-manager/latest/userguide/ami-preinstalled-agent.html).

실제 AMI 조회/계정 권한·비용 승인·AWS plan/apply·SSM 문서 수용/Online·TCP/TLS·DB 권한·기존/신규 앱 차단·Promote/Failback은 아직 미검증이다. Offline Mock PASS를 이 결과로 확대하지 않는다.
