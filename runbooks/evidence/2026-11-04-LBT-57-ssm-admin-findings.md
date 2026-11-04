# LBT-57 · 전용 관리 EC2 / SSM 수정 전 findings

2026-11-04. Base `2b494893bb13fe75f10442868e039739e15648bb`, HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`, `codex/LBT-57-seoul-redeploy`의 미커밋 전체 후보 192파일에서 시작했다. 사용자 최신 지시는 기존 EKS Job 입력 유지 + AWS 전용 관리 EC2/SSM IaC 준비/검증이며 apply/push는 포함하지 않는다. 로컬 OpenStack용 Tailscale과 기존 EKS 노드 임시 전용화는 이 경로에 사용하지 않는다.

| ID / 심각도 | 수정 전 파일·라인 | 재현 조건 / 영향 | 요구·근거 / 수정·회귀 시험 |
|---|---|---|---|
| ADM-01 / P1 요구사항 공백 | `aws/terraform/environments/seoul/03-data/main.tf:29`, `outputs.tf:31` | 관리 SG만 있고 관리 인스턴스/IAM이 없음. SSM 접속 경로가 존재한다고 인수할 수 없음 | 사용자 전용 EC2+SSM 요청. opt-in private EC2/전용 IAM/명시적 미검증 output; 미선택 시 리소스 0, public IP/SSH 없음·IMDSv2·암호화·instance SG 검증 |
| ADM-02 / P1 연결 공백 | `aws/terraform/environments/seoul/03-data/main.tf:35` | 관리 SG는5432 egress만 있으므로 단독 부착 시 SSM443 통신 불가 | AWS SSM network prerequisites. 기존 NAT가 연결된 private subnet 확인 + 별도443 egress SG, DB5432는 활성 fence SG만. NAT 없는 route/다른 VPC·public subnet 거부 시험 |
| ADM-03 / P1 격리 공백 | `aws/terraform/environments/seoul/03-data/db-network-fence.tf:15` | 전용 관리 EC2 사용 중 다른 admin SG를 quarantine에 넣으면 관리 단절/다른 접근 허용 가능 | 사용자 Fencing 관리 경로. 전용 관리 SG 정확히1개와 실제 nodeSG가 workload 목록에 있는지 계획 guard; 정상/격리/틀린admin/workload negative 시험. 실제 전체 ENI·앱 세션 차단은 별도 실증 |
| ADM-04 / P2 문서 불일치 | `runbooks/operations/aws-seoul-db-admin-without-relay.md:3`, `aws-seoul-dr-redeploy.md:7` | 폐기한 GitOps 노드 임시 분리/SG 수동 부착 후보가 활성 실행 지시로 남음 | 최신 전용 EC2+SSM 선택으로 문서·handoff·Job/Ledger 참조를 정렬. 기존 노드 조작 제거 및 cleanup/권한/실환경 HOLD 명시 |
| ADM-05 / P1 권한 검사 공백 | 조건 추가 전 미커밋 `db-management.tf`의 `StartOnlyDedicatedForward` (수정 전 줄 번호 미보존; 현재193행) | StartSession에 EC2·문서 ARN만 나열하고 문서 접근 검사 조건을 빠뜨린 초안을 코드 분석에서 식별. 기본 문서 생략 요청까지 문서 권한을 검사하도록 강제할 필요가 있음 | AWS `ssm:SessionDocumentAccessCheck` 공식 조건을 `BoolIfExists=true`로 추가. compiled policy 및 Mock 단언으로 조건·정확한 대상·문서·본인 세션 범위 확인. 실제 IAM 허용/거부 시험은 구축 후 필요하며 기존 Administrator 권한 축소를 뜻하지 않음 |
| SSM-01 / P1 접속 결함 | 독립 리뷰 시 미커밋 `aws/terraform/environments/seoul/03-data/db-management.tf:175`、`tests/db-management.tftest.hcl:144`、`scripts/check_seoul_source_plan.py:84` | custom Port 문서에 `type=LocalPortForwarding`이 없음. 공식 PC 플러그인은 누락 시 stdin/stdout 스트림 방식을 선택해 runbook의 local15432 listener를 만들지 않음. 기존 Mock/checker도 동일 누락을 기대해 통과 | 사용자 DB 관리 접속 요청 및 [AWS portsession.go61–80](https://github.com/aws/session-manager-plugin/blob/mainline/src/sessionmanagerplugin/session/portsession/portsession.go#L61-L80). 독립 reviewer의 코드 분석을 원문으로 재확인. type 추가, Mock/compiled checker에 listener 선택 조건 추가 후 전체03 Mock 재실행. 실제 SSM listener/TLS는 미실행 |

근거는 코드 분석이며 실제 연결 실패를 재현한 것은 아니다. 사용자에게 수정 전 공백을 먼저 보고했다. `PRE_MERGE_AUDIT.md`에 따른 독립 reviewer의 사전 위험 검토를 반영한다. 기존 Source/Replica/SA 소유권·Ledger ACK·원본 데이터 RPO 계약은 변경하지 않는다.
