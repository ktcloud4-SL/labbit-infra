# LBT-57 · 기존 서울 Terraform 재배포와 DR Source 인수

2026-11-03 준비 / **최신 사용자 지시: 11/05 목요일 배포 후 DB 입력**. 오늘 AWS 생성·실제 RDS 쓰기·GitOps Sync는 실행하지 않는다. 기존 서울 `01-network → 02-cluster → 03-data`를 사용하고, 생성되는 **`labbit-seoul-rds`를 Osaka Replica Source로 인수**한다. 별도10.30/16 Source 후보/SSM 후보는 다른 worktree에 보존한 미선정 대안이다. 신규 합성 데이터의 측정은 삭제된 원본 데이터의 복구/RPO와 구분한다. 11/05 구축·11/06 Drill 목표와 실제 G5/G6 승인은 별도다. 기존 11/04 일정의 audit/evidence는 당시 실행 기록으로 보존한다.

합성 데이터는 [전용 생성·검증·정리 절차](aws-osaka-synthetic-data.md)를 사용한다. 생성은 offline이며, 목요일 실제 Source 확인·고정된 `labbit-migrate up` 완료 후 명시적으로 seed한다. 기본 후보는 조직1/수업1/강사1/학생3의 DB 관계이며 인증·Provider 실행 및 RPO Ledger 계측은 포함하지 않는다.

**11/04 접속 방식 갱신:** Migration·정적 합성 입력·대조는 [기존 EKS Job 방식](aws-seoul-db-jobs.md)으로 준비하며 초기 Job은 중계 EC2를 사용하지 않는다. Fencing 후 DB 관리는 [전용 사설 관리 EC2 + SSM](aws-seoul-db-management.md)으로 준비하며 SSM·TLS·차단 실증 전에는 사용 가능으로 판정하지 않는다. 로컬 OpenStack용 Tailscale이나 기존 EKS/GitOps 노드 임시 전용화를 사용하지 않는다. 앞의 별도 Source용 SSM 미선정 대안과는 다른 경로다.

## 배포 범위와 입력

| 구분 | 기존 코드 / 이번 배포 검토 후보 |
|---|---|
| 계정 / 리전 | 299311846289 / ap-northeast-2, profile labbit-admin3. 각 root provider도 계정 제한 |
| Network | VPC10.0.0.0/16, Public10.0.0.0/24·10.0.1.0/24, Private10.0.16.0/20·10.0.32.0/20, DB10.0.200.0/24·10.0.201.0/24, Seoul2a/2c. NAT1, S3 Gateway Endpoint. **10.30 승인 후보를 이 경로에서 생성하지 않음** |
| EKS | labbit-seoul-cluster /1.36, 기존 platform2·service2·observability1·gitops1=**6노드**. 축소/규격 변경은 하지 않음. 최신 main ca66c4de의 Seoul ALB Ingress 파일을 그대로 포함 |
| Source RDS | 기존 db.t3.micro/Multi-AZ/20GiB 유지. **이번 후보 PG16.15/gp3/backup7일**은 `03-data/dr-source.example.json` 명시입력. 기존 공통 기본16.9/backup0은 보존. 지원 metadata 확인과 최종 비용·적용값 확정은 구분 |
| Source 보호 | private/encrypted 명시, DR opt-in deletion protection=true, final snapshot 생략false, auto minor upgrade=false. Source KMS는 기존 RDS 모듈의 기본 AWS관리키 사용, Osaka는 기존 별도 리전 Replica CMK 입력 |
| DB 접근 | 초기 EKS Job은 Source DB5432의 실제 Seoul nodeSG 허용을 사용. Fencing 때는 앱과 공통 nodeSG를 계속 허용하지 않으며, 전용managementSG를 새 전용 관리 EC2에만 연결한다. managementSG는 인바운드없음/활성DBSG에5432egress만. 실제 관리 ENI 소유권·SSM·DNS/TLS·차단은 구축후 검증. 빈SG 생성만으로접속가능 표시금지 |
| 그 외03-data | 기존 ECR, RDS password/DSN Secrets, 관측성 S3·IAM/PodIdentity도 포함. RDS만의 비용/생성이라고 설명하지 않음 |

