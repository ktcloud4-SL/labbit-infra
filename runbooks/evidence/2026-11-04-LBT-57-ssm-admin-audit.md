# LBT-57 · 전용 관리 EC2 / SSM pre-merge audit

2026-11-04 Windows / PowerShell7, Terraform1.15.8, AWS provider5.100.0, Python3.12.14. 목적은 **기존 Seoul Source의 전용 private DB 관리 경로를 IaC로 준비하고 offline 검증**하는 것이다. AWS 생성·DB 쓰기·remote push·merge·외부 전달은 수행하지 않았다. LBT-57 전체 완료 또는 G5/G6 GO 판정이 아니다.

## 기준과 전체 변경 범위

- 저장소 labbit-infra, branch `codex/LBT-57-seoul-redeploy`, base `2b494893bb13fe75f10442868e039739e15648bb`, HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`. 최신 원격 main `ca66c4de14d9f66d9b14a99b0a8416005cdf4a82`를 조회했다. PR38 원격은 open/draft/HEAD233ee3e이며 로컬 후보와 구분한다.
- base→HEAD152파일 + staged/unstaged/untracked의 합집합 전체를 [결과 JSON](2026-11-04-LBT-57-ssm-admin-results.json)에 파일별 목적·경계·검토 방식·LF SHA256으로 기록한다. 이번 최초 snapshot192파일에서 폐기한 임시 노드 관리 런북1개를 제거했다. 현재 audit/result 자체2개는 순환 해시를 피하려고 manifest 해시에서 제외하지만 목록에는 포함한다.
- 기존 Osaka PR·모듈·Evidence는 [기존 publish audit](2026-11-03-LBT-57-sa-render-publish-audit.md)의 해시를 대조해 승계한다. 당시150파일 중144개 일치, 달라진 Seoul03 prerequisites/main/fence test, RDS main/variables, README6개는 현재/선행 Seoul 변경으로 별도 검토한다. 기존152파일17k줄을 이번에 전부 새로 읽거나 모든 옛 실험을 다시 실행했다고 주장하지 않는다. 과거 Evidence의 실행일·한계를 보존한다.
- 새 `db-management.tf`·13개 management Mock run·candidate/outputs·compiled checker와 management/Seoul/EKSJob/Ledger 런북을 직접 검토했다. 기존 Source·Synthetic/Ledger·EKS Job 코드도 전체 후보에 포함하며 선행 검토/해시 및 현재78 Python regression으로 변경 경계를 확인했다.
- ignored `.terraform` module cache, `.local/synthetic/python-deps`, `.local/ssm-admin-audit`는 재현 의존성/로컬 로그다. state·실제 credential·원문 plan은 공유하지 않는다. 캐시 해석 버전 VPC5.21.0, EKS20.37.2/KMS2.1.0, RDS6.13.1. `init -upgrade`로 해석 버전이 바뀌면 재검토한다.

## 최신 원문과 적용 범위

부모가 이번 실행에서 [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57) 본문·최신댓글(updated2026-11-04T11:39:15.428+0900), [G5/G6 packet53149698](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/53149698), [Delivery/Drill45842435](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435), [D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749)(lastModified2026-10-29)을 직접 조회했다. Confluence 도구는 정확한 revision 번호 대신 상대 lastModified를 반환하므로 본문을 기준으로 확인했으며 v36이 최신 번호라고 단정하지 않는다. 잘못된 raw URL fetch2회는 INVALID_ARGUMENT였고 ID 기반 도구로 다시 조회했다.

프로젝트 CONTRIBUTING 및 사용자 PRE_MERGE_AUDIT를 읽었다. Repo 하위 AGENTS/TESTING 파일은 검색에서 발견되지 않았다. 사용자 최신 결정이 AWS 전용 EC2/SSM이며 OpenStack Tailscale·기존 GitOps 노드 임시 분리는 채택하지 않는다. HTTP/Connector/Realtime 제품 계약·새 DB schema 변경은 없음: 관리 전송 경로만 추가한다. 초기 Migration/seed는 기존 EKS Job이며 app runtime/migration SSOT를 대체하지 않는다. 최종 app digest/migration freeze는 배포 전 인수 항목이다.

## 요구사항 → 구현 → 검증 추적

| 요구·AC / 원문 | 구현 | 자동 테스트 / 실제 실행 | 실환경 Evidence·공백 / 판정 |
|---|---|---|---|
| 사용자 전용 EC2+SSM, 기존 Seoul Source | `03-data/db-management.tf:3,25,138`, candidateJSON, outputs | disabled / reviewed_management_source_candidate / private_ssm_host run; compiled 실제 EC2·RDS 대조 | opt-in false 기본/후보true. 실제 AMI·EC2 미생성. IaC 충족 |
| private·무SSH·SSM outbound / AWS network prerequisites | `db-management.tf:58,69,99,107,138` | public subnet·foreign VPC·NAT 없는/IGW route 부정분기, ingress0·PublicIPfalse·IMDSv2·encrypted8GiB·standard credit | NACL/DNS/NAT available/Agent Online는 구축후. NAT는 SSM443, DB5432는 VPC local. Offline 충족 |
| DB만 고정 포워딩, 최소 instance role/운영자 범위 | `db-management.tf:117,166,186` | fixed-forwarding run 및 compiled document type/host5432/local15432, exact instance/document ARN·SessionDocumentAccessCheck·본인session 검사 | custom doc AWS 수용/Agent>=3.1.1374/plugin/listener·실제 IAM 거부 미검증. 운영자 policy 미부착/IAM user 전용, 기존 admin3 광범위 권한 축소 아님 |
| Fencing 후 관리 유지·앱 SG 제외 / packet·Delivery·사용자 수동 Fencing | `db-management.tf:69`, 기존 `main.tf:29,35`, fence module | quarantine run, 틀린 adminSG·실제 nodeSG 누락 거부, compiled 실제 RDS SG전체 교체·management egress·quarantine ingress 대조 | 실제 ENI 단독소유/기존·신규 앱 실패/세션 종료/accepted·UNKNOWN 처리는 미실증. management가 없는데 준비됐다는 output 금지 |
| Source 보호/Replica 선행 조건·Single Writer / LBT57·D24 | 기존 Seoul source guard, RDS module, source example | 기존 Source13 Mock + 관리13 Mock 중 combined source case, compiled RDS5계약. 보호·backup7·16.15·gp3·normal/quarantine 보존 | 실제 RDS·Replica/KMS/승격/Failback 미실행. 합성 측정과 삭제된 원본 RPO 구분 유지 |
| Migration·seed EKS Job 유지, TLS 실RDS 검증 | 기존 `prepare_seoul_db_jobs.py`, `prepare_eks_db_connection.py`, Job 런북 | 현재 Python78개 전체, EKS Job/TLS/실제 GitBash readback 출력경계 회귀 포함 | EKS Job 적용·실제 CSI credential/TLS·SQL은 미실행. 전용 host는 DB password를 보관하지 않음 |
| 승인 전 생성 금지·전체 계획/정리 경계 | prepare-seoul-dr runner / 관리 런북 | CLI stub16개. 잘못된 계정/state/CIDR/argument/plan 오류 중단 및 apply 미호출 | 실제 state 기반 locked plan 없음. 비용·고정 AMI·운영자 권한 인수 후 실행일 별도 계획 |
| Ledger/ACK·UNKNOWN·리전 밖 원본 | 기존 Ledger/저장 runbook 및 script | 현재 Python regression + 기존 storage audit/hash 승계 | 이번 변경이 실제 ACK/RPO/복구 대조를 증명하지 않음. 공유 원본 Evidence도 이번에 새 업로드하지 않음 |

## Findings와 독립 리뷰

[수정 전 findings](2026-11-04-LBT-57-ssm-admin-findings.md)의 ADM01–04 요구/연결/격리/문서 공백과 ADM05 문서 권한 조건을 보고 후 보완했다. 독립 reviewer `/root/pr38_fencing_readiness_review`가 **SSM-01/P1: Port document의 LocalPortForwarding type 누락**을 발견했고 부모도 [AWS plugin 원문](https://github.com/aws/session-manager-plugin/blob/mainline/src/sessionmanagerplugin/session/portsession/portsession.go#L61-L80)으로 검증·사용자에게 보고 후 수정했다. 기존 Mock은 같은 누락을 모사해 통과했으며 이를 숨기지 않는다. 문서/Mock/compiled checker/runbook 정렬 후 부모·reviewer 모두26 Mock 및 compiled RDS5+management5를 다시 통과했다.

reviewer는 신규 EC2/IAM/SG/fencing/cleanup과 consumer를 직접 검토했다. reviewer가 승계한 별도147파일 중146 해시 일치·변경README 직접 검토. 부모의 publish150 manifest 대조와 기준 집합이 다르다. reviewer가 Jira/Confluence를 직접 재조회한 것은 아니며 부모가 전달한 최신 고정 scope와 저장소·공식 AWS 구현을 사용했다. 기존152 전체를 독립 agent가 이번에 새로 전독한 것은 아니다. 최종 검토 범위에서 남은 확정 P0/P1/P2 없음.

선택적 잔여 hardening: AMI root mapping이 아예 없으면 현재 `alltrue` guard는 빈 집합을 통과한다. Amazon-owned available EBS AL2023 filter의 정상 API에서 해당 누락이 실제 가능한지 확인하지 못해 재현 결함으로 단정하지 않았다. pinned AMI 성공 전용 Mock 및 실제 AMI 조회는 미실행이며 image-id 필터를 코드 검토했다. 실제 AMI ID 고정과 root 최소 크기 확인이 실행 전 필수다.

## 실행 결과와 실패 이력

- Seoul01/02/03 `terraform validate` PASS,03 fmtcheck와 `git diff --check` PASS. Git의 기존 ALB CRLF 경고는 기록하되 error는 아님.
- `python scripts/check_seoul_source_plan.py`: **Mock26 passed/0 failed/0 errored/0 skipped**, 실제 컴파일 RDS5·management5계약 PASS. 15개 error diagnostic은 `expect_failures` 부정 입력의 정상 결과다. raw plan/Secret은 출력하지 않는다.
- `PYTHONPATH=.local/synthetic/python-deps python -m unittest discover -s scripts/tests -p test_*.py -v`: **78 passed**, skip없음. Fake/local 파일·GitBash 경계이며 실제 AWS/DB/E2E가 아니다.
- `pwsh -NoProfile -File scripts/tests/test_prepare_seoul_dr.ps1`: **CLI_STUB_ONLY16 passed**. AWS/Terraform 명령은 가려져 실제 plan/자원 생성 없음.
- 첫 Windows `terraform test -filter=tests/db-management.tftest.hcl`은 구분자 문제로0 test를 실행했으므로 검증으로 인정하지 않았다. 이후 전체 test로 대체했다.
- 최초 전체 Mock15passed/2failed/8skipped는 Optional+Computed key_name의 Mock 가짜값과 cross-module 직접 단언이라는 테스트 설정 오류였다. 고쳐25PASS, combined case 추가26PASS. SSM-01 수정 전26PASS는 실제 포워딩 정확성 증거가 아니며 수정 후26을 다시 실행했다. 초기 로그는 ignored `.local/ssm-admin-audit`에 보존한다.
- 첫 PowerShell 스텁 호출의 wrapper exit2는 내부 성공 plan용 `$LASTEXITCODE=2`가 남은 결과였다. 실제 JSON PASS16을 확인하고 명시적 status 검사 wrapper에서 exit0으로 재실행했다. 관리 checker 자체의 session ARN suffix 오타는 첫 실행 전에 수정했다. manifest helper 초회 cp949 decode 실패는 UTF8 명시로 재실행했으며 제품 코드와 무관하다.
- 이전 Osaka render/Mock/실제 로컬 PostgreSQL 실험은 hash가 일치하는 과거 Evidence로만 승계하며 오늘 재실행 또는 RDS 실증으로 표시하지 않는다.

## 실패·보안·수명주기와 최종 판정

잘못된 subnet/VPC/NAT/AMI 크기/quarantine 입력은 plan guard에서 중단한다. SG 의존성은 관리 SG 자체가 fence module에 의존하지 않고 별도 egress만 활성 DB SG를 참조하므로 순환하지 않는다. RDS SG 변경만으로 기존 세션 종료를 가정하지 않으며 backend_start/PID/owner 식별·승인 후 세션 종료와 실제 기존/신규 쓰기 실패가 별도 gate다. SSM 중단은 DB transaction rollback/앱 fencing PASS가 아니다. UNKNOWN이면 동일 state/identity/DB 역할을 재조회한다.

IAM instance role은 SSMCore만, password/DSN user-data 없음. 443 SG는0/0이므로 AWS endpoint 전용 목적지 제한이라고 주장하지 않는다. forwarding SQL 내용은 SSM session logging으로 보존되지 않아 별도 제한 원본 Evidence가 필요하다. 관리SG 전체 ENI 소유권과 IAM 유효 권한은 실제 조회해야 한다. IAMuser session ARN을 SSO에 그대로 재사용하지 않는다.

관리 host 종료보호 기본true·암호화 root 삭제연동. latest AMI 자동 변경에 따른 교체 방지를 위해 실제 ID를 고정한다. Failback·재보호·Evidence 인수 전 제거 금지. 승인된 cleanup은 동일 Source/격리 입력을 유지한 채 종료보호만 별도 해제 계획 후 제거한다. 기존 RDS final snapshot/KMS·Evidence 보존과 SG/profile/role/policy/doc/EBS 잔존 확인을 분리한다. Provider mutation 재시도·동시작업은 Terraform state lock/정확한 새 계획·실제 자원 조회로 통제하며 이번 offline 실행으로 crash/경합 복구를 실증했다고 하지 않는다.

**판정: 요청한 로컬 IaC 준비·offline 검증은 충족하며 코드 리뷰 인수 가능한 상태.** 실제 AWS 배포 준비 완료/실환경 DR 완료 판정은 보류한다. 현재는 미커밋 로컬 후보이며 push/merge/팀 인수와 별개다. 남은 실제 조건은 전체 비용·실행창 승인, actual AMI 고정·새 locked plan, 운영자 권한·PC plugin 인수, EC2/SSM Online·문서 수용·listener/TLS·DB 권한, 전체 ENI 및 기존/신규 앱 Fencing 실증이다. **이 EC2는 Seoul 관리용이며 Osaka private DB 관리 경로/리전 전체 장애 증명은 포함하지 않는다.** 이 한계를 숨기고 Promote/Failback GO를 내리지 않는다.
