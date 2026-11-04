# LBT-57 Draft 전체 변경 파일 검토표

Base `2b494893bb13fe75f10442868e039739e15648bb`. hash는 source-manifest 참조. evidence 중 과거 실행은 날짜별 역사 기록이며 최신 소스 PASS로 확대하지 않는다.

| 파일 | 목적·영향 경계 |
|---|---|
| `.gitignore` | 운영 순서·담당 인수·비용/미검증 문서 또는 로컬 산출물 제외 |
| `aws/terraform/environments/osaka/bootstrap/.terraform.lock.hcl` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/README.md` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/charts.lock.json` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/charts/alb-entry/Chart.yaml` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/charts/alb-entry/templates/ingress.yaml` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/charts/alb-entry/values.yaml` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/charts/backend-contract/Chart.yaml` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/charts/backend-contract/templates/contract.yaml` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/charts/backend-contract/values.yaml` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/iam.tf` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/main.tf` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/outputs.tf` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/policies/alb-v2.8.1.json` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/routing.tf` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/tests/bootstrap.tftest.hcl` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/tests/render.py` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/variables.tf` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/bootstrap/versions.tf` | EKS 생성 후 controller/Istio/Argo/CSI; no app sync/DNS |
| `aws/terraform/environments/osaka/capacity/README.md` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/addons.json` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/coredns-schema.json` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/eks-pod-identity-agent-schema.json` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/kube-proxy-schema.json` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/upstream/charts/common-app/Chart.yaml` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/upstream/charts/common-app/templates/_helpers.tpl` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/upstream/charts/common-app/templates/deployment.yaml` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/upstream/charts/common-app/values.yaml` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/upstream/source.json` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/vpc-cni-schema.json` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/worker-active-overrides.json` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/capacity/workloads.json` | 용량 계약·fixture provenance·Worker 역할, 실제 앱 배포 아님 |
| `aws/terraform/environments/osaka/preflight/README.md` | 운영 입력 schema·합성 예시·배포승인 false |
| `aws/terraform/environments/osaka/preflight/deployment.example.json` | 운영 입력 schema·합성 예시·배포승인 false |
| `aws/terraform/environments/osaka/prerequisites/.terraform.lock.hcl` | 분리state 선행 역할/KMS/Secretmetadata/ACM/WAF; no raw secret |
| `aws/terraform/environments/osaka/prerequisites/README.md` | 분리state 선행 역할/KMS/Secretmetadata/ACM/WAF; no raw secret |
| `aws/terraform/environments/osaka/prerequisites/main.tf` | 분리state 선행 역할/KMS/Secretmetadata/ACM/WAF; no raw secret |
| `aws/terraform/environments/osaka/prerequisites/tests/prerequisites.tftest.hcl` | 분리state 선행 역할/KMS/Secretmetadata/ACM/WAF; no raw secret |
| `aws/terraform/environments/osaka/warm-standby/.terraform.lock.hcl` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/osaka/warm-standby/README.md` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/osaka/warm-standby/main.tf` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/osaka/warm-standby/network-validation.tf` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/osaka/warm-standby/outputs.tf` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/osaka/warm-standby/tests/capacity.py` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/osaka/warm-standby/tests/composition.tftest.hcl` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/osaka/warm-standby/tests/standby.tftest.hcl` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/osaka/warm-standby/variables.tf` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/osaka/warm-standby/versions.tf` | VPC/EKS/Replica/Identity/outputs·생성정리 경계 및 Mock |
| `aws/terraform/environments/seoul/03-data/dr-prerequisites.tf` | Source backup opt-in; 기본값0 유지/운영7일 입력·보존 별도 |
| `aws/terraform/environments/seoul/03-data/main.tf` | Source backup opt-in; 기본값0 유지/운영7일 입력·보존 별도 |
| `aws/terraform/modules/eks/main.tf` | 공유 Infra consumer/서울 기본값·state 주소·IAM 검토, compatibility Mock |
| `aws/terraform/modules/eks/outputs.tf` | 공유 Infra consumer/서울 기본값·state 주소·IAM 검토, compatibility Mock |
| `aws/terraform/modules/eks/variables.tf` | 공유 Infra consumer/서울 기본값·state 주소·IAM 검토, compatibility Mock |
| `aws/terraform/modules/rds/main.tf` | 공유 Infra consumer/서울 기본값·state 주소·IAM 검토, compatibility Mock |
| `aws/terraform/modules/rds/variables.tf` | 공유 Infra consumer/서울 기본값·state 주소·IAM 검토, compatibility Mock |
| `aws/terraform/modules/vpc/main.tf` | 공유 Infra consumer/서울 기본값·state 주소·IAM 검토, compatibility Mock |
| `aws/terraform/modules/vpc/variables.tf` | 공유 Infra consumer/서울 기본값·state 주소·IAM 검토, compatibility Mock |
| `runbooks/README.md` | 운영 순서·담당 인수·비용/미검증 문서 또는 로컬 산출물 제외 |
| `runbooks/evidence/2026-10-29-LBT-57-bootstrap-audit.md` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-bootstrap-mock-tests.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-bootstrap-render.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-bootstrap-validate.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-cost-subtotal.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-final-capacity-active.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-final-capacity-standby.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-final-draft-audit.md` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-final-render.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-final-test-results.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-final-unit.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-mock-tests.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-pre-g5-audit.md` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-prelaunch-audit.md` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-prelaunch-blockers.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-prelaunch-preparation-tests.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-prelaunch-render.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-prelaunch-tests.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-prelaunch-validation.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-readonly-inventory.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-shared-compat.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-source-manifest.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-spot-audit.md` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-spot-capacity-tests.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-spot-cost.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-spot-unit-tests.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-spot-validate.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-audit.md` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-capacity.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-capacity.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-cost.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-foundation.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-instance.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-prerequisites.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-render.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-unit.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-three-node-validate.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-validate.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-worker-active-capacity.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-worker-code-audit.md` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/2026-10-29-LBT-57-worker-standby-capacity.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/worker-local-20261029/README.md` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/worker-local-20261029/active-backend-profile.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/worker-local-20261029/manifest.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/worker-local-20261029/measure.py` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/worker-local-20261029/osaka_resource_local_test.go` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/worker-local-20261029/worker-code-login32.json` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/evidence/worker-local-20261029/worker-code-login32.log` | 검증 원본·감사·재현성; 제품 runtime 무영향 |
| `runbooks/operations/aws-osaka-pre-g5.md` | 운영 순서·담당 인수·비용/미검증 문서 또는 로컬 산출물 제외 |
| `runbooks/operations/aws-osaka-spot-capacity.md` | 운영 순서·담당 인수·비용/미검증 문서 또는 로컬 산출물 제외 |
| `runbooks/operations/aws-osaka-user-decisions.md` | 운영 순서·담당 인수·비용/미검증 문서 또는 로컬 산출물 제외 |
| `scripts/osaka_capacity.py` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
| `scripts/osaka_cost.py` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
| `scripts/osaka_prepare.py` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
| `scripts/requirements-capacity.txt` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
| `scripts/tests/test_osaka_capacity.py` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
| `scripts/tests/test_osaka_cost.py` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
| `scripts/tests/test_osaka_prepare.py` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
| `tests/eks-compatibility/.terraform.lock.hcl` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
| `tests/eks-compatibility/defaults.tftest.hcl` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
| `tests/eks-compatibility/main.tf` | 메타데이터 인계/용량·비용 검증 및 실패·호환 회귀 |