**상태 보관:** 기존 S3 key `seoul/01-network`, `seoul/02-cluster`, `seoul/03-data`의 `terraform.tfstate`, bucket labbit-tfstate-ktcloud4-sl, default workspace를 사용한다. 새 별도 Source state로 우회하거나 기존 state를 지우지 않는다. 새03은02의 `node_security_group_id` output을 읽으므로02 적용·output 인수 전에03 실제 plan을 시작하지 않는다.

## 오늘 재현 가능한 검증

저장소 루트에서:

```powershell
# init-backend=false / validate3root / Mock tests. 실제 생성 없음.
.\scripts\prepare-seoul-dr.ps1 -Stage Validate

# Python3: 실제 컴파일된 Mock RDS resource와 후보JSON 대조. 비밀번호/전체plan 출력하지 않음.
python .\scripts\check_seoul_source_plan.py

# AWS/Terraform CLI를 가린 스텁 시험. 실제 AWS 호출 없음.
pwsh -NoProfile -File .\scripts\tests\test_prepare_seoul_dr.ps1

# 기존 원격 state에 대한 읽기 전용 Network plan. lock=false, 생성 없음.
.\scripts\prepare-seoul-dr.ps1 -Stage Network -Profile labbit-admin3
```

Terraform1.15.x / lockfile AWS5.100.0을 사용한다. 모듈 해석 버전 RDS6.13.1, VPC5.21.0, EKS20.37.2/KMS2.1.0은 결과파일에 기록한다. 서드파티 module 캐시가 재현 의존성이며 provider lockfile만으로 module버전이 고정되지는 않는다. init-upgrade를 하지 말고 해석버전이 바뀌면 다시 검토한다.

`prepare-seoul-dr.ps1`은 **apply 모드가 없다**. Validate 외 단계는 STS계정·default workspace·기존state존재를 확인하고 backend init/plan만 수행한다. TF_CLI_ARGS*/TF_DATA_DIR/nondefaultworkspace, 잘못된계정·CIDR, init/plan오류는 중단한다. AWS CLI login→provider5 인증은 export한 임시 credential을 프로세스 환경에서만 사용하고 finally에서 복원한다. 실제02/03 state·plan에는 기존 credential/SecretVersion 값이 포함될 수 있으므로 Git/채팅/공유로그에 원문을 올리지 않는다. .local은 Git 제외일 뿐 암호화/접근제어 수단은 아니므로 실행 PC/디렉터리 접근권한을 제한한다.

`scripts/deploy-seoul.ps1`은 기존 일반용 auto-approve 스크립트다. **이번 준비·실행에 사용하지 않는다.** 오늘의 Network plan은 검토용이며 배포일(11/05)에 재조회·새 locked plan으로 교체한다. 오늘 없는 Network/EKS output을 꾸며02/03 실제 plan을 통과시키지 않는다.

## 목요일11/05 배포일의 단계별 실행 순서

