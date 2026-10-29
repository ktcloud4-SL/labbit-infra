# LBT-57 · 최소 Warm Standby 3노드 감사

2026-10-29. repo `labbit-infra-lbt57`, branch `feat/LBT-57-osaka-pre-g5`, base=HEAD `2b494893bb13fe75f10442868e039739e15648bb`, 전체 변경은 미커밋이다. 사용자 요청은 platform1/gitops1/service1, Pod한도·메모리 검증과 비용 재계산이며 **AWS 미적용**이다. `PRE_MERGE_AUDIT.md`와 CONTRIBUTING을 읽고 구현과 분리된 reviewer를 사용했다. push/PR/merge/외부 메시지 없음.

## 요구사항과 전체 범위

SSOT는 [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749)의 Warm Standby 확정, [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57), [LBT-56](https://samsunglions.atlassian.net/browse/LBT-56), [152·153 인계 v28](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435)와 이후 사용자의 직접 선택이다. 해당 원문은 같은 세션의 앞선 조사에서 읽었다. 이번 수량/역할은 직접 사용자 지시가 과거 platform2/gitops0 제안을 대체한다. 외부 Jira/Confluence를 수정하지 않았다.

전체 tracked/unstaged/untracked 목록·해시는 source-manifest에 고정한다. 기존 foundation/bootstrap/prerequisites/preflight·공유 EKS/VPC/RDS/서울 데이터·preparation·cost·테스트·문서 전체 변경을 감사 대상으로 삼았다. 이전 변경 배경은 prelaunch/spot audit, 이번 증분은 아래 표를 따른다. `.terraform/.local`은 ignored module/provider cache 및 합성 Mock 산출물이며 배포 상태가 아니다. 재현 명령은 capacity README에 있다. source manifest는 자기 자신을 해시하지 않는다.

| 요구사항 | 구현 | 검증·근거 | 남은 공백 |
| --- | --- | --- | --- |
| platform1/gitops1/service1·모두medium·serviceSpot | preflight example, warm-standby main/tests, shared EKS opt-in | 실제 Mock aws_eks_node_group resources를 osaka_capacity.py가 검사 | 실제 Spot 확보·노드 join 없음 |
| network2AZ/compute1AZ | foundation compute_subnet_ids=first private subnet | Mock group subnet_ids 길이1, AZ 비용 metadata 일치 검사 | 실제 subnet/API plan 없음 |
| maxPods17 | shared EKS AL2023 cloudinit_pre_nodeadm NodeConfig | 실제 Mock launch template MIME decode, 잘못된 user-data 반례 거절, EC2 metadata 3ENI/6IPv4 | 실제 kubelet/IP/allocatable 미측정 |
| Argo 전용gitops, platform 최소화 | bootstrap main requests/limits·replicas·strategy | pinned8 upstream chart checksum, 10 release lint/render, actual Deployments11/13/8 계산 | OOM·부하·종료중 Pod overlap 미측정 |
| 기본 네트워크·DNS 자원 명시 | capacity/addons.json + AWS schema | 지원 addon version 조회, configuration JSON schema 검사, 실제 Mock addon config 대조 | actual addon manifest/admission 미검증 |
| PVC 없는 최소 DR·SecretCSI 유지 | Osaka enable_ebs_csi=false; shared defaulttrue | EBS addon/role 없음 검사, PVC 반례 거절, existing-caller compatibility Mock | 실제 기존 state migration plan 없음 |
| Web1/Backend1·Worker off | capacity/workloads.json(api,realtime 인계값), output capacity_contract | upstream GitOps common-app8f53ed9 Deployment-only fixture 렌더 + sidecar annotation 예산 | 외부 Delivery sentinel/replicas는 미수정, 실제 Worker off/injection/업무 제한·기능은 미검증 |
| 비용 | scripts/osaka_cost.py + selected AZ binding | Pricing/Spot read-only 조회, mismatch·단가누락·잘못된 모델 unit | 부분 소계이며 전체 청구액 아님 |

HTTP/WSS/DB schema·Backend runtime 계약은 수정하지 않았다. 신규 app 역할·fencing·business-open 정책을 구현하지 않았으며 Backend/Delivery/Drill owner 인계가 남는다. Notion/Pages 등은 이 작업 SSOT가 아니므로 사용하지 않았다.

## 수정 전 findings와 해결

| ID·심각도 | 수정 전 위치·재현 | 영향 | 수정·회귀 |
| --- | --- | --- | --- |
| F-3N1/P2 | bootstrap/main.tf Argo values(global.nodeSelector=platform), preflight group gitops0 | 사용자 지정 분리 위반·platform 부족 | gitops selector/nonzero validation·reject_cold_gitops Mock |
| F-3N2/P2 | shared EKS group defaults(maxPods 미지정), bootstrap Argo/ALB resources 비어 있음 | 17슬롯/메모리 계산 근거 부재 | 실제 NodeConfig17·budget 명시·MIME/누락request 반례 |
| F-3N3/P1 | shared EKS EBS role/attachment/association count 도입 시 무인덱스 주소 | 기존 서울 자원 재생성 위험 | moved3개/defaulttrue·기존 호출자 Mock. 실제 state migration은 미검증 |
| F-3N4/P2 | shared EKS cluster_addons shallow merge 시 vpc-cni override | before_compute 선행 설치 손실 | override merge에 before_compute/resolve_conflicts 보존, actual before_compute addon 주소 확인 |
| F-3N5/P2 | warm-standby/variables.tf node_group_configs 검증이 platform/service만 검사 | gitops0에서도 Argo Pending | nonzero gitops와 거절 Mock |
| F-3N6/P2 | osaka_cost.py compute_az metadata와 실제 첫 subnet 불일치 허용 | 다른 AZ 저가 요금으로 오산 | 실제firstAZ와 mismatch 차단·unit |

F-3N1/2는 수정 전 commentary로 알렸다. F-3N3은 구현자가 이미 moved를 추가한 뒤 독립 reviewer가 주소 변경 위험을 재지적해 확인했고, F-3N4~6은 독립 reviewer 보고 후 수정했다. 구현자가 원문/코드로 확인해 반영했다. 이전 findings는 과거 audit에 기록됐으며 새 결과로 과거 실행을 덮어쓰지 않는다.

## 실행과 미검증

- foundation **16 Mock plan**, bootstrap **6 Mock plan** + **10 Helm release lint/render**, prerequisites **4 Mock plan**, shared existing-caller compatibility **1 Mock plan**.
- Python **23 unit PASS**. 실제 Mock/렌더 입력을 사용한 반례4개(memory request 누락, 과도한 replicas, PVC 추가, maxPods NodeConfig 누락) 모두 거절. independent reviewer도 23 unit과 capacity 반례4개를 별도 재실행해 동일 수치를 확인했다.
- 정상 Pod11/13/8, 선언된 모든 Deployment surge+hook3을 보수적으로 합산한 Pod15/17/13. 요청 메모리1536/1524/1076Mi, peak limits3082/2892/3148Mi. 노드당3200Mi 예산 이내. CPU 요청·init peak도 검사한다. Argo 일부 init container는 강제 resource가 없어 계획상 예약값이며 실제 제한이 아니다.
- 검증 중 old cached bootstrap plan은 과거 Argo7.7.0이라 재사용을 중단하고 현재 Mock plan을 새로 렌더했다. 초기 실행은 Windows 문자 인코딩/jsonschema 경로/합성 Mock subnet unknown/empty volume 및 shared-cluster fixture identity 누락으로 실패했고 수정·재실행했다. 이것들은 실제 AWS 장애/실행 결과가 아니다. 최종 로그만으로 초기 실패를 은폐하지 않는다.
- 실제 외부 실행은 EKS addon metadata/schema·EC2 instance metadata·Pricing/Spot 조회뿐이다. AWS resource 생성·변경·삭제, 실제 Terraform provider plan/remote backend init/apply, DB write/promote, DNS cutover, Helm install/upgrade, Argo sync 없음.
- shared compatibility root 초기화는 backend 없는 로컬 fixture에 `init -backend=false`로 수행했다. provider/modules를 설치했으며 기존 Seoul state를 열지 않았다.

## 실패·보안·수명주기 및 잔여 위험

단일 platform/gitops 및 Spot 전체 회수 시 중단을 수용하는 최소 용량이다. 2-AZ 네트워크는 서비스 HA 증거가 아니다. Recreate/maxSurge0은 업데이트 일시 중단을 수반한다. 잘못된 quantity/AZ/가격누락/자원미지정/PVC는 검증에서 거절한다. addon schema와 chart hash 변경은 재검토 대상이다. EBS 기본값과 moved는 공유 호출자의 기존 수명주기를 보존하되 실제 state/plan 검증을 대체하지 않는다. 비밀값은 조회·복사하지 않았고 fixture에는 합성 ARN만 있다. source DB backup0→7일은 다음 서울 재생성 입력에 반영할 미결 운영 항목으로 유지한다.

실제 allocatable·OOM·T3 credit·IP·이미지pull·injection/mTLS·CSI mount·인증/API/DB ReadWrite·fencing·Replica lag·Failover/Failback·cleanup은 미검증이다. Kyverno/추가관리도구/worker/migration은 이 용량에 포함하지 않는다. GitOps peak17에 여유가 없으므로 추가 Pod/새 기능은 재산정한다.

## 독립 검토와 판정

reviewer `/root/review_three_nodes`가 전체 기존 diff와 이번 변경/SSOT/예산·실패조건을 검토했다. moved/CNI순서/gitopsnonzero/costAZ findings 해결을 확인했고 최종 capacity 반례4개와23 unit을 독립 실행했다. **검토 범위에서 추가 P0/P1/P2 없음**. 단, AWS 실환경·기존 state migration·전체 앱 배포 source는 검증하지 않았다. 최종 문서/manifest도 독립 확인했으며 70 source·31 evidence SHA256 전부 일치했다.

**이번 요청의 코드 반영·오프라인 수용량/비용 검증 범위는 충족. 실환경 운영 가능·G5 PASS·LBT-57 전체 완료·배포 승인을 뜻하지 않는다.** 전체 LBT-57 PR 가능 판정은 보류하고 관련 owner 리뷰·운영 입력·실제 적용/DR 검증을 남긴다.
