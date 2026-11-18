# AWS Seoul workload placement — LBT-55 review follow-up

## 코드상 범위

| 대상 | 선택 역할 | 관리 위치 |
| --- | --- | --- |
| Istiod / Istio Ingress Gateway | `platform` | Seoul `02-cluster/helm.tf` + `helm-values/platform-placement.yaml` |
| EBS CSI Controller | `platform`, 2개를 서로 다른 노드에 배치 | Seoul `02-cluster/addon-values/ebs-csi-controller.json` + EKS add-on 입력 |
| Backend / Web | `service` | GitOps `common-app`와 AWS 앱 values의 별도 변경 |
| Argo CD | 기존 GitOps 노드 배치 유지 | 이 변경에서 수정하지 않음 |
| 관측 스택 | 기존 `observability` selector 유지 | 이 변경에서 배포하지 않음 |

노드그룹 라벨만으로 Pod 목적지는 정해지지 않으므로 Istio 두 Deployment에
`nodeSelector`를 전달한다. 공식 istiod/gateway 1.30.6 차트의 root-level
`nodeSelector`를 사용하며 버전·replica·CNI·TLS·routing은 변경하지 않는다.
이 selector는 node reservation이나 장애 격리/HA 보장이 아니다.

CoreDNS, ALB controller, Argo CD, node-wide DaemonSet,
taint/toleration 및 노드 수·사양·maxPods 변경은 범위 밖이다.
특히 CNI·Pod Identity·CSI node 등 DaemonSet을 Platform에만 제한하지 않는다.
EBS CSI Controller의 후속 변경·검증·복구 경계는
[별도 실행 절차](aws-seoul-ebs-controller-placement.md)를 따른다.
다른 공유 controller의 역할별 고정은 별도 capacity 검토 후 진행한다.

## 노드그룹 인스턴스 타입과 Pod 한도

EKS 관리형 노드그룹은 사용자 지정 AMI가 없으면 `maxPods`를 노드 user data에 직접 넣는다.
한 노드그룹에 인스턴스 타입이 여러 개면 **가장 작은 타입의 값이 모든 노드에 적용**된다
([AWS 문서](https://docs.aws.amazon.com/eks/latest/userguide/create-managed-node-group.html)).

2026-11-18 조회 기준 Seoul 노드그룹은 아래와 같았다.

| 노드그룹 | 타입 목록 | 실제 노드 | launch template의 maxPods |
| --- | --- | --- | --- |
| platform | t3.medium, t3.small | t3.medium 2대 | 11 |
| observability | t3.medium | t3.medium 1대 | 17 |
| gitops | t3.medium | t3.medium 1대 | 17 |
| service | t3.small | t3.small 2대 | 11 |

그래서 `modules/eks`의 `node_instance_types` 기본값은 그룹마다 타입을 하나만 둔다.
타입을 추가할 때는 그 그룹의 Pod 한도가 가장 작은 타입 기준으로 내려간다는 점을 먼저 계산한다.

## 배포 전 중단 조건과 순서

1. Infra 담당자가 Terraform 변경 범위를 리뷰한다. 이 PR 작성 시점에는
   Terraform plan/apply, Helm upgrade, Argo sync, Pod delete/drain을 실행하지 않는다.
2. 실제 Platform/Service 노드의 Ready, role labels, 할당 가능한 CPU/Memory와
   requests, Pod slots를 확인한다. t3.medium도 maxPods는 설정에 따라 다를 수 있으므로
   인스턴스 이름으로 Pod 한도를 추정하지 않는다.
3. CoreDNS/CSI/Argo 등 현재 공유 Pod와 전 노드 node-exporter 추가분, 두 차트의
   실제 replicas/HPA/rollout surge·sidecar까지 합산한다. Platform 각 노드에 여유가
   없거나 관측성 추가분을 수용할 수 없으면 반영을 중단하고 담당자와 용량 조정한다.
4. GitOps 앱 배치는 별도 PR로 리뷰한다. 자동 sync 여부와 참조 revision에 따라
   merge만으로 앱 rollout이 발생할 수 있으므로 적용 순서·시간을 사전 조율한다.
   Service로 앱을 옮겨 여유를 확보할 필요가 있으면 승인된 GitOps 반영 후 확인한다.
5. Infra 담당자가 정상 작업 경로에서 state lock을 유지한 plan을 확인하고, 승인된
   변경에만 apply한다. 다른 EKS/IAM/네트워크 변경이 plan에 섞이면 중단한다.
6. Istiod/Gateway가 Platform에 배치되고 Ready인지, ALB target health 및
   HTTPS/API/WSS 신규 연결이 정상인지 확인한다. 기존 장기 연결은 이동되지 않으며
   Gateway rollout에서 재연결이 발생할 수 있다. 실행 증거 없이는 완료로 처리하지 않는다.
7. 관측 스택은 별도 승인 후 반영한다. 이 PR로 gp3/Secret/관측성 배포가 완료되지 않는다.

Hard selector는 역할 노드가 없거나 가득 차면 Pending을 유발한다. 변경 목적은
기존 선언의 누락 보완이며, 현재 노드 용량이 충분함이나 무중단을 입증하는 것이 아니다.

## 오프라인 검증

별도 Python 가상환경에서 `tests/requirements-scheduling.txt` 설치.
공식 Istio Helm 저장소에서 각 1.30.6 차트를 작업용 디렉터리에 내려받은 후 실행:

```bash
helm pull istiod --repo https://istio-release.storage.googleapis.com/charts --version 1.30.6 --untar --untardir /tmp/labbit-istio-charts
helm pull gateway --repo https://istio-release.storage.googleapis.com/charts --version 1.30.6 --untar --untardir /tmp/labbit-istio-charts
LABBIT_ISTIO_CHART_DIR=/tmp/labbit-istio-charts python -m unittest discover -s tests -p 'test_aws_workload_placement.py' -v
```

테스트는 HCL 연결·노드 라벨·고정 차트 버전·Helm lint/render 및 selector 외
manifest 보존을 확인한다. 클러스터 접속이나 Terraform state 변경은 하지 않는다.

2026-10-26 로컬 검증: 위 unittest 4개와 변경 `helm.tf`의 `terraform fmt -check` 통과.
로컬 Terraform 1.14.8은 저장소의 `~> 1.15.0` 조건을 충족하지 않아 전체
`init/validate/plan`은 미수행. Provider schema·state diff·runtime 배치는 미검증이며,
담당자의 호환 버전 검증 및 승인 전 실제 적용하지 않는다.

## 복구

승인된 이전 values/코드로 Terraform Helm release를 복구한다. selector 제거 역시
rollout이며 원래 노드로 돌아감을 보장하지 않는다. 임의 Pod 삭제나 전체 노드 drain은 하지 않는다.