1. **실행 시작 전:** 실제 채택한 commit/로컬 전체 diff, 계정·state·현재자원, 승인된 관리자 공인CIDR, 진희 비용 검증/광근 Scope·가동시간·정리 기준을 확인한다. 비용에는 서울6노드/EKS/NAT/ALB/WAF/IPv4/RDS·스토리지·Secrets/S3, 관리 EC2 t3.micro/암호화8GiB gp3·SSM 추가 NAT 처리량, Osaka·전송·추가보존/Failback을 포함한다. 이전10.30 Source 단독 소계는 전체 서울 견적이 아니다.
2. **Network:** 전체 새 plan을 검토하고 정확히 해당 plan을 적용. VPC/6subnet/DBsubnetgroup/NAT/route 출력과 S3state를 인수한다. 기존명·다른state소유자원이 보이면 import/수정 판단 전 중단한다.
3. **Cluster:** 위 실제 Network output을 읽고 승인된 `whitelist_ips`를 명시한다. common GHCR/deploy-key는 metadata만 오늘 확인했으며 실제 GetSecretValue·Git fetch/Pull 권한은 적용 시 검증한다. EKS/helm/kubernetes를 함께 포함하므로 최초plan/API·AccessEntry·CRD/Helm오류를 임의 `-target`/auto-approve로 숨기지 않는다. 실패 시 state/생성자원과events를 대조하고 같은 state로 후속 계획을 세운다. Node Ready/PodIdentity Agent/컨트롤러·Ingress·실제 인증과 새 `node_security_group_id` output을 확인한다.
4. **Data:** `dr-source.example.json`의 비용·버전·snapshot prefix를 검토한 사본을 Git 제외 경로에 고정한다. DRtrue/삭제보호true/backup7/PG16.15/gp3를 명시한 전체 새plan을 확인한다. ECR/Secret/IAM/S3 등 부수 자원도 함께 검토 후 정확한plan 적용. **db_quarantine=null은 최초생성용이며 Fencing·승격 이후 재사용 금지**.
5. **Source 인수:** 실제 RDS available/ARN/resourceID/endpoint, MultiAZ/버전/backup>0/encryption/KMS/DBsubnet·전체SG를 API와 대조한다. `terraform output -json source_handoff`는 metadata 요청/출력일 뿐 연결·복제·G5증거가 아니다. endpoint에port가 붙는 출력과 host전용값을 구분한다. 담당자에게는 생성 후 실제값만 공유한다.
6. **DB 접속·제품 기준선:** 기존 EKS Job으로 DNS/TLS/CSI credential·새DB연결을 검증한다. [확인된 제품 배포 후보](../inputs/seoul-dr-product-candidate.json)의 App commit·Backend digest·Migration 전체 hash를 generator에서 대조하고, 실행 전 최종 freeze를 인수한 뒤 기존 자동 hook 중복을 통제한 뒤 `labbit-migrate`를 rollout 이전 별도 Job으로 실행한다. 이어 합성 seed Job·외부 readback 인수 후 rollout한다. PM repo `ghcr.io/ktcloud4-sl/backend`, SSOT `labbit-app/db/migrations`, `runtime/contract.yaml`의 `artifacts.migration`·`saas.database`. production은 `LABBIT_DATABASE_DSN_FILE`을 사용한다. 임의 SQL로 제품schema를 대체하지 않는다. Fencing 관리 경로는 전용 EC2/SSM을 별도로 검증하며 service Job의 접속 성공으로 대체하지 않는다.
7. **Osaka로 연결:** 실제 Source `labbit-seoul-rds`로 Osaka config/inventory 갱신 → prerequisites 실제output → warm-standby Replica → bootstrap 인수. Sourcebackup>0/encrypted/available·복제 lineage/lag·KMS권한 확인 후 진행한다. Osaka Replica는 기존 micro/Single-AZ 후보이며 SeoulMultiAZ와구분한다. GitOps SA생성labbit/backend·Infra PodIdentity/Namespace/SPC 합의를 유지한다.

### 새 locked plan과 apply를 실행할 인증 세션 예시 — 오늘 실행하지 않음

아래는 **사용자가 목요일11/05 실제 실행을 지시한 뒤** 해당 stage에 적용할 절차 예시다. Stage별 prerequisite/비용/전체 diff를 확인하며 같은 인증세션에서 plan/show/정확한planapply를 실행한다. runner의 export환경은 종료 시 복원되므로 단순 AWS_PROFILE만으로 provider5가 인증된다고 가정하지 않는다.

