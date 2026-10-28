# Seoul EBS CSI Controller 배치 — 사전 검증

검증일: 2026-10-26 KST. 관련 작업: LBT-55.

**설정·전체 plan 검증 PASS / 실제 적용·Pod 이동은 미수행.**

## 기준과 범위

- Infra main `4600b1046429aee2c5bd2e58090b1f6a0d7146d9`에 대한 배치 후속 변경.
- 별도 작업 디렉터리, Terraform 1.15.0, 기존 Seoul 02-cluster backend/default workspace.
- 승인된 profile/전용 kubeconfig 사용. 기존 EKS 허용 CIDR을 읽어 그대로 전달.
- 임시 인증정보는 메모리와 실행 프로세스 환경에만 전달. 키·Secret/state/plan 원문은 Git에 저장하지 않음.
- 별도 디렉터리의 lock에는 기존 검증에서 확보한 Darwin provider hash만 사용.
  저장소 provider 버전/lock 파일은 변경하지 않음.

## 검증 결과

| 항목 | 결과 |
| --- | --- |
| 오프라인 unittest | 19개 모두 PASS. 기존 Istio/KMS/Namespace 검사 포함 |
| 현재 add-on | `v1.67.2-eksbuild.1`, ACTIVE, health issue 없음, custom configuration 없음 |
| AWS add-on JSON schema | 현재 버전 `DescribeAddonConfiguration` 결과에 입력 JSON 검증 PASS |
| Terraform init / validate | PASS |
| 전체 plan | exit 2, **0 add / 1 update / 0 destroy**, drift 없음 |
| 변경 대상 | `module.eks_cluster.module.eks.aws_eks_addon.this["aws-ebs-csi-driver"]` |
| 변경 필드 | `configuration_values`만 변경. add-on 버전 유지 |
| 설정 내용 | Controller 2개, Platform/Linux selector, 서로 다른 hostname 필수 배치 |
| 변경 제외 | 노드 수/사양, IAM/Pod Identity/KMS, 다른 add-on, Istio/Argo/App, CSI Node 설정 |
| 실제 적용 | 미수행. 공용 EKS 변경 리뷰와 main 반영 후 적용 |

기존 세 HCL 파일은 main 원본과 작업본 모두 전체 `terraform fmt -check`가 실패한다.
이 PR에서 무관한 기존 파일 전체 서식 변경은 하지 않았다. `git diff --check`는 PASS다.

## 실제 배치 및 용량 관찰

Controller 2개 중 하나는 Observability, 하나는 Platform에 있다.
Deployment selector는 Linux만 지정돼 역할별 고정이 없다.
Controller 한 Pod의 요청량은 **232Mi / 60m**, PDB `maxUnavailable=1`이다.

Platform 두 노드는 모두 Ready이며 서로 다른 AZ에 있다. Controller를 하나씩 배치하고
향후 전 노드 node-exporter(64Mi/20m, Pod 1개)를 추가했을 때 선언 requests 기준:

| 노드 | Pod / 한도 | Memory request / allocatable | CPU request / allocatable |
| --- | --- | --- | --- |
| Platform A | 11/11 | 2,788Mi / 약 3,294Mi | 980m / 1,930m |
| Platform C | 11/11 | 868Mi / 약 3,294Mi | 580m / 1,930m |

이는 steady state의 요청량 계산이며 실제 부하 시험이 아니다. Node-exporter 배포 전에는
각 노드에 1개 슬롯이 남는 계산이지만, 배포 후에는 여유가 없다. 초기 Controller rollout의
새 Pod는 anti-affinity로 기존 Controller와 같은 노드를 사용하지 않으므로 업데이트 중
일시적으로 Ready 1개일 수 있다. PDB를 Deployment rollout의 무중단 보장으로 취급하지 않는다.

Observability에서 Controller가 빠지면 요청량 232Mi와 슬롯 1개가 줄어들 수 있다.
이는 실제 이동 후 재조회해야 하며, 전체 관측 스택의 최종 수용량이나 안정성을 입증하지 않는다.
다른 시스템 Pod 재배치, Operator/sidecar requests, Hook, rollout 및 실부하 증가를 별도로 검토한다.

## 보존 및 미검증

- 모든 AWS/Kubernetes 리소스 유지. 노드 교체·drain/Pod 삭제·Secret 조회·Argo Sync 없음.
- 실제 두 Controller의 Platform 배치, add-on update 성공, CSI Node template 불변은 아직 미검증.
- 관측 스택 재배포, PVC 새 생성, EBS mount 동작 시험, 수집/저장, HA/DR/Gate 판정 미수행.
- saved plan/로그는 로컬 private 작업 디렉터리에만 보관하며 공유 파일에 내부 식별자·서명 URL 미포함.

적용/복구 절차: [Seoul EBS CSI Controller 배치](../operations/aws-seoul-ebs-controller-placement.md).
