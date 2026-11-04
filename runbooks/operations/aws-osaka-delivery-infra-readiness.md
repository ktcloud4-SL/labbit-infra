# Osaka Delivery 인수를 위한 Infra 선행조건

2026-11-03 소유권 갱신: SA는 GitOps, Pod Identity·SPC·Namespace는 Infra. 나머지 아래 네트워크/PR89 기록은 2026-10-30 당시 후보이며 현재 실환경 상태를 뜻하지 않는다. 희철 요청 4항목에 대한 코드 기준 계약. Warm Standby·medium3대·AWS 적용 보류 유지. GitOps PR89 `f68c9d30155f7c23e9201ae62c7e14d3fbcd01d7`의 비배포 후보를 읽기 전용으로 대조했다. 이 문서와 output은 승인·실물 동작 증거가 아니다.

## 1. Namespace 최초 생성과 PSA 순서

- **생성·라벨 단일 소유자: Infra bootstrap.** `helm_release.app_namespace`는 release record를 기존 `kube-system`에 두고, 대상 `backend_namespace`를 enforce/warn/audit 모두 Restricted v1.36, `istio-injection=enabled`, `name=<namespace>` 라벨과 함께 한 Namespace 객체로 생성한다. 시스템 namespace에는 앱 Restricted를 적용하지 않는다.
- `helm_release.backend_contract.create_namespace=false`, `depends_on=[app_namespace,...]`. Namespace release 성공 후 같은 namespace의 SPC를 설치한다. Backend SA는 별도 GitOps chart가 생성한다. 첫 앱 Pod는 이 bootstrap 뒤 별도 Delivery 승인/Activation에서만 만든다. Terraform target backend_contract의 dependency closure에 Namespace가 포함되는 Mock plan도 검사한다.
- GitOps의 `namespace-osaka-proposal.yaml`은 **동일 라벨 대조용 후보만** 유지하며 Argo에서 적용/prune하거나 CreateNamespace/managedNamespaceMetadata로 중복 소유하지 않는다. 희철은 Activation 변경에서 실제 대상 namespace=foundation/bootstrap output인지 확인한다. 별도 Job/마이그레이션/ephemeral 컨테이너도 admission 범위에서 검토한다.
- `prevent_destroy`와 Namespace `helm.sh/resource-policy:keep`로 우발적 uninstall/destroy의 연쇄 삭제를 방어한다. keep는 완전한 접근 통제나 rollback 보장이 아니다. 실패한 release record/남은 Namespace는 실제 state·Helm ownership·라벨/사용 중 객체를 확인하고 승인된 import/adoption/복구 절차로 처리한다. 기존 Namespace 무단 채택, label 강제 덮어쓰기, release-name 변경, 입력 namespace rename은 금지하고 별도 소유권 이전 변경으로 검토한다. Helm 값 변경으로 rename하는 경우 prevent_destroy만으로 막히지 않는다.
- cleanup은 앱/Sync 중지→앱·SPC·SA·외부자원 정리 확인→Namespace 내부 Secret/다른 workload 잔존 확인 후 별도 승인된 Namespace 폐기 순서다. keep로 남는 Namespace는 자동 정리됐다고 보고하지 않는다.
- **주희(Security)**: Restricted v1.36 실제 server dry-run 및 비허용 Pod 거절, 주입된 Istio sidecar/init 포함 확인. PSA는 VAP 대체가 아니다. VAP의 구체 Policy/Binding/CEL·범위·예외·failurePolicy는 현재 미확인이다. 기존 보안 문서 v12는 VAP를 조건부/P1로 기록하므로, 임의 생성/완화/이미 활성화됐다는 선언 없이 주희가 Osaka 기준을 인수한다.

## 2. Pod Identity와 Secret version 인수

