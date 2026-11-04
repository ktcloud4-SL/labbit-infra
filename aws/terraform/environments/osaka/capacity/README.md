# Osaka 최소 Warm Standby · 3노드 용량 계약

2026-10-29 사용자 선택: platform1/gitops1 t3.medium On-Demand, service1 t3.medium Spot, 관측0 / 평시 Worker off, Active Worker on(동일 Backend Pod). AWS 미적용. 네트워크2AZ / 실제 Node Group은 첫 private subnet(AZ-a). 예산·접근·배포 승인 flag는 false다.

| 역할 | 정상 Pod | 모든 선언된 surge·hook 포함 | CPU requests | 메모리 requests | 정상 limits 합 | surge·hook 포함 limits 합 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| platform | 11 | 15 | 1295m | 1536Mi | 2720Mi | 3082Mi |
| gitops | 13 | 17 | 685m | 1524Mi | 2508Mi | 2892Mi |
| service | 8 | 12 | 1645m | 1332Mi | 2316Mi | 2892Mi |

노드당 maxPods17 / CPU1930m / 메모리3200Mi 예산. 서울 t3.medium에서 관측한 allocatable 약3294Mi보다 보수적이며 오사카 실측은 아니다. AL2023 NodeConfig MIME의 kubelet maxPods17을 Mock launch template에서 확인한다. EC2 metadata 3 ENI·ENI당 IPv4 6개는 기본 maxPods 공식 `3*(6-1)+2=17`에 맞는다. Osaka에는 t3.small fallback이 없다. T3 requests는 지속 CPU 성능 보장이 아니다.

공통6개는 VPC CNI, kube-proxy, Pod Identity Agent, Istio CNI, Secret CSI, AWS Secret Provider다. platform에는 istiod1/gateway1/ALBcontroller1/CoreDNS2, gitops에는 Argo7, service에는 Web1/Backend1이다. app sidecar2개는 Pod 내부 컨테이너로 메모리에 포함하고 Pod 수는 늘리지 않는다.

## 구현과 인계