```powershell
$names = @('AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','AWS_SESSION_TOKEN','AWS_PROFILE','AWS_REGION','AWS_DEFAULT_REGION')
$saved = @{}
foreach ($name in $names) { $saved[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
try {
    $credential = aws configure export-credentials --profile labbit-admin3 --format process | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw 'AWS 인증 실패' }
    $env:AWS_ACCESS_KEY_ID = $credential.AccessKeyId
    $env:AWS_SECRET_ACCESS_KEY = $credential.SecretAccessKey
    $env:AWS_SESSION_TOKEN = $credential.SessionToken
    $env:AWS_PROFILE = 'labbit-admin3'
    $env:AWS_REGION = $env:AWS_DEFAULT_REGION = 'ap-northeast-2'

    # stage별 실제 root·입력파일·새 plan경로를 지정한다.
    # 01-network: 별도 tfvars 없음
    # 02-cluster: 승인된 whitelist_ips가 든 입력파일
    # 03-data: 검토한 DR Source 입력파일; 기존 전체 입력/격리상태도 보존
    # terraform -chdir=$root init -reconfigure -input=false -lockfile=readonly
    # terraform -chdir=$root plan -input=false -lock-timeout=5m -out=$newPlan [-var-file=$actualInput]
    # terraform -chdir=$root show $newPlan
    # terraform -chdir=$root apply $newPlan
    # 각 native command의 LASTEXITCODE가0이아니면다음명령금지.
} finally {
    $credential = $null
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$saved[$name],'Process') }
}
```

## 남은 인수와 종료 기준

| 담당 | 남은 실제 인수 |
|---|---|
| 서빈 | 목요일11/05 새lockedplan/실제01→02→03, RDS실제정보·TLS·credential주입, 합성쓰기/성공ACK/복구대조 원본. 오늘은NOT EXECUTED |
| 진희 / 광근 | 전체서울+Osaka실행비용·상한/시간·유지정리, 최종App digest·migration/Fixture범위·G5GO. 인프라코드준비와제품복구실증분리 |
| 주희 + 서빈 | 기존서울10.0 EKS Job DNS/TLS·5432 경로, Fencing 전용 관리 EC2·관리SG 단독 소유/SSM·실제차단 검증. 생성후OsakaDBendpoint/CIDR로5432정책인수. 10.30비중첩검토를실제10.0접속증거로대체하지않음 |
| 진욱 | #96 충돌·서울Backend/Web이미지/Service·VS포트 정합,실제GitOps채택SHA/Sync/이미지Pull. 임의태그선택않음 |
| 희철 + 서빈 | UTCISO8601/clock동기화·오차,쓰기주기/Fixture ID/RUN_ID·sequence/요청ID/실제ACK,장애DB·리전밖제한된원본저장경로.희철Timeline/RTO·RPO판정연결 |

DR 중에는 동일 Source 입력·state·식별자를 유지한다. 실패/UNKNOWN이면 실제자원/state/DB역할을 먼저 대조하며 새이름/새state로 중복 생성하지 않는다. 기존서울master password와DSN의Terraformstate저장계약은 이번에 변경하지 않았다. 신규Source마다비밀번호를수동으로중복생성하거나Secret원문을증거에첨부하지않는다.

**정리:** Replica관계가 있는Source는단순Stop으로비용중단을가정하지않는다. 승격·Fencing후기존Seoul/Osaka구성재적용/일괄destroy금지. 보존·Failback/재보호판단과snapshot/KMS사용가능성을 확인한다. 승인된Source정리에서는 **source_dr_enabled=true/동일engine/storage/backup/snapshot prefix를유지한채 source_deletion_protection=false만별도plan으로변경**하고, 실제삭제보호해제확인후새destroyplan을검토한다. `source_dr_enabled=false`로정리하지않는다(기존기본으로되돌아가finalsnapshot도생략됨). RDS6.13.1은prefix+DBidentifier+randomhex로최종Snapshot이름을생성하며정확한이름을수집한다. generic destroy-seoul을자동실행하지않고전체03-data의Secret즉시삭제/S3 force_destroy와원본Evidence보존을구분한다. 종료후DB·Snapshot/backup·KMS·Secret·S3·NAT/IPv4·EKS/ALB/관리경로잔존과비용을확인한다.

[수정 전 findings](../evidence/2026-11-03-LBT-57-seoul-redeploy-findings.md) · [감사](../evidence/2026-11-03-LBT-57-seoul-redeploy-audit.md) · [검증 결과](../evidence/2026-11-03-LBT-57-seoul-redeploy-results.json).
