# kt cloud Platform @G Python 템플릿

**팀 공유용 / 실제 API Key 호출 테스트 성공 기록 있음 / 공식 SDK 아님.** 실제 API Key를 사용한 호출 테스트 성공 기록은 [PR #1](https://github.com/ktcloud4-SL/labbit-infra/pull/1)에 있습니다. 구체 API명·Zone·자원별 검증 범위는 [TEST_RESULTS.md](TEST_RESULTS.md)에서 구분하며 전체 생성·연결·삭제를 검증했다고 가정하지 않습니다.

Platform @G(G1/G2)의 `server/v1|v2/client/api` 전용입니다. DX/Platform @D, LB·NAS·WAF 전용 Endpoint에는 그대로 사용하지 않습니다. 이 코드는 Terraform Provider가 아니며 desired-state reconciliation·plan·destroy를 제공하지 않습니다.

팀 적용 순서는 [GUI/Python 선택과 팀 실행 가이드](../../docs/ktcloud-team-workflow.md)를 먼저 참고합니다. 기존 자원을 모두 재생성하지 않고, 검증한 작업부터 코드로 수행하며 콘솔은 초기 확인·미구현 작업·정리에 병행합니다.

## SDK와 API

이 템플릿은 공식 SDK 설치 없이 `requests`와 Python 표준 라이브러리로 @G 공식 API를 직접 호출합니다. 과거 공식 기술 블로그의 Toolkit 안내는 과거 배포 이력입니다. 2026-09-18 공식 자료실 확인 시 Toolkit 항목을 찾지 못했으며, 최신 다운로드·유지보수 상태는 확인되지 않았습니다. 옛 다운로드 경로를 필수 설치 단계로 안내하지 않습니다. Toolkit 미확인과 Open API 사용 불가 또는 공식 지원 종료는 같은 의미가 아닙니다.

## 포함 범위

| 파일 | 역할 |
|---|---|
| `ktcloud_g.py` | Signature, HTTP 요청, 클라이언트별 호출 간격, Job 조회 |
| `ktcloud_demo.py` | Zone·상품·VM·공인 IP 조회, VM 생성·Job 확인 |
| `ktcloud_request.py` | 사설망 생성, NIC 연결, 공인 IP 할당, 단일 포트포워딩 |
| `vm.example.json` | VM 한 대 입력 템플릿 |
| `examples/*.example.json` | 네트워크 작업 입력 템플릿 |
| `test_*.py` | 실제 API를 호출하지 않는 테스트 |

삭제·정지·NIC 분리·방화벽 전체·LB·디스크 작업, 환경 전체 자동 생성, Ansible·Helm 코드는 이번 템플릿에 포함하지 않았습니다. API가 존재하는 작업과 이 예제가 구현한 작업은 다릅니다.

## 설정값 변경과 코드 확장의 구분

**이미 구현된 작업의 입력값만 바꾸면 해당 `.local.json`을 수정합니다. 새로운 API나 현재 허용하지 않는 옵션을 사용하려면 Python 코드와 테스트를 확장합니다.** JSON의 `command`만 바꿔 모든 API를 실행할 수 있는 구조가 아닙니다.

`vm.local.json`은 **새 VM 한 대의 생성 요청**을 위한 입력 파일입니다. 전체 인프라의 원하는 상태나 기존 VM의 변경 명세가 아닙니다. 이름·Zone·이미지·사양·기존 Network/Keypair 등 현재 허용된 값만 바꿀 때는 공통 Python 소스를 수정하지 않습니다. 단, 코드에서 허용한 필드라도 해당 계정·Zone·상품에서 지원하는지 확인해야 합니다.

| 하려는 작업 | 복사할 템플릿 → 실행용 입력 파일 | 실행 도구 | Python 수정 |
|---|---|---|---|
| 새 VM 한 대 생성 | `vm.example.json` → `vm.local.json` | `ktcloud_demo.py create-vm` | 지원된 필드의 값 변경만 하면 불필요 |
| 새 사설망 생성 | `examples/network.example.json` → `network.local.json` | `ktcloud_request.py` | 지원된 필드의 값 변경만 하면 불필요 |
| 기존 VM에 사설 NIC 추가 | `examples/nic.example.json` → `nic.local.json` | `ktcloud_request.py` | 지원된 필드의 값 변경만 하면 불필요 |
| 공인 IP 할당 | `examples/public-ip.example.json` → `public-ip.local.json` | `ktcloud_request.py` | 지원된 필드의 값 변경만 하면 불필요 |
| 단일 포트포워딩 생성 | `examples/ssh-port.example.json` → `ssh-port.local.json` | `ktcloud_request.py` | 지원된 필드의 값 변경만 하면 불필요 |
| 같은 API에 미지원 옵션 추가 | 관련 `.example.json`과 입력 정의 | 해당 Python 도구 | 허용 목록·검증·필요한 처리·테스트 보완 |
| 아직 없는 API 사용 | 새 작업별 `.example.json` | 신규 또는 확장한 도구 | 작업 정의·검증·응답 처리·테스트 추가 |

파일명은 관례이며 `--config`로 선택합니다. 예를 들어 승인된 별도 신규 VM마다 `worker-01.local.json`, `db-01.local.json`을 만들어 개별 실행할 수 있습니다. 이 예제에는 여러 VM 파일을 자동으로 순회해 환경 전체를 만드는 기능이 없습니다.

**JSON 형식도 다릅니다.** VM 파일은 `zoneid`, `templateid`, `serviceofferingid`, `name` 같은 파라미터를 최상위에 직접 둡니다. 네트워크 파일은 최상위의 `command`와 `parameters` 안에 작업명과 입력을 나눕니다. 두 형식을 섞지 않고 해당 예제를 복사합니다. API Key·Secret Key는 어느 JSON에도 넣지 않습니다.

**기존 자원을 수정하려는 경우:** JSON을 바꿔 `create-vm`을 재실행해도 기존 VM이 갱신되지 않습니다. 생성 요청을 재전송하는 동작이므로, 현재 도구에 없는 수정 작업은 콘솔을 사용하거나 해당 변경 API를 별도로 구현합니다. 동일 작업은 기존 receipt/Job으로 확인하고, 중복 방지 차단을 피하려고 receipt를 삭제하거나 다른 이름으로 바꾸지 않습니다.

새 기능 구현은 아래 [새 API·옵션 추가 가이드](#5-새-api옵션-추가-가이드)를 따릅니다.

## 설치와 로컬 테스트

Python 3.10 이상에서 가상환경을 사용합니다.

```bash
cd templates/ktcloud-g
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -v
```

실행 기록은 [TEST_RESULTS.md](TEST_RESULTS.md)를 참고합니다. 로컬 모의 테스트 성공은 실계정·상품 호환성을 보장하지 않습니다. 실제 API 테스트도 수행한 작업과 환경 범위에서만 유효합니다.

## Endpoint와 인증 준비

공식 [이용 방법](https://cloud.kt.com/docs/open-api-guide/g/guide/how-to-use/)을 기준으로 Zone과 API 버전을 먼저 확인합니다.

| 문서의 Zone 구분 | 인자 |
|---|---|
| KOR-Central A/B, Seoul M, KOR-HA | `--api-version v1` |
| Seoul M2, Enterprise Security, Finance | `--api-version v2` |

아래 명령은 v2 예시입니다. v2가 최신이라서 선택하는 것이 아닙니다. 이미 계정에서 성공시킨 API 버전·Zone을 사용합니다.

인증은 `KT_CLOUD_API_KEY`·`KT_CLOUD_SECRET_KEY` 환경변수에서 읽고, 없으면 화면에 표시하지 않는 입력창에서 받습니다. 키를 코드·명령줄 인자·JSON·Git·채팅에 넣지 않습니다. API Key는 콘솔의 API Key 메뉴에서 준비하고 팀의 승인된 보안 경로로 관리합니다.

## 1. 읽기 전용 조회

```bash
python ktcloud_demo.py --api-version v2 zones
python ktcloud_demo.py --api-version v2 products --zone-id '<ZONE_ID>'
python ktcloud_demo.py --api-version v2 vms --zone-id '<ZONE_ID>'
python ktcloud_demo.py --api-version v2 public-ips --zone-id '<ZONE_ID>'
```

현재 계정에서 조회한 Zone·Template·Offering의 유효한 조합을 사용합니다. 예제 ID를 재사용하지 않습니다. 목록 조회는 전체 환경 정합성 검사나 모든 페이지를 수집하는 inventory 구현이 아닙니다. 대량 환경의 페이지 처리·추가 필터는 별도 구현이 필요합니다.

## 2. VM 한 대 요청 미리보기

```bash
cp vm.example.json vm.local.json
# vm.local.json에 현재 조회된 ID와 승인된 설정을 입력
python ktcloud_demo.py --api-version v2 create-vm --config vm.local.json
```

이 명령은 API를 호출하지 않습니다. 미리보기는 요청 내용 출력이며 Terraform plan, 서버 측 검증, 가격 견적이 아닙니다. VM의 추가 상품 필드는 해당 Zone·상품의 API 규격을 확인합니다.

**팀 승인과 비용·삭제계획 확인 후에만 실제 생성:**

```bash
python ktcloud_demo.py --api-version v2 create-vm \
  --config vm.local.json --receipt state/vm-01.json --execute
```

API Job 성공은 OS 초기화·SSH·Kubernetes 준비 완료가 아닙니다. 초기 비밀번호가 응답에 있더라도 출력·보존하지 않으므로 SSH 접근은 사전 등록된 Keypair 등 팀이 승인한 경로를 먼저 준비합니다.

## 3. 사설망·NIC·공인 IP·포트포워딩

모든 변경은 한 건씩 수행합니다. 기존 공유 자원이 있으면 무조건 새로 만들지 말고 조회·콘솔에서 재사용 여부를 확인합니다.

```bash
cp examples/network.example.json network.local.json
cp examples/nic.example.json nic.local.json
cp examples/public-ip.example.json public-ip.local.json
cp examples/ssh-port.example.json ssh-port.local.json
```

| 설정 파일 | API | 입력 준비 |
|---|---|---|
| `network.local.json` | `createNetwork` | Zone, Account 이름, Domain ID, `ipcount` 32/64/128 |
| `nic.local.json` | `addNicToVirtualMachine` | 기존 Network ID와 VM ID |
| `public-ip.local.json` | `associateIpAddress` | Zone 및 필요 시 실제 상품의 부가 입력 |
| `ssh-port.local.json` | `createPortForwardingRule` | 공인 IP 리소스 ID, VM ID, 포트, 승인된 Source CIDR |

사설망 API는 임의 CIDR 입력이 아니라 IP 개수를 받습니다. 생성 후 반환되는 실제 대역·Gateway가 고객 OpenStack/Pod/Service 대역과 충돌하지 않는지 확인하고 진행합니다. NIC 추가 후 Guest OS의 인터페이스·라우팅 설정도 확인합니다.

```bash
# API 요청 없는 미리보기
python ktcloud_request.py --api-version v2 --config network.local.json
# 검토 후 실제 변경 (과금·연결 변경 가능)
python ktcloud_request.py --api-version v2 --config network.local.json \
  --receipt state/network-01.json --execute
```

같은 명령에 `nic.local.json`, `public-ip.local.json`, `ssh-port.local.json`과 각각 다른 receipt를 사용합니다. Network·VM 등 선행 ID가 존재하고 결과가 확인된 뒤 후속 작업을 실행합니다. 새 VM을 만들 때 이미 해당 Network에 연결했다면 같은 NIC 연결을 중복 실행하지 않습니다.

SSH 예제는 공인 포트 `2222` → VM 포트 `22`입니다. 문서의 `cidrlist` 기본값은 `0.0.0.0/0`이므로 이 템플릿에서는 **명시적 CIDR을 필수화하고 /0를 차단**합니다. 관리자 공인 IP `/32` 또는 승인된 VPN 대역만 입력하고 여러 CIDR로 제한을 우회하지 않습니다. `openfirewall`의 문서 기본값(true)을 사용하므로 방화벽도 변경되는 작업입니다. 기존의 더 넓은 허용 규칙이 있으면 이 예제가 자동으로 제거하지 않습니다. 생성 후 허용된 출발지와 허용되지 않은 출발지에서 각각 검증합니다.

기존 규칙 충돌, 클라우드 방화벽, OS 방화벽, sshd listen 상태는 별도 확인합니다. Kubernetes 내부 포트는 노드 사설망에서 필요한 범위만 허용하며 이 SSH 예제로 Kubernetes 제어면/노드 포트를 인터넷에 열지 않습니다.

## 4. 실패·재시도·정리

```bash
python ktcloud_demo.py --api-version v2 job --job-id '<기록한_JOB_ID>'
```

- `SUBMITTING`/`UNKNOWN` 또는 timeout이면 요청이 반영됐을 수 있습니다. 콘솔·Job·자원을 먼저 대조하고 생성 요청을 반복하지 않습니다.
- Job 대기 종료·프로그램 중단은 클라우드 작업 취소가 아닙니다. API가 실패했다고 잔여 자원이 없다고 단정하지 않습니다.
- receipt는 로컬 실행 기록이지 Terraform state나 서버 측 Idempotency Key가 아닙니다. 같은 경로의 재실행만 차단하며 다른 파일명·다른 PC·팀원 실행의 중복까지 막지 않습니다.
- 한 번에 한 명의 승인된 실행자만 변경합니다. 공식 1초당 1건 이하 제한을 계정 단위로 고려합니다. 내장 1.1초 limiter는 동일 클라이언트만 제한합니다.
- receipt에는 자원 ID·요청 파라미터 등 내부정보가 있습니다. Git 밖의 승인된 저장 위치에 보관합니다. 서명 URL·raw API 응답·디버그 HTTP 로그는 공유하지 않습니다.
- 삭제는 미구현입니다. 최초 시험 전 콘솔에서의 개별 자원 식별·반납 절차를 준비하고, 종료 후 VM·별도 디스크·공인 IP·규칙·서브넷의 잔존 여부를 확인합니다. 환경 전체 자동 rollback은 하지 않습니다.

`--execute` 안전장치는 이 CLI의 변경 명령에 적용됩니다. 직접 `client.call()`이나 `submit_*()`를 호출하는 사용자 코드는 별도의 실행 승인과 검토가 필요합니다. JSON을 고쳐 create 명령을 다시 실행하는 것은 기존 자원을 수정하는 동작이 아닙니다. 같은 요청의 재확인에는 기존 receipt/Job을 사용하고, 새 자원을 의도적으로 만드는 승인된 작업에만 새 receipt를 사용합니다.

## 5. 새 API·옵션 추가 가이드

이 절은 **기능을 추가할 때 수정할 위치와 검증 절차**입니다. 문서에 이름을 적는 것만으로 해당 API가 구현되거나 실계정에서 검증되는 것은 아닙니다. 공통 클라이언트가 command를 전달할 수 있다는 것과 CLI가 그 작업을 안전하게 지원한다는 것을 구분합니다.

### 공식 API 문서에서 확인할 것

[공식 @G 이용 방법](https://cloud.kt.com/docs/open-api-guide/g/guide/how-to-use/)에서 대상 플랫폼·인증·Zone별/상품별 Endpoint를 확인하고, 공식 문서의 상품별 API 메뉴에서 필요한 작업을 찾습니다. 사설망·NIC는 [Private Subnet API](https://cloud.kt.com/docs/open-api-guide/g/computing/private-subnet/), 공인 IP·포트포워딩·방화벽은 [Networking API](https://cloud.kt.com/docs/open-api-guide/g/computing/networking/)를 참고합니다. 그 밖의 상품도 공식 가이드에서 현재 제공하는 API와 이용 조건을 확인하며, 문서에 없는 command·필드를 추측해서 추가하지 않습니다.

확인 항목은 **정확한 command, Endpoint·인증 방식, 필수/선택 파라미터·자료형·제약, 선행 자원 ID, 동기/비동기 응답, 성공·실패 판정, 생성 자원의 조회·정리 방법**입니다. 읽기 전용 조회는 페이지 처리와 출력할 필드도 확인합니다. 새 API를 추가하는 PR에는 참고한 공식 문서 링크를 함께 남깁니다.

### 어떤 파일을 수정하는가

| 변경 종류 | 수정·확인할 코드 | 함께 추가할 것 |
|---|---|---|
| VM 생성 API의 미지원 옵션 | `ktcloud_demo.py`의 `ALLOWED_VM_KEYS`, `load_vm_config()`와 필요한 값 변환·제출 처리 | VM 예제/설명, 정상·잘못된 입력 테스트 |
| 기존 네트워크 API의 미지원 옵션 | `ktcloud_request.py`의 `OPERATIONS` 필수/선택 필드, `validate_request()`와 필요한 제출 처리 | 해당 `.example.json`, 옵션별 테스트 |
| 같은 Server Endpoint의 새로운 변경 API | `OPERATIONS`, `validate_request()`, `submit_request()`, `resource_ids()`의 적용 가능 여부를 함께 검토하거나 별도 작업 핸들러 추가 | 새 입력 예제, 완료·실패·중단·정리 절차와 테스트 |
| 새 읽기 전용 조회 API | `ktcloud_demo.py`의 CLI subcommand·분기·출력 필드 선택; 필요 시 페이지 처리 | 조회 예제와 Mock 응답 테스트; 변경 작업 runner에 무조건 추가하지 않음 |
| 별도 상품 Endpoint 또는 다른 인증·응답 형식 | `ktcloud_g.py`의 `ENDPOINTS`, 클라이언트의 대상 주소·서명·응답 envelope·Job 조회 호환성 검토 | 상품별 클라이언트/핸들러와 별도 테스트; @D/DX를 @G와 혼용하지 않음 |

**허용 목록에 API 이름을 추가하는 것만으로 끝내지 않습니다.** 현재 `submit_request()`는 Job이 없는 응답을 `createNetwork`의 자원 ID 반환 사례에 한정해 처리합니다. 새 동기 API를 붙일 때는 문서의 완료 조건에 맞는 별도 분기가 필요할 수 있으며, 비동기 API도 실제 Job 응답과 자원 ID 추출을 확인해야 합니다. `resource_ids()`가 필요한 식별자를 기록하는지도 함께 확인합니다.

같은 API에 새 옵션을 추가할 때도 자료형·값 범위·민감정보 포함 여부를 확인합니다. 기존 검증을 통째로 제거하거나 인증값·서명 URL·raw 응답을 receipt/로그에 저장하는 방식으로 우회하지 않습니다. 현재 `normalize_parameters()`가 지원하는 값 형식과 다른 입력은 문서에 맞는 직렬화와 테스트를 먼저 추가합니다.

현재 클라이언트는 @G Server Endpoint 전용입니다. 같은 Endpoint·인증·응답 규격에 맞는 API라면 공통 처리를 재사용할 수 있지만, LB·NAS 등 별도 상품은 주소만 바꾸면 된다고 가정하지 않습니다. 키가 임의 주소로 전송되지 않도록 공식 Endpoint를 명시적으로 제한하고 TLS 검증·redirect 차단을 유지합니다.

### 추가·검증·공유 순서

1. 공식 문서에서 작업과 이용 조건을 확인하고, 기존 자원 재사용 여부와 생성/수정/삭제 영향을 정합니다.
2. 필요한 입력 정의·검증·작업 처리·결과 식별을 구현합니다. 변경 작업은 기본 미리보기와 명시적 실행 구분, 요청 기록, 자동 재전송 금지를 유지합니다.
3. 비밀값 없는 `.example.json`, README의 지원 범위·실행법, Mock 테스트를 같은 PR에 추가합니다. 오류·권한 실패·Job 실패/timeout·불명확한 응답·기록 후 중단도 검증합니다. 변경 명령은 `--execute` 없을 때 API 요청이 없는지 검사합니다.
4. `python -m unittest discover -v`로 관련 회귀 테스트를 실행하고 결과를 기록합니다. **새 API를 로컬 Mock으로만 검사한 상태와 실계정 성공을 구분**합니다.
5. 코드 리뷰 후 승인된 테스트 자원에서 한 작업씩 실행합니다. 반환된 Job/자원 ID, 실제 연결·접근 차단과 필요한 정리·반납까지 확인하고 `TEST_RESULTS.md` 또는 연결된 검증 기록을 갱신합니다.
6. 검증된 작업만 팀 실행 절차에 추가합니다. 확장 후 일상적인 새 요청은 해당 `.local.json`의 값만 변경해 사용합니다.

변경·삭제 API를 추가하는 경우에는 대상 자원 ID·소유 범위·의존 관계·확인 절차를 별도로 설계합니다. 이번 문서 보완은 삭제 기능이나 자동 rollback, Terraform식 plan/apply/destroy를 추가하지 않습니다. 현재 구현 범위를 넘어서는 작업은 검증 전까지 콘솔 사용을 병행합니다.

## 검증 후 다음 도구에 전달할 것

실제 자원 목록과 사설 IP를 안전한 inventory로 정리한 뒤 Ansible에 전달합니다. 이 예제는 Ansible inventory를 자동으로 생성하지 않습니다. OS 네트워크·SSH·패키지·containerd·Kubernetes는 Ansible 범위, 앱 배포는 Helm/Argo CD 범위로 분리합니다. [팀 범위 문서](../../docs/ktcloud-phase1-scope.md)와 [팀 실행 가이드](../../docs/ktcloud-team-workflow.md)를 참고합니다.

## 공식 근거

- [@G 이용 방법·인증·Endpoint·호출 제한](https://cloud.kt.com/docs/open-api-guide/g/guide/how-to-use/)
- [Private Subnet·NIC API](https://cloud.kt.com/docs/open-api-guide/g/computing/private-subnet/)
- [공인 IP·포트포워딩·방화벽 API](https://cloud.kt.com/docs/open-api-guide/g/computing/networking/)
- [kt cloud 공식 VM 생성 예제(2021, 구 SDK 기반)](https://tech.ktcloud.com/entry/5분이면-따라하는-KT-Cloud-Open-API-활용-팁2)

확인일: 2026-09-18. 실제 지원은 현재 계정·Zone·상품의 작업별 응답으로 추가 검증해야 합니다.
