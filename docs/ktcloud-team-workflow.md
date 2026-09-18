# kt cloud 팀 실행 가이드 — GUI와 Python 프로비저닝

2026-09-18 · 1차 테스트환경용 운영 제안

## 1. 선택: GUI와 Python을 병행한다

목표는 모든 클릭을 코드로 바꾸는 것이 아니라, 팀이 같은 기준으로 환경을 만들고 변경 결과를 추적하는 것입니다. 현재 자원은 유지하고 반복되거나 재현할 가치가 있는 작업부터 Python으로 옮깁니다.

| 상황 | 권장 수단 | 이유/조건 |
|---|---|---|
| 상품·계정·Zone 확인, 이미 만든 공용 네트워크 유지 | GUI | 일회성 기반 자원은 재생성하지 않고 현재 상태부터 파악 |
| 같은 사양의 테스트 VM을 여러 번 준비 | Python | 동일한 코드와 검토된 입력으로 요청; 생성/정리 경로부터 확인 |
| 사설망/NIC/공인 IP/SSH 규칙 | Python 또는 GUI | 해당 작업을 검증했을 때 Python 사용; 기존 ID는 재사용 |
| 삭제·정지·디스크·LB 등 현재 CLI 미구현 작업 | GUI | API가 없는 것이 아니라 이번 도구에 구현하지 않은 범위 |
| OS·containerd·Kubernetes의 반복 설정 | Ansible | 별도 플레이북으로 관리; 이 저장소에는 아직 미포함 |
| 앱·관측·정책 배포 | Helm + Argo CD | 기존 GitOps 방식 유지; Python 자원 스크립트와 분리 |

Python 스크립트는 현재 **한 작업을 제출하는 도구**입니다. 이미 존재하는 VM의 사양을 JSON에서 수정한 뒤 create 명령을 실행해도 기존 VM을 갱신하지 않습니다. 전체 환경 desired-state 비교·변경·자동 삭제는 구현하지 않았습니다.

## 2. 누가, 어디서 실행하는가

코드는 GitHub에서 함께 관리하고, 실행은 **승인된 담당자 PC 또는 관리용 VM 한 곳**에서 합니다. GitHub에 파일이 있다는 것만으로 실행되는 것은 아닙니다. 이 코드를 SaaS Backend나 고객 Connector에 넣어 실행하지 않습니다.

팀원은 PR로 코드·변경 의도와 비밀값 없는 입력 예시를 리뷰합니다. 실제 실행에 사용할 Zone·기존 자원 ID·접속 허용 대역은 승인된 제한 접근 경로에서 확인합니다. API Key/Secret은 권한 있는 실행자만 보유하고 코드·JSON·명령줄 인자·PR에 넣지 않습니다. 환경변수가 없으면 CLI가 숨김 입력으로 키를 받습니다.

같은 계정의 API 작업은 한 번에 한 실행자만 수행하도록 합의합니다. 여러 PC·터미널·CI에서 동시에 실행하지 않습니다. 공식 @G의 1초당 1건 이하 제한은 조회/Job 조회까지 고려해야 하고, 현재 limiter는 클라이언트 하나에만 적용됩니다. 실행자와 실행 시간을 공유하는 것은 운영 규칙이지 코드에 구현된 분산 잠금이 아닙니다.

초기 CI는 키 없이 모의 테스트·입력 검사를 수행하는 수준을 권합니다. push/merge 때마다 VM 생성 스크립트를 자동 실행하지 않습니다. 나중에 실행을 CI로 옮기더라도 수동 실행·승인·계정 단위 직렬화·안전한 실행 기록 보관을 별도 설계해야 합니다. 이 변경에는 클라우드 실행 Workflow를 추가하지 않았습니다.

## 3. VM 한 대를 준비하는 예시

아래는 저장소를 받은 뒤 수행하는 예시이며, 명령을 실행하는 위치는 `labbit-infra`입니다. **v2는 예시**이므로 이미 API 호출에 성공한 Zone의 v1/v2로 바꿉니다. 예제의 자리표시자를 실제 조회값으로 교체하기 전에는 생성하지 않습니다.

### 실행 버전과 환경 준비

```bash
git status --short
git rev-parse HEAD
cd templates/ktcloud-g
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -v
```

실행할 커밋을 팀에 기록합니다. 작업 도중 코드 버전을 바꾸지 않습니다. 현재 저장소에 없는 새 기능이 필요한 경우 별도 PR에서 먼저 검토합니다.

### 기존 자원 조회와 설정 준비

```bash
python ktcloud_demo.py --api-version v2 zones
python ktcloud_demo.py --api-version v2 products --zone-id '<ZONE_ID>'
python ktcloud_demo.py --api-version v2 vms --zone-id '<ZONE_ID>'
cp vm.example.json vm.local.json
```

`vm.local.json`에는 조회한 Zone/Template/Offering과 승인된 이름을 입력합니다. 기존 Network/Keypair를 사용할 때도 실제 지원과 권한을 확인합니다. 실제 환경 설정은 Git 밖 또는 추적하지 않는 `.local.json`로 관리하고, 변경 의도·사양·대수·정리 계획은 비밀값 없이 PR/Jira에 남깁니다. 현재 목록 출력만으로 모든 페이지와 네트워크 관계를 확인할 수는 없으므로 필요하면 콘솔과 대조합니다.

### 요청 미리보기 후 승인된 실행

```bash
# API 요청 없음; 요청 파라미터를 보여주는 기능
python ktcloud_demo.py --api-version v2 create-vm --config vm.local.json
```

미리보기는 Terraform plan이나 자원 중복 검사·가격 검증이 아닙니다. 대상과 선행 자원, 비용·한도·정리 방법, 접근 정책을 확인한 뒤에만 아래를 실행합니다.