| 비민감 인수 입력 | 제공/확인 주체 | 수용 조건 |
|---|---|---|
| account/region/cluster·namespace·SA·Backend role ARN/association | 서빈, foundation output | 같은 Osaka cluster. 기본 labbit/backend, trust tags/association/GitOps SA/실제 Pod SA 일치. GitOps SA create:true, Infra Backend SA 생성 없음 |
| Secret ARN·Secret CMK ARN | 서빈, prerequisites/foundation | 정확한 Osaka Secret과 별도 CMK. Backend는 Secret Get/Describe 및 ViaService/SecretARN context 조건 Decrypt만. RDS control plane/grant 권한과 별개 |
| AWSCURRENT의 비민감 VersionId·주입 시각·주입 담당/승인 기록 | 서빈+광근, 승인된 비밀 관리 경로 | 실제 version 존재와 올바른 DB endpoint/권한/TLS 계약 확인. **원문은 채팅·Git·tfvars·Evidence에 넣지 않음** |
| SPC·alias·mount·env | Infra와 희철 | labbit-db-secret-provider / db-dsn / readOnly / `/var/secrets/labbit/db-dsn` / LABBIT_DATABASE_DSN_FILE |

SPC는 `objectVersionLabel:AWSCURRENT`를 명시하며 VersionId를 pin하지 않는다. 전체 Secret 원문은 JSON이 아닌 **PostgreSQL DSN 문자열**이다. AWSCURRENT 이동/CSI 파일 rotation이 앱 연결 pool reload나 재시작을 보장하지 않으며 광근의 DSN 로딩/재시작 계약과 연결한다. version 생성·값 조회는 이번 Terraform/검증 도구가 수행하지 않는다. 향후 mount smoke는 파일 원문/credential을 출력하지 않고 승인된 SA의 파일 존재·읽기·DB 읽기 전용 접속 결과만 기록하고 비인가 SA 거부도 확인한다.

CSI/ASCP는 kube-system에서 동작한다. 앱 namespace의 NetworkPolicy와 노드/driver/ASCP/Pod Identity Agent의 실제 호출 주체를 구분한다. 앱에 추측한 link-local/Secrets Manager 허용을 일괄 추가하지 않고 실제 token/Agent/EKS Auth·STS/Secrets Manager/KMS 경로를 계층별로 확인한다.

**확인한 공식 GitOps #96 후보는 replicas0, SA create:true/name backend와 file-only CSI 값을 가진다. 실제 Argo 연결 상태는 조회하지 않았다.** 후보의 정적 SA·파일 경로 일치는 실제 Argo 연결·Secret 읽기·Pod Ready를 뜻하지 않는다.

## 3. VPC CNI 집행 설정

Osaka만 고정 addon `v1.23.2-eksbuild.8`: enableNetworkPolicy=true, env.NETWORK_POLICY_ENFORCING_MODE=standard를 명시한다. NetworkPolicy agent 예산 포함, managed node group보다 먼저 구성하는 기존 before_compute 유지. 서울/shared module 동작은 바꾸지 않았다.

**standard에는 새 Pod의 policy 설치 전 기본 허용 구간이 있다.** policy를 먼저 배치했다고 구간이 없어진다는 주장은 하지 않는다. strict로 전환하려면 CoreDNS·Gateway·컨트롤러 등 모든 필요한 endpoint 정책을 선행 설계/회귀 검증해야 하므로 이번 변경에서 전환하지 않는다. 이 구간의 보안 수용 여부는 주희와 확인하며, 승인 전 외부 업무 접근·Mutation·Worker 활성화는 HOLD다.

승인된 AWS 환경에서 확인할 것: 실제 addon/DaemonSet env·node-agent 정상, Linux/kernel/IPv4/ENI, PolicyEndpoint 생성/selector, 전체 정책 합집합, Pod 재생성 시 초기 구간, Istio CNI/sidecar·probe/health 경계, Gateway→Web/API 허용 및 Web→Backend 직접 접근 거부. `nc` 성공이나 manifest 존재만으로 집행 PASS 금지. Host networking 등의 예외도 구분한다.

**Web Service80→container8080은 PR89의 PENDING_CNI_PORT_PARITY 유지.** Backend8080→8080 및 현재 Infra Gateway Service 포트/targetPort는 일치한다. 실제 장애가 재현됐다는 뜻은 아니며, AWS 공식 Service/container port 제한에 맞는 Osaka values/VirtualService 조정은 진욱·희철·주희 검토 대상이다. Infra가 공통 Chart/서울 포트를 임의 변경하지 않았다.

## 4. RDS TCP5432 경로와 미허용 구간

