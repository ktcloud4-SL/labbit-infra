# Osaka Warm Standby Infra

LBT-57의 비배포 Infra/Data IaC. [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749)의 Warm Standby 확정을 적용한다. 서울 `2b49489`의 VPC/EKS 모듈을 재사용하고, DB는 신규 독립 Primary 대신 서울 RDS의 Cross-Region Read Replica로 구성한다.

## 제공 범위

- Osaka VPC/public·private·DB subnet/NAT, EKS와 node groups, Pod Identity/VPC CNI, 명시적 CoreDNS/kube-proxy; Osaka는 PVC 미사용 최소 구성이라 EBS CSI 제외(서울 기본 유지).
- PostgreSQL Replica, Osaka KMS 참조, node SG만 허용하는 DB ingress, 백업 보존·삭제 보호·최종 snapshot·prevent_destroy.
- 사전에 준비한 Osaka DSN Secret에 대한 정확한 GetSecretValue/DescribeSecret/KMS Decrypt 권한 및 cluster/namespace/SA로 제한한 Pod Identity.
- `delivery_handoff` output: EKS/VPC/DB/Secret/SA 참조. Secret 값은 조회·생성하지 않는다.

App·Worker·DNS·Promote는 이 root가 실행하지 않는다. Warm Standby Web 1/Backend 1(api,realtime)/Worker Off는 LBT-56의 Delivery 입력이며 실제 앱 배포와 업무 API 차단은 LBT-59/Backend 후속이다. 이 IaC 적용만으로 Warm Standby 서비스 경로가 완성되거나 Fencing이 제공되지는 않는다.

## 필수 입력과 남은 운영 결정

`variables.tf`의 default 없는 값은 승인된 실제 값으로 제공한다. `tests/`의 account/CIDR/ARN/size는 합성 fixture이며 운영 권장값이 아니다.

| 입력 | 결정·확인할 내용 |
| --- | --- |
| account_id, network, single_nat_gateway | 승인 계정, Osaka AZ 2개 이상, 서울/고객 네트워크와 비중첩 CIDR, NAT 비용/가용성. root는 내부 subnet 중첩/범위 이탈 검사, 외부 네트워크 중첩은 운영 확인 |
| cluster_version, whitelist_ips, kms_key_administrators, cluster_admin_role_arns | Osaka 지원 버전, 관리자 API allowlist, 같은 계정의 안정적인 KMS/EKS 관리자 역할. EKS access entry와 cluster-admin policy를 명시적으로 생성하며 bootstrap은 그 역할로 token을 발급 |
| node_group_configs | platform/gitops/service는 nonzero. 사용자 확정: 각 t3.medium 1대, platform/gitops On-Demand, service Spot, 관측0. 단일AZ 최소 용량이며 Spot 중단/플랫폼 장애와 업데이트 일시 중단을 수용한다. 공유 모듈의 서울 기본값은 유지한다. |
| source_db_identifier | ap-northeast-2 PostgreSQL, 자동 백업 활성·암호화, cross-region 복제 지원·source KMS 권한·replica quota를 확인. root는 소스 metadata만 조회 |
| replica_instance_class, replica_multi_az, replica_kms_key_arn | Osaka의 해당 engine/class 가용성·비용, 목적지 KMS key policy와 source 암호화 권한 |
| backup_retention_days, final_snapshot_identifier | 백업 1..35일, 실제 폐기 시 충돌하지 않을 유일한 최종 snapshot ID, 보존 비용/책임자 |
| backend_secret_arn, backend_secret_kms_key_arn | 실제 Replica endpoint/자격에 맞는 Osaka DSN Secret을 승인된 별도 절차로 준비. 소스 credential 일치, Secrets Manager/KMS 접근 검증 |
| backend_namespace, backend_service_account | Delivery와 확정한 namespace/SA. 기본 SA backend. GitOps가 생성하고 Infra는 같은 namespace/name의 Pod Identity 연결을 관리하며 SPC/CSI·Pod SA와 맞춰야 함 |

LBC/ALB·Istio·Argo·Secrets Store CSI/ASCP·SPC·Namespace는 별도 [bootstrap root](../bootstrap/README.md)에 구현했다. foundation이 생성한 cluster/name/endpoint/CA/VPC와 Secret/SA 참조를 인계한 뒤 실행한다. 별도 [prerequisites root](../prerequisites/README.md)가 관리자 역할·Osaka KMS·Secret metadata·ACM·WAF 생성을 준비한다. Secret 원문·DNS/기존 Hosted Zone은 소유하지 않는다. 실제 조회에서 서울 source backup=0일이 확인돼, 승인 후 `seoul/03-data`의 `source_backup_retention_days=7`로 활성화하는 opt-in을 준비했다. 기본값 0은 기존 상태를 유지한다. [사용자 결정 목록](../../../../../runbooks/operations/aws-osaka-user-decisions.md)을 따른다. PITR 대체·역복제는 별도 복구 절차이며 이 root의 자동화 범위가 아니다.

## AWS 생성 없이 실행하는 검증

Terraform 1.15.x, 네트워크를 통한 registry/module 다운로드가 필요하다. AWS credential은 필요하지 않다.