```bash
# 실제 VM 생성/과금 가능. 새 VM 1대 생성을 승인받은 경우에만 실행
python ktcloud_demo.py --api-version v2 create-vm \
  --config vm.local.json \
  --receipt state/change-001-vm-01.json \
  --execute
```

같은 작업은 같은 receipt로 추적합니다. 이미 receipt가 있으면 내용을 확인하며 삭제하거나 파일명을 바꿔 차단을 우회하지 않습니다. **다른 receipt는 의도적으로 승인한 별개의 신규 작업에만 사용**합니다. VM 이름만으로도 전역 중복 방지가 되지는 않습니다.

### 네트워크 연결과 접속 확인

기존 공유 사설망이 있으면 재사용하고, 없는 경우에만 `network.example.json`으로 별도 생성합니다. `createNetwork`는 `ipcount` 입력을 사용하므로 실제 할당 CIDR을 확인한 뒤 클러스터 대역과 비교합니다.

| 필요한 작업 | 입력 파일 | 선행 확인 |
|---|---|---|
| 새 사설망 생성 | `examples/network.example.json` → `network.local.json` | 기존 공유망 유무, 계정·Domain·Zone |
| 사설 NIC 추가 | `examples/nic.example.json` → `nic.local.json` | VM ID·Network ID, 이미 연결됐는지 |
| 새 공인 IP 할당 | `examples/public-ip.example.json` → `public-ip.local.json` | 기존 IP 재사용 가능 여부·비용 |
| SSH 포트포워딩 | `examples/ssh-port.example.json` → `ssh-port.local.json` | VM·공인 IP 리소스 ID, 승인된 Source CIDR |

실제 값으로 채운 각 파일에 아래 명령을 한 건씩 적용합니다. 앞 단계의 Job/자원 확인이 끝나기 전에 다음 단계로 넘어가지 않습니다.

```bash
# 예: NIC 요청 확인
python ktcloud_request.py --api-version v2 --config nic.local.json
# 새 NIC 연결을 승인받고 미리보기를 확인한 경우에만 실행
python ktcloud_request.py --api-version v2 --config nic.local.json \
  --receipt state/change-001-nic-01.json --execute
```

생성 단계에서 이미 NIC가 연결됐으면 추가 NIC 작업은 생략합니다. IP/포트포워딩도 필요한 경우에만 수행합니다. SSH 출발지는 관리자 공인 IP /32 또는 승인된 VPN 대역으로 제한하며, 넓은 기존 허용 규칙이 남아 있지 않은지 확인합니다. 실제 OS NIC/라우팅·Guest 방화벽·sshd와 접속 성공/차단을 별도로 검증합니다.

### 다음 단계로 인계

실제 VM·IP·접속 정보를 승인된 inventory에 반영한 뒤 Ansible로 OS·Kubernetes를 구성합니다. 이후 Helm/Argo CD로 앱을 배포합니다. 이번 템플릿은 inventory 자동 생성이나 Ansible/Helm 실행을 제공하지 않습니다.

## 4. 실패, GUI 변경, 실행 기록

타임아웃/UNKNOWN이면 재생성하지 말고 receipt의 Job을 먼저 조회합니다. Job ID가 없으면 콘솔에서 이름·시각·자원 관계를 확인하고 필요 시 고객지원에 확인합니다.

```bash
python ktcloud_demo.py --api-version v2 job --job-id '<기록한_JOB_ID>'
```

Job 조회 명령은 생성 작업 재제출이 아니며 기존 receipt를 자동 수정하지도 않습니다. API 완료와 SSH 가능·서비스 준비를 구분해 기록합니다. 응답 유실·부분 실패에는 잔여 자원이 있을 수 있으며 전체 rollback은 자동 수행하지 않습니다.

receipt와 실제 ID가 있는 inventory는 실행 PC에만 방치하지 않고 승인된 접근 제한 저장소에 보관해 다음 담당자가 이어서 확인할 수 있게 합니다. 공개 Git/PR에는 비밀값 없는 결과 요약과 기록 위치만 남깁니다. 코드 커밋, 실행자, 작업 목적, 사용한 설정 버전, 재사용/생성 구분, 확인/정리 결과를 함께 남깁니다.

GUI와 Python이 같은 자원을 동시에 변경하지 않도록 작업을 조율합니다. GUI로 긴급 수정하거나 정리했다면 실행 기록과 다음 실행에 사용할 설정도 맞춥니다. 단, 현재 도구는 기존 자원을 import하거나 drift를 자동 교정하지 않습니다.

**삭제는 현재 CLI에 없습니다.** 자원 소유와 의존 관계를 확인한 뒤 콘솔에서 개별 규칙/연결 해제, VM·별도 디스크·IP·사설망의 삭제·반납을 수행하고 잔존 여부를 대조합니다. 공유 자원은 삭제 대상에서 제외합니다. 생성 자동화를 운영에 확대하기 전에 정리 절차까지 시험합니다.

## 5. 검증 표기

실제 API Key를 사용한 호출 테스트 성공은 [PR #1](https://github.com/ktcloud4-SL/labbit-infra/pull/1)과 [TEST_RESULTS.md](../templates/ktcloud-g/TEST_RESULTS.md)에 반영합니다. API Key로 한 호출이 성공했다는 사실을 VM/네트워크의 전체 생성·수정·삭제 검증으로 확대하지 않습니다. 작업별 증거가 쌓인 범위부터 팀의 표준 실행 절차로 사용합니다.

참고: [공식 @G 요청·서명·Job·호출 제한](https://cloud.kt.com/docs/open-api-guide/g/guide/how-to-use/), [기존 템플릿 실행 README](../templates/ktcloud-g/README.md), [도구 경계](ktcloud-phase1-scope.md).