- `addons.json`은 EKS1.36/Osaka 지원 버전·설정이며 동반 schema는 AWS DescribeAddonConfiguration 원문이다. CNI 선행 설치·NetworkPolicy 유지, CoreDNS2 platform 배치/강제 hostname 분산 해제. 기존 self-managed CoreDNS/kube-proxy 인수 시 실제 충돌은 적용 전 검토한다.
- PVC 없는 최소 DR이므로 Osaka EBS CSI addon/관련 IAM을 제외한다. Secrets Store CSI와 EC2 루트 EBS는 남는다. Argo Redis는 차트 기본 비영속 구성이다. PVC/영속 Redis를 추가하면 재검토한다.
- shared EKS 기본값은 EBS 활성/기존 subnet/기존 bootstrap 그대로다. EBS 리소스 count 변경에는 moved3개를 제공한다. 실제 기존 state migration plan은 미실행이다.
- ALB replica1, Istio autoscaling off/maxSurge0, Argo Deployment Recreate. 업데이트 중 일시 중단 허용이며 HA/무중단 요구는 포함하지 않는다. 실제 Redis surge도 계산한다.
- istiod 요청512Mi/상한768Mi로 최소화했다. 서울 요청2Gi를 그대로 사용한 결과가 아니다. Argo/CSI에도 예산을 지정했다. 낮춘 상한에서의 RSS/OOM/부하는 미검증이다.
- `workloads.json`과 foundation `delivery_handoff.capacity_contract`는 **외부 GitOps 담당자에게 전달할 용량 계약**이다. LBT-59의 sentinel/replica0/Argo Sync를 바꾸지 않았다. 승인 후 Delivery가 Web/Backend values와 sidecar annotation을 인수·재렌더해야 한다.
- `upstream/charts/common-app`는 [GitOps commit8f53ed9](https://github.com/ktcloud4-SL/labbit-gitops/tree/8f53ed9/charts/common-app)의 Chart/values/Deployment/helpers만 저장한 렌더 fixture다. 전체 앱 배포 패키지가 아니다. `source.json.local_patches`에 opt-in deploymentStrategy 변경을 명시한다. 실제 GitOps 작업 기준은 PR89 HEAD `9d04649df2176e11b61421c70860b96c2da41e89`이다.

## 재현

Python3, `pip install -r scripts/requirements-capacity.txt`, Terraform1.15, Helm3 필요. repository root에서 `.local/osaka`를 생성하고 실행한다. 필요 시 Terraform 초기화는 `init -backend=false`로 로컬 검증용만 수행한다.

```powershell
terraform -chdir=aws/terraform/environments/osaka/warm-standby test -json -verbose > .local/osaka/three-node-foundation.jsonl
python aws/terraform/environments/osaka/bootstrap/tests/render.py --helm <helm-path> --output-json .local/osaka/three-node-rendered.json
python scripts/osaka_capacity.py --plan .local/osaka/three-node-foundation.jsonl --rendered .local/osaka/three-node-rendered.json --helm <helm-path> --negative-tests --output .local/osaka/capacity.json
python -m unittest discover -s scripts/tests -v
```

실행 환경: bundled Python3.12, PyYAML, jsonschema(기존 로컬 dependency directory를 PYTHONPATH로 지정), Terraform1.15.8/Helm3. `requirements-capacity.txt`로 다른 환경에서도 의존성을 설치할 수 있다. 실제 AWS plan/apply, helm install/upgrade, kubectl apply/sync 없음.

## 한계

정적 예산 PASS는 실환경 서비스/DR PASS가 아니다. managed addon은 API schema/config 검증이며 실제 manifest/admission/scheduler 검증이 아니다. app sidecar는 annotation 예산만 포함했으며 실제 injector/mTLS/Gateway 경로는 미검증이다. Argo 일부 init container는 chart에 강제 자원이 없어 계획상 예약만 반영했다. 종료 중 Pod 중첩·실제 allocatable/IP·AMI join·RSS/OOM·이미지 pull·부하·Spot 확보·복제/승격·Failover/Failback은 미검증이다.

Kyverno는 보안 SSOT(v12)의 명시적 미채택과 사용자 결정에 따라 제외한다. PSA/VAP는 API Server 내장 기능으로 별도 Worker Pod를 추가하지 않으며 실제 Osaka 정책 admission은 미검증이다. Migration/Tailscale/추가 운영툴도 별도다. GitOps는 임시 Pod 포함17개라 추가 Pod 여유가 없다. 적용 후 maxPods17·allocatable>=3200Mi·예상 Pod/sidecar/init 배치 확인 전 실제 수용량을 확정하지 않는다.

## 2026-10-29 Backend Worker 자원 반영

Backend requests CPU1000m/memory384Mi, limit memory512Mi, strategy Recreate. Web은 기존값 유지. Worker active override는 `worker-active-overrides.json`이며 평시 역할 `api,realtime`은 유지한다. Worker 추가 Pod는 없다. CPU limit은 추가하지 않았다.

실제 GitOps common-app에도 opt-in strategy를 추가하고, 미등록 `capacity/` overlay로 Backend/Web 자원과 active env를 준비했다. 기존 proposal replicas0/invalidOrigin/Root 미등록을 유지한다. 활성화는 별도 인계·승인·Fencing·DB Single Writer·Reconciliation 이후다. Recreate는 API/WSS 일시 중단을 수반한다. 종료 Pod 잔존·기존 RollingUpdate rollout 중 정책 전환·실제 drain/작업 fencing은 현장 검증 전 보장하지 않는다.

실제 수정 Chart 검증: 위 capacity CLI에 `--mode active --chart <modified-gitops>/charts/common-app`를 추가한다. standby는 `--mode standby`. 두 모드 모두 requests/Pod 수 동일하며 peak service CPU1825m/1930m, memory limits2892Mi/3200Mi, Pod12/17이다. 메모리 request peak1620Mi에 별도 보수 여유256Mi를 더한 검증값은1876Mi이다.

로컬 재측정은 실제 Chart에서 렌더한 Active Backend의 자원/strategy/roles를 입력으로 확인한 뒤 Worker를 켜고 실행했다. 60초 로그인32스트림+GET+24 Operations/72 items, Worker 최대4, 오류0. CPU 평균936m, Working Set 최대347.04Mi, Private Bytes377.21Mi. Windows native process이며 Linux 512Mi hard quota/OOM 또는 t3.medium 성능을 검증한 것은 아니다. 상세 결과는 `runbooks/evidence/2026-10-29-LBT-57-worker-code-audit.md`.

medium3대 유지로 고정 EC2 수량·규격 비용 변경은 없다. T3 부하 지속 시 CPU credit 비용·성능은 별도 실측한다.
