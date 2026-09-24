# Local kubeadm automation

기존 Ubuntu VM을 Kubernetes Node로 준비하고, 기존 Control Plane에 Worker를
join한 뒤 Node 라벨을 Ansible로 재현합니다.

이 디렉터리는 다음 Confluence 규격을 구현합니다.

- [Kubernetes Node Labeling & Scheduling 규칙 — Local/EKS](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/18317414/Kubernetes+Node+Labeling+Scheduling+Local+EKS)
- [인프라(Terraform) 레포지토리 구조 및 State 격리 전략](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/16744501/2026-09-22+Terraform+State)

## 책임 경계

- `labbit-infra`: VM/노드 bootstrap, kubeadm join, Node 라벨 선언 및 재현
- `labbit-gitops`: 선언된 라벨을 사용하는 `nodeSelector`, affinity, topology spread
- Argo CD: kubelet이 등록하고 갱신하는 `kind: Node` 객체를 직접 소유하지 않음

이 자동화의 `node-bootstrap`은 **기존 Control Plane과 설치된 CNI를 전제**합니다.
VM 생성·고정 IP 설정, 최초 `kubeadm init`, Cilium 설치, Istio·Argo CD 배포는
수행하지 않습니다. 따라서 전체 클러스터 복구 자동화와 Node/Worker bootstrap을
같은 완료 상태로 표시하지 않습니다.

## 구성

```text
local/kubernetes/kubeadm/
├─ ansible.cfg
├─ inventory/
│  └─ nodes.yml                 # 노드명·IP·역할·zone 단일 원본
├─ playbooks/
│  ├─ prepare-nodes.yml         # Ubuntu, swap, kernel, containerd, kubeadm
│  ├─ join-workers.yml          # 미가입 Worker만 kubeadm join
│  ├─ check-labels.yml          # 읽기 전용 라벨 정합성 검사
│  ├─ reconcile-labels.yml      # 라벨 보정
│  └─ site.yml                  # 전체 순서 실행
├─ tasks/
│  └─ reconcile-one-node.yml
├─ templates/
│  └─ kubeadm-join.yaml.j2
├─ Makefile
└─ requirements.txt
```

`inventory/nodes.yml`이 Local 노드 메타데이터의 단일 실행 원본입니다. 임시
`JoinConfiguration`에도 같은 라벨을 넣고, join 후에는 Control Plane에서 다시
검증·보정합니다.

## 사전 조건

- 운영 단말에서 모든 VM에 SSH 접속 가능
- Inventory의 `ansible_user`가 passwordless sudo 사용 가능
- Control Plane에서 `/etc/kubernetes/admin.conf`로 클러스터 접근 가능
- SSH host key를 미리 신뢰 목록에 등록
- 개인키는 Git에 저장하지 않고 SSH agent 또는 `ANSIBLE_PRIVATE_KEY_FILE`로 전달

## 설치와 정적 검증

```bash
cd labbit-infra/local/kubernetes/kubeadm
make setup
make inventory
make syntax
```

## 현재 클러스터의 라벨 확인·보정

읽기 전용 검사부터 수행합니다.

```bash
ANSIBLE_PRIVATE_KEY_FILE=/path/to/private-key make check-labels
```

불일치가 확인됐을 때만 다음 명령으로 보정합니다.

```bash
ANSIBLE_PRIVATE_KEY_FILE=/path/to/private-key make labels
```

## 기존 Control Plane에 Worker 추가 또는 재프로비저닝

Kubernetes Node/Worker bootstrap은 다음 순서로 실행됩니다.

```text
Ubuntu 노드 기본 설정
→ Kubernetes 1.36.4 패키지 고정
→ 미가입 Worker 감지
→ 30분 bootstrap token 발급
→ 임시 JoinConfiguration 생성
→ kubeadm join
→ 임시 파일 삭제
→ Node Ready 대기
→ 라벨 정합성 보정
```

```bash
ANSIBLE_PRIVATE_KEY_FILE=/path/to/private-key make node-bootstrap
```

기존 `make bootstrap`은 `make node-bootstrap`의 호환 별칭입니다.

필요하면 단계별로 실행할 수 있습니다.

```bash
make prepare
make join
make labels
```

라벨은 한 Node에 먼저 시험 적용한 뒤 전체에 적용할 수 있습니다.

```bash
make check-label-one NODE=labbit-k8s-service-a-01
make label-one NODE=labbit-k8s-service-a-01
make check-label-one NODE=labbit-k8s-service-a-01
make labels
```

`--limit`은 SSH 실행 대상을 제한할 때 사용하는 옵션입니다. 라벨 playbook은
Control Plane에서 Kubernetes Node 객체를 관리하므로, 특정 라벨 대상을 선택할
때는 `NODE`를 사용합니다. 추가 Ansible 인자는 `ANSIBLE_ARGS`로 전달합니다.

## 보안 및 안전 조건

- kubeadm bootstrap token은 필요할 때만 발급하고 TTL을 30분으로 제한합니다.
- token이 포함된 JoinConfiguration은 Worker의 `/run/labbit`에 `0600`으로 만들고 실행 후 삭제합니다.
- token 출력이 Ansible 로그에 노출되지 않도록 `no_log`를 적용합니다.
- 이미 `/etc/kubernetes/kubelet.conf`가 있는 Worker에는 `kubeadm join`을 다시 실행하지 않습니다.
- Control Plane의 `/etc/kubernetes/admin.conf`와 CNI가 준비되지 않은 상태에서는 이 자동화를 전체 클러스터 초기화 수단으로 사용하지 않습니다.
- Node 이름과 Kubernetes InternalIP가 인벤토리와 일치하지 않으면 라벨을 변경하지 않습니다.
- Control Plane에는 `labbit.io/node-role`을 설정하지 않습니다.
- 커스텀 taint와 별도 storage/capacity-type 라벨은 Local 1차 범위에서 적용하지 않습니다.
- SSH host key 검증을 비활성화하지 않습니다.

## 완료 조건

```bash
kubectl get nodes \
  -L labbit.io/node-role \
  -L labbit.io/environment \
  -L topology.kubernetes.io/zone
```

- 모든 Worker가 `Ready`
- 모든 Worker에 선언된 `labbit.io/node-role` 존재
- 모든 Node에 `labbit.io/environment=local`과 zone 라벨 존재
- Platform/Service A·C가 각각 `local-a`, `local-c`로 구분
- Observability Node가 `labbit.io/node-role=observability`로 표시
- Worker 재프로비저닝 후 수동 `kubectl label` 없이 동일 상태 복구

워크로드 배치 정책은 이 저장소가 아니라 `labbit-gitops`에서 관리합니다.
