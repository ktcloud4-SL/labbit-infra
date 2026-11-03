# Osaka Warm Standby bootstrap (LBT-57, G5 전 비배포 준비)

진희님 서울 `02-cluster/helm.tf`, `alb.tf`, `secrets.tf`와 서울 runbook을 base `2b494893bb13fe75f10442868e039739e15648bb`에서 대조했다. [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749)의 **Warm Standby 확정**을 따른다. foundation과 별도 root/state이며, foundation의 실제 EKS 생성과 접근 가능 확인 후에만 실행한다. 이번 작업에서는 실제 AWS/Kubernetes API plan/apply/install을 실행하지 않는다.

## 준비한 범위

- 서울 ALB Controller chart 1.8.1/controller v2.8.1을 기준으로 한다. Argo CD는 기존 7.7.0의 알려진 credential 노출 취약점 때문에 chart **10.11.6 / app v3.5.6**, Istio는 **1.30.7**로 수정했다. [Argo advisory](https://github.com/argoproj/argo-cd/security/advisories/GHSA-786q-9hcg-v9ff), [Istio advisory](https://istio.io/latest/news/security/istio-security-2026-008/)를 대조했다. 전체 이미지 취약점 검사나 실제 EKS 호환성 검증을 대신하지 않는다.
- ALB Controller Pod Identity: cluster ARN/namespace/SA 제한 trust. [공식 v2.8.1 IAM policy](https://raw.githubusercontent.com/kubernetes-sigs/aws-load-balancer-controller/v2.8.1/docs/install/iam_policy.json)를 원본 보존하고, tag-presence 조건이 있던 변경 권한에 Osaka cluster tag 일치 조건을 추가한다. 공식 정책의 wildcard 조회 및 일부 비태그 변경 권한은 남아 있어 IAM Owner 검토가 필요하다. IAM 권한이 실제 허용되는지는 Mock으로 확인하지 못한다.
- Secrets Store CSI 1.6.1 + ASCP 3.1.4 고정. ASCP 의존 CSI 설치는 끄고, 드라이버에 Pod Identity audience를 지정한다. node-wide DaemonSet을 platform 노드에만 제한하지 않는다. CRD hook Job과 주요 컨테이너에 메모리 예산을 지정한다. [공식 설치·Pod Identity 지침](https://github.com/aws/secrets-store-csi-driver-provider-aws#installation)을 따른다.
- Argo는 전용 `gitops` 1대, istiod/gateway/ALB controller는 `platform` 1대에 배치한다. foundation은 gitops/service/platform nonzero를 강제한다. ALB controller는 replica1, Argo Deployment는 Recreate, Istio는 maxSurge0으로 최소 DR 용량을 유지한다. 업데이트 중 일부 기능 중단을 허용하며 무중단/HA를 보장하지 않는다.
- Backend Namespace와 file-only `labbit-db-secret-provider` SPC는 Infra가 생성한다. **Backend SA는 GitOps가 create:true로 생성**하고 foundation은 같은 namespace/name의 Backend IAM/Pod Identity association을 관리한다. bootstrap은 Backend SA·association을 중복 생성하지 않는다. Secret ARN만 참조하고 DSN/SSH key/GHCR token 값은 Terraform에서 조회하지 않는다.
- 기본 `alb_entry=null`: Controller와 ClusterIP gateway만 준비한다. `alb_entry`를 명시하면 TLS443 ALB → Istio Service80/IP target, health15021 `/healthz/ready` Ingress를 구성한다. 별도 승인한 Osaka ACM/WAF/서브넷을 사용하고 공유 Ingress group, DNS/ACM validation record는 만들지 않는다.
- Argo는 ClusterIP/TLS, ingress·Root Application·repo credential·app auto-sync 설정 없음. 운영자는 승인된 접근 경로에서 port-forward 등으로 접근한다. 초기 admin credential/회전은 운영 절차에서 처리하고 기록에 원문을 남기지 않는다.

이 단계는 앱/Worker/Fencing·업무 API 차단·실제 서비스 Health를 제공하지 않는다. Istio Gateway/VirtualService의 앱별 host/route, Backend `LABBIT_DATABASE_DSN_FILE`, CSI volume mount, Web/Backend 평시 replica=1 및 Worker Off는 LBT-59가 연결해야 한다. Infra의 별도 `app_namespace` release가 Restricted v1.36·`istio-injection=enabled` 라벨을 가진 Namespace를 먼저 생성하고, backend_contract는 `create_namespace=false`로 뒤따른다. GitOps Namespace 후보는 중복 적용/prune하지 않는다. Delivery의 명시적 Pod injection annotation도 유지하고 실제 주입/admission은 별도 검증한다. Backend SA는 GitOps가 소유하므로 앱 chart의 SA create=true를 사용하고, Infra handoff와 같은 namespace/name을 지정한다. GitOps는 Namespace·SPC를 생성하지 않는다. [Namespace/Secret/CNI/RDS 4개 인수 계약](../../../../../runbooks/operations/aws-osaka-delivery-infra-readiness.md)을 따른다.

## 필요한 운영 입력

테스트 값은 합성 fixture다. 조회한 실제 metadata와 승인 전 운영 제안은 [사용자 결정 목록](../../../../../runbooks/operations/aws-osaka-user-decisions.md)에 구분했다. `bootstrap_role_arn`은 foundation의 EKS access entry에 등록한 안정적인 IAM role과 같아야 한다. token exec는 `--role-arn`으로 그 역할을 명시한다. 실제 Secret 값은 tfvars에도 넣지 않는다.

| 입력·확인 항목 | 출처·책임 경계 | 수용 조건 / 미확정이면 막히는 단계 |
| --- | --- | --- |
| account_id, cluster_name/endpoint/CA, vpc_id | Infra: foundation `delivery_handoff` | 같은 Osaka cluster의 참조를 전달. account는 foundation 입력과 동일. 실제 EKS 존재·API 도달·CA/이름/VPC 일치 확인 후 bootstrap plan |
| backend_namespace, backend_service_account, backend_secret_arn | Infra/Data + Delivery: foundation 입력·output | **세 값이 foundation Pod Identity 및 Secret 권한과 정확히 동일**. 기본 labbit/backend. 다른 값이면 접근 실패. 이 root는 이전 state를 읽지 않으므로 교차 state 일치는 운영 확인 |
| 실행 AWS profile/역할, S3 backend bucket/region/lock/encryption, EKS access entry/RBAC, API allowlist | Infra/IAM | approved account의 EKS token·IAM/Pod Identity 권한·Helm cluster-admin 상당 RBAC. provider token은 `--region ap-northeast-3` 명시. AWS CLI 인증 source를 provider와 동일하게 유지. state는 `osaka/bootstrap/terraform.tfstate`, foundation·서울 key 재사용 금지 |
| platform capacity, EKS 버전, addon 버전, egress | Infra/Delivery | 실제 지원 버전·chart 취약점 검토, Argo/Istio/controller requests/limits·Pod slots·surge·daemonsets·ASCP 및 Pod Identity Agent 확인. ECR/GHCR/chart repo/Secrets Manager/EKS Auth/STS 통신 또는 필요한 endpoint. EBS CSI와 Secrets Store CSI는 별개 |
| alb_entry.hostname·scheme·subnet_ids | Infra/Delivery/DNS | 같은 VPC, 서로 다른 >=2 AZ, internet-facing이면 public subnet/IGW. 최종 제품 FQDN과 DR 시험 호스트를 구분. 이 단계의 Ingress는 DNS를 변경하지 않음 |
| alb_entry.certificate_arn·waf_arn | Infra/Security | 같은 계정·Osaka의 **ISSUED** ACM, 해당 hostname SAN 일치·만료 확인. Osaka REGIONAL WAF의 rule/비용/association 권한 승인. DNS validation 완료는 외부 소유 절차. 서울 인증서/WAF 재사용 불가 |
| GitOps repo URL/revision/path, known_hosts, deploy credential 전달 경로 | Delivery/보안 | Argo repo 접근 key와 GHCR pull Secret을 승인된 out-of-band 방법으로 주입·회전. Terraform state에 원문 전달 금지. backend ns의 기존 imagePullSecrets 이름을 앱 chart에 전달. 승인 전 Root Application/auto-sync 금지 |
| DSN Secret 형식·rotation/재시작·접근 역할 | Data/Backend | SPC는 전체 Secret을 `db-dsn` 파일로 mount하므로 **원문 DSN 문자열** 필요(JSON이면 별도 jmesPath 계약 필요). 앱 파일읽기·rotation 처리, read-only replica 연결/fencing 확인. Secret 변경만으로 앱 재시작이 보장되지 않음 |
| G4/G5, 실행 승인/시험창/비용 상한/중단·cleanup 담당 | Infra/Delivery/운영 | 실제 apply와 유료 LB/node/DB 유지는 별도 승인 이후. Warm Standby 전략 재선택 항목이 아님 |

## 로컬 재현 (실제 AWS 적용 없음)

Terraform 1.15.8, Helm 3.18.6, Python 3 + PyYAML 6.0.3 기준. `terraform`, `helm`이 PATH에 있어야 하며 chart 다운로드 HTTPS는 필요하다. Helm 버전의 Windows zip은 get.helm.sh 공식 SHA256과 대조했다. provider는 lockfile로 고정한다.

```powershell
terraform init -backend=false -input=false
terraform fmt -check -recursive
terraform validate
terraform test
python tests/render.py --helm helm
# 공식 GitOps checkout도 읽기 전용으로 함께 검증:
python tests/render.py --helm helm --gitops-root <gitops-checkout>
```

모든 Terraform test는 `command=plan`, AWS/Helm provider Mock이다. render.py는 그 **실제 Mock plan의 values**로 upstream 8개 chart와 로컬 3개 chart를 `helm lint --strict`/`helm template --include-crds`한다. 합성 Kubernetes 1.36 렌더이며 운영 버전의 실제 API 호환성·admission·스케줄링 검증은 아니다. `charts.lock.json`은 QA 다운로드의 upstream tgz SHA256이며 변경되면 실패한다. **helm_release apply가 이 digest를 강제하는 것은 아니므로**, 실제 적용 직전에 같은 검증을 다시 수행하고 원격 artifact가 변경됐다면 중단·검토한다. 최초 원본 검토/승인된 의존성 변경 때만 `--record-lock`으로 갱신한다. 일반 검증에서는 사용하지 않는다. `--gitops-root`는 공식 Osaka Application의 charts/common-app·단일 values 파일을 확인하고 실제 common-app을 렌더한다. Infra Backend SA 0개, GitOps SA 1개와 Pod SA/namespace/name 일치, Infra SPC·Namespace 단일 소유를 검사한다. 숨은 Helm override·GitOps Namespace 생성 옵션은 별도 검토 없이 통과하지 않는다. 구 PR89 후보도 로드할 수 있지만 create:false라면 명확하게 실패하며 과거 계약으로 자동 통과하지 않는다. 실제 Argo repo 접근/revision 선택·Sync·Pod Identity 인증·Secret 읽기를 증명하지 않는다. chart 내부 Secret은 webhook/Argo의 chart-generated material일 수 있으므로 렌더 전체를 Evidence에 저장하지 않고 요약만 기록한다.

## G5 후 생성·실패·정리 순서

1. foundation apply 및 실제 상태 확인 → Pod Identity Agent·노드·API 접근·권한·입력 인계 확인. CA/name/VPC/Secret 참조를 검증한다. foundation과 bootstrap을 같은 apply로 합치지 않는다.
2. 별도 backend init와 **실제 plan**을 검토한 후 승인된 bootstrap apply. IAM policy→ALB association 뒤 controllers를 설치한다. base→CNI→istiod→gateway 순서, CSI/ASCP 설치 뒤 SPC 순서가 Terraform dependency로 고정된다.
3. 입력을 모두 확인한 경우만 optional ALB Ingress를 활성화한다. ALB 생성은 Helm의 Ingress 생성 성공과 별개다. target health/TLS/WAF/도달/방화벽을 직접 검사한다. Route53 전환은 이 root 밖에서 승인·수행한다.
4. Delivery credential/known_hosts/imagePullSecret 및 앱별 Gateway/VirtualService/마운트/injection을 연결한다. 읽기 전용/Worker Off/Mutation 차단을 검증하기 전 서비스 정상이나 DR 완료로 판정하지 않는다. 실제 CSI smoke는 내용·password를 출력하지 않고 파일 존재/읽기 성공만 검사한다.
5. Helm atomic/timeout은 해당 release 실패 복구 보조이며 CRD·namespace·다른 release·AWS 외부 자원의 전체 rollback이 아니다. timeout/결과 불명 시 Helm release/Pod/events/Terraform state/ALB 실제 상태를 대조하고 blind uninstall/import/reapply하지 않는다. CRD는 rollback/uninstall 후 남을 수 있다. 재실행은 같은 state/release name을 사용한다.
6. 정리는 앱 유입/작업 중지 → optional Ingress 제거 및 **실제 ALB/target/SG 정리 완료 확인** → bootstrap releases/IAM → foundation 순서. Controller를 먼저 없애면 finalizer와 ALB가 남을 수 있어, 일반 `terraform destroy` 한 번으로 정리됐다고 판정하지 않는다. namespace/CRD 잔존 및 DB/snapshot/KMS/Secret 보호·비용을 별도 확인한다. Argo가 다른 workload를 관리한 뒤라면 해당 Application의 cascade 정책도 먼저 확인한다.

이 준비는 G5 전 제안 코드 범위이며 LBT-57 전체 완료 또는 G5 통과 판정이 아니다. [bootstrap audit](../../../../../runbooks/evidence/2026-10-29-LBT-57-bootstrap-audit.md)에서 Mock/로컬/실환경 공백을 구분한다.

사용자 선택: Argo는 전용 gitops 노드로 분리하고 Osaka 전용 관측 노드/관측 스택은 배포하지 않는다. [현재 구성·비용](../../../../../runbooks/operations/aws-osaka-spot-capacity.md)을 따른다. 이 root에 관측 release는 없다. 기본 상태/replication lag/target health의 DR 판정 확인과 전용 관측 스택 배포는 구분한다.

최신 3대 용량/검증/재현/한계는 [capacity README](../capacity/README.md)를 따른다. `delivery_handoff.capacity_contract.workloads`는 외부 GitOps 담당자에게 전달할 값이며 Draft sentinel을 자동 변경하거나 Sync하지 않는다.

2026-11-03 최신 SA 소유권 기준의 재검증·원격 반영 범위와 한계는 [렌더 검사 반영 Audit](../../../../../runbooks/evidence/2026-11-03-LBT-57-sa-render-publish-audit.md)을 따른다.