```powershell
terraform -chdir=aws/terraform/environments/osaka/warm-standby init -backend=false -input=false
terraform -chdir=aws/terraform/environments/osaka/warm-standby fmt -check -recursive
terraform -chdir=aws/terraform/environments/osaka/warm-standby validate
terraform -chdir=aws/terraform/environments/osaka/warm-standby test
```

Mock 테스트는 모두 `command=plan`이다. composition은 전체 VPC/EKS 모듈 그래프를 mock AWS provider로 계획한다. standby는 모듈 출력을 override하여 DB/IAM 및 실패 조건을 독립 검증한다. AWS API·실제 backend/state·KMS 권한·사용 가능 용량·DB 복제·CSI·앱 연결 검증과 구분한다.

## 실제 plan과 G5 이후 적용

1. 승인된 운영 입력을 Git 밖의 tfvars에 준비하고 source/HEAD를 고정한다. Secret 원문을 넣지 않는다.
2. 승인된 S3 state backend의 bucket, region, encrypt/locking 설정을 별도 backend config로 제공한다. key는 `osaka/warm-standby/terraform.tfstate`이며 서울 key를 사용하지 않는다. state 저장 리전과 자원 리전을 구분한다. 기존 자동 deploy-seoul 스크립트는 사용하지 않는다.
3. 실제 plan은 AWS 조회가 필요하다. 계정·리전·Source DB/KMS·add/change/destroy·기존 서울 영향·IAM·비용을 별도 검토한다. raw plan/state에는 민감값이 포함될 수 있어 커밋/공유하지 않는다. 이 세션에서는 실행하지 않았다.
4. G5/유료 실행 승인을 받은 뒤 검토한 plan만 적용한다. root의 의존 그래프는 network → EKS/DB → node SG ingress/Pod Identity이다. data source는 서울 DB를 읽으며 수정하지 않는다. EKS가 완성되기 전 Kubernetes/Helm provider 연결은 발생하지 않는다.
5. 필요한 platform bootstrap과 Secret/SPC 준비를 별도 완료한 뒤 LBT-59에 outputs를 인계한다. Replica read-only·복제 상태·lag/WAL·DSN·CSI·TLS·Capacity를 실측한다.
6. Fencing·accepted/inflight/UNKNOWN 작업·Single Writer 증거와 승인 전 Promote/Route53/업무 개방 금지. 실제 전환은 LBT-56/59/60 실행절차를 따른다.

## 실패와 수명주기

부분 apply/timeout 후 같은 state와 AWS 실제 자원을 조회한다. 별도 state로 재실행하거나 결과 불명 Create/Delete를 반복하지 않는다. root state와 upstream module 버전·lockfile을 보존한다.

Replica Promote는 이 코드가 자동 실행하지 않는다. Promote/PITR/역복제 후 이 root를 그대로 apply하지 말고 현재 DB 역할·replication lineage·state drift를 재검토한다. `replicate_source_db` 제거를 편의상 수정하여 계획하지 않는다. Promote 이후 DNS만 되돌리는 rollback은 금지하고 단일 Writer 상태에서 복구 방향을 판정한다.

파괴는 기본적으로 RDS prevent_destroy와 deletion_protection에 의해 차단된다. 폐기 승인은 보호 제거 자체와 별개이며, 현재 Writer/복제 대상·최종 snapshot/복구 가능성·KMS/Secret 보존·정리 책임자를 확인한 뒤 한정된 변경으로 재검토한다. 앱 유입/기수락 작업 종료 → Ingress/ALB 외부 소유 자원 종료 확인 → 필요 자원 보존/별도 DB 폐기 → Identity/EKS/network 의존성 역순으로 정리한다. 활성 DB나 공유 state/DNS/KMS는 일괄 삭제하지 않는다. NAT/EIP/ENI/EBS/snapshot/로그 잔존과 실제 비용을 확인한다.

## 2026-10-29 사용자 용량 결정

서비스 Spot 및 전용 관측 제외를 반영했다. `tests/capacity.py`는 실제 upstream aws_eks_node_group Mock plan에서 instance/capacity/desired 수와 preflight config의 일치를 검사한다. 실행: `python aws/terraform/environments/osaka/warm-standby/tests/capacity.py` (저장소 root). 모니터링 스택은 포함하지 않고 DR 실행 판정에 필요한 DB 복제 지연·노드/앱 Health 확인은 별도 절차로 유지한다. desired0 그룹 정의는 남지만 실행 노드·관측 chart는 생성하지 않는다. 이전 3대 ON_DEMAND/서비스 small 비용은 역사 기록이며 [Spot 구성·비용](../../../../../runbooks/operations/aws-osaka-spot-capacity.md)이 현재 기준이다.

최신 선택: platform1 OD/gitops1 OD/service1 Spot, 모두 t3.medium, AL2023 kubelet maxPods17. 클러스터 네트워크 2 AZ / 실제 Node Group은 첫 private subnet(AZ-a) 한 곳에 배치. [계산·재현·제한](../capacity/README.md). 이전 예시 수량보다 preflight/deployment.example.json이 우선한다.