코드 경로: 일반 VPC-CNI의 service Pod/노드 ENI→같은 Osaka VPC의 database subnets→private Replica:5432. 노드 SG의 기존 egress와 Replica ingress(node SG 참조, TCP5432)가 준비돼 있다. **node SG 허용은 Backend 외 같은 SG의 다른 Pod도 포괄한다.** Backend-only 제한에는 GitOps NetworkPolicy가 별도로 필요하다. 실제 ENI SG·route/NACL·DNS·Istio egress·DB 인증/TLS는 미검증이다.

foundation `delivery_handoff.security_contract.database_access`에 선언된 DB subnet CIDR들·destination SG·source node SG·protocol/port를 추가했다. `gitops_egress_approved=false`는 준비 상태이지 실행 승인 플래그가 아니다. 현재 기본 network 입력의 DB subnets는 `10.20.200.0/24`, `10.20.201.0/24`이나 실제 승인 입력/output을 사용하고 예제를 복사해 적용하지 않는다.

현재 PR89 Backend-egress는 DNS53/Istiod15012만 허용하며 **RDS5432 미허용**이다. 희철/주희는 승인된 output의 DB subnet CIDR에 TCP5432만 허용하는 별도 최소 egress 후보를 검토한다. native NetworkPolicy는 FQDN 대상을 직접 지원하지 않고 RDS IP는 바뀔 수 있으므로 현재 IP 하나를 고정하지 않는다. DB subnet 범위 허용은 단일 DB IP보다 넓고 같은 subnet의 다른 목적지도 포함하므로 RDS SG와 결합해 보안 검토한다. `0.0.0.0/0` 허용으로 해결하지 않는다. DB 재생성/다른 AZ·subnet 이동/failback 시 output·DSN·정책 범위를 함께 재검토한다.

실행 후에는 Backend의 승인 DB 읽기 연결과 비인가 Pod 거부, DNS/5432 및 TLS/SQL 권한을 구분해 검증한다. TCP 연결 성공은 Replica health/Single Writer·old Primary fencing 증거가 아니다. 이전 Writer/Worker/Provider 차단·reconciliation 완료·별도 승인 전 Mutation/Worker 재개는 계속 HOLD다.

## 로컬 검증 재현·후속

bootstrap/foundation validate 및 Mock test, bootstrap `tests/render.py`의 Namespace label/target dependency·SPC AWSCURRENT 검사, capacity script의 실제 Mock addon configuration/schema 대조로 검증한다. render의 `--gitops-root <읽기전용 checkout>`은 공식 #96의 apps/aws-osaka/backend.yaml과 environments/aws-osaka/apps/backend-values.yaml을 읽고 실제 charts/common-app을 렌더한다. Infra Backend SA0/SPC1, GitOps SA1·Pod SA/namespace/name, Namespace·SPC 중복 생성 금지와 create:true·file-only CSI를 검사한다. namespace downgrade4개 및 SA이름/create:false/파일/쓰기/replica 반례5개를 거절한다. 구 PR89 proposal 경로도 읽되 create:false 후보는 최신 합의 위반으로 실패한다. chart를 포함한 고정 commit checkout이 필요하다. GitOps checkout/원격 변경·Argo wiring을 수행하지 않는다.

후속 담당: **서빈** Namespace/PodIdentity·Secret version 인수/CNI·RDS Infra, **희철** 단일 Namespace 소유권 반영·Delivery 후보/DB egress·Activation 연결, **주희** PSA/VAP/NetworkPolicy 실집행 및 standard 초기허용 수용 검토, **진욱** Chart Recreate·Web 포트/서울 회귀, **광근** DSN/DB 권한·업무 freeze/Worker/Reconciliation. G5 승인자/실행창·비용 승인과 실 Output 인수 후에만 실환경 검증한다.

근거: [Namespace PSA](https://kubernetes.io/docs/tasks/configure-pod-container/enforce-standards-namespace-labels/), [CNI startup mode](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy-configure.html), [CNI 제약](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html), [ASCP objectVersionLabel](https://docs.aws.amazon.com/secretsmanager/latest/userguide/ascp-examples.html), [LBT59 #10940·10941](https://samsunglions.atlassian.net/browse/LBT-59), [기존 보안 Task v12](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398776). 이 문서는 실 AWS·Kubernetes admission·네트워크·Secret 검증 Evidence가 아니다.
