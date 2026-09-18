# kt cloud 1차 환경 — 자동화 범위와 도구 경계

**팀 공유용 범위 제안 · 2026-09-18 · 실제 API Key 호출 테스트 성공 기록 있음**

실제 API Key를 사용한 호출 테스트에 성공했으며 [PR #1](https://github.com/ktcloud4-SL/labbit-infra/pull/1)에 결과를 기록했습니다. 구체 API명·Zone·VM/네트워크 생성·접속·삭제의 작업별 범위는 [검증 기록](../templates/ktcloud-g/TEST_RESULTS.md)을 따릅니다. 전체 API를 검증했다고 확대하지 않습니다.

이 문서는 1차 kt cloud 테스트환경에서 무엇을 어떤 도구로 수행할지 제안합니다. 기존 역할 분담·확정 설계를 대체하지 않습니다. 정책·역할·우선순위 합의는 Confluence, 코드·실행 명령·테스트는 이 저장소, 담당자·진행 상태는 Jira에서 관리합니다. 구체적인 팀 실행 절차는 [GUI/Python 선택과 프로비저닝 가이드](ktcloud-team-workflow.md)를 참고합니다.

## 1. 목적과 경계

목적은 AWS 서비스를 kt cloud에서 그대로 복제하는 것이 아니라, Kubernetes 기반 SaaS의 실행·배포·관측·부하·복원 절차를 먼저 검증하는 것입니다. 고객 OpenStack 구축·Connector 구현·Lab VM 제어는 기존 개발팀 범위이며, 이 저장소의 Python 도구는 **우리 SaaS 테스트환경의 kt cloud 자원**을 준비하기 위한 운영 도구입니다. Connector 제품 코드와 섞지 않습니다.

최상위 설계: [플랫폼 설계](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6520866). 앱의 실행 포트·Probe 의미·종료 계약은 [rabbit-app/runtime](https://github.com/ktcloud4-SL/rabbit-app/tree/main/runtime)을 소비하고 이 문서에서 다시 정의하지 않습니다.

## 2. 도구별 범위 제안

| 계층 | 사용할 수단 | 수행할 일 | 포함하지 않을 일 |
|---|---|---|---|
| 계정·사용 준비 | 콘솔/계정 관리자 | API Key 준비, Zone·권한·상품·비용 확인 | 모든 계정/행정 절차가 API로 지원된다고 단정하지 않음 |
| kt cloud 기반 자원 | Python Open API + 콘솔 병행 | VM, 사설망, NIC, 공인 IP, 포트포워딩; 디스크·방화벽 추가 자동화는 후속 | OS 설정, Kubernetes 앱 배포, 자체 Terraform 엔진 개발 |
| VM 최초 부팅 | cloud-init/user-data 선택 | 최초 SSH/관리 접근·최소 bootstrap | 지속적인 구성관리 전체; 이번 템플릿에는 user-data 미포함 |
| VM 내부 구성 | Ansible | OS 네트워크·라우팅, SSH/방화벽, 디스크 마운트, containerd·Kubernetes 설치 | kt cloud의 포트포워딩을 OS 방화벽과 혼동하지 않음 |
| Kubernetes 컴포넌트·앱 | Helm + Argo CD | 앱·관측·정책의 선언적 배포와 환경별 values | 같은 리소스를 Terraform/Python으로 동시에 변경하지 않음 |
| CI·이미지 | 기존 GitHub Actions + Registry 구성 | 빌드·테스트·이미지 스캔·버전 식별 | Registry를 이번 문서만으로 교체/확정하지 않음 |
| AWS 최종 환경 | Terraform AWS Provider + 기존 공통 배포 정의 | AWS VPC/EKS/IAM/RDS/LB 등, AWS 전용 연동 검증 | kt cloud 호환성 시험으로 AWS 검증을 대체하지 않음 |

초기에는 GUI로 상품·설정과 현재 자원을 확인하고, 검증된 반복 작업부터 Python으로 수행합니다. 기존 자원을 코드화 목적으로 삭제·재생성하지 않습니다. 코드 미구현 작업과 정리는 콘솔로 처리하되 실제 변경·반납 결과를 기록합니다. 이는 현재 템플릿의 범위에 따른 선택이며 해당 기능이 GUI 전용이라는 뜻이 아닙니다.

Ansible은 파일·서비스 설정의 반복 적용을 책임지고, cloud-init은 최초 준비에 제한하는 안입니다. 같은 설정을 두 도구에서 서로 덮어쓰지 않습니다. Ansible 플레이북·Helm 구성은 이번 코드 제출에 포함되지 않았습니다.

Terraform의 kt cloud 전용 Provider 지원과 generic CloudStack Provider 호환은 검증되지 않았습니다. 따라서 **불가능하다고 단정하지도, 가능하다고 전제하지도 않고** 1차 환경에서는 공식 @G Open API 기반 예제를 사용합니다. 현재 구현은 공식 SDK가 아닌 자체 HTTP 클라이언트입니다.

## 3. API 지원 범위와 이번 코드 구현 범위를 분리

| 작업 | 공식 API 문서 | 이번 템플릿 |
|---|---|---|
| VM 생성·조회/Job 확인 | 있음 | 포함 |
| Private Subnet 생성 | `createNetwork` | 포함 |
| 기존 VM의 사설망 NIC 추가 | `addNicToVirtualMachine` | 포함 |
| Public IP 할당 | `associateIpAddress` | 포함 |
| SSH 단일 포트포워딩 | `createPortForwardingRule` | 명시적 Source CIDR 필수로 포함 |
| 삭제·해제·별도 방화벽·디스크 | 관련 API 있음 | 미포함; 필요 시 개별 검토 |
| LB·NAS·WAF 등 | 서비스별 별도 Endpoint/규격 | 미포함; 현재 상품별 확인 필요 |
| 환경 전체 desired-state 관리 | 단순 API 예제와 다른 요구 | 미구현 |

@G 인증/Endpoint와 요청 필드는 공식 문서 [1][2][3]에 근거합니다. Private Subnet은 임의 CIDR이 아니라 `ipcount`를 요청합니다. 포트포워딩은 기본 설정에서 방화벽 변경도 동반할 수 있으므로 허용 Source CIDR과 기존 규칙을 검토합니다. 실제 VM NIC/OS 경로와 연결 상태는 생성 응답만으로 보장되지 않습니다.

## 4. 단계별 검증 순서

1. 실행자·계정·Zone·비용·정리계획을 확인하고 API 인증 정보를 안전하게 준비합니다.
2. Zone·상품·현재 VM·공인 IP를 조회합니다. 기존 자원 재사용 여부를 먼저 확인합니다.
3. 로컬 테스트와 요청 미리보기를 실행하고 입력을 리뷰합니다.
4. 폐기 가능한 VM 한 대와 필요한 사설망·NIC·접속 규칙만 한 건씩 실행합니다.
5. Job ID와 자원 ID를 기록하고 실제 NIC·라우팅·SSH 연결과 접근 차단을 확인합니다.
6. 확인된 주소를 안전한 Ansible inventory에 반영해 서버 내부를 구성합니다.
7. Runtime Contract를 반영한 Helm/GitOps 배포·관측·부하검증을 진행합니다.
8. 시험 종료 시 콘솔에서 생성 자원과 연결 해제·삭제/반납 결과를 대조합니다.

자동화 도구가 한 번 실행됐다는 것보다, 재실행·중단 시 무엇이 남고 어떻게 확인할지 설명할 수 있어야 합니다. 현재 receipt는 실행 기록일 뿐이며 중복 생성·리소스 drift를 전역적으로 방지하지 않습니다.

## 5. 네트워크 경계

`관리자 공인 IP → 공인 IP:2222 → VM:22`와 같은 클라우드 포트포워딩은 Python/콘솔 범위입니다. VM 내부의 sshd, Guest 방화벽, 사설 NIC·라우팅은 Ansible 범위입니다. Kubernetes Service/Ingress/Gateway 경로는 Helm/GitOps 범위입니다.

SSH는 관리자 공인 IP /32 또는 승인된 VPN 대역으로 제한합니다. Kubernetes 제어면·노드 포트를 SSH 예제처럼 인터넷에 공개하지 않습니다. 추가 사설 NIC는 기본 경로를 바꾸거나 기존 접근을 끊을 수 있으므로 콘솔 복구 접근을 확보한 뒤 시험합니다. Pod/Service CIDR과 kt cloud·고객 OpenStack 대역 충돌은 클러스터 구성 전에 확인합니다.

## 6. 기존 역할 분담을 유지하는 협업 제안

| 영역 | 협업 방식 |
|---|---|
| kt cloud 자원·네트워크 | A 중심 검토·실행. 이 템플릿 작성만으로 C가 자원 소유권을 가져오지 않음 |
| OS/Kubernetes bootstrap | 기존 구축 담당과 A/B가 협의; 이 문서에서 새 담당자를 확정하지 않음 |
| CI·이미지·Helm·Argo CD·Pod 배치·Istio | B의 기존 책임 유지 |
| 메트릭·자원 튜닝·부하·HPA/용량 검증 | C의 기존 책임 유지. Probe·정상 종료 검증은 개발/B와 공동 |
| K8s 보안·로그·백업/복원 | D의 기존 책임 유지. 네트워크 허용 정책은 A/D와 검토 |
| 앱/Connector·OpenStack·계측 Handler | 개발팀의 기존 책임 유지 |

## 7. 1차 완료와 AWS 재검증

kt cloud에서는 반복 배포, Runtime Probe·종료 조건, 자원 부하, HTTP/WSS 경로, 메트릭/로그/알림, 백업을 다른 인스턴스에 복원하는 기능 검증을 우선합니다. 현재 범위에 없는 Connector raw telemetry push는 자동 추가하지 않습니다.

AWS에서는 EKS/VPC CNI/IAM, AWS LB/WAF/ACM, EBS CSI/S3 접근, RDS Multi-AZ/Cross-Region/PITR, Karpenter의 EC2 프로비저닝과 실제 AZ/Region DR을 따로 검증합니다. kt cloud 테스트를 AWS 고가용성·성능·RTO/RPO 달성 증거로 사용하지 않습니다.

## 8. 안전·검증 상태

변경 CLI의 기본값은 요청 미리보기이며 `--execute`에서만 실제 요청합니다. 실제 실행은 과금·네트워크 변경이 생길 수 있습니다. API 응답 유실 시 자동 재전송/전체 rollback/삭제를 하지 않습니다. API Key·서명 URL·raw 응답·Terminal 본문·실제 inventory는 Git/로그에 남기지 않습니다.

공식 문서는 계정의 API를 1초당 1건 이하로 호출하도록 안내합니다. 코드 limiter는 클라이언트 하나에만 적용되므로 여러 실행자/CI는 팀 차원에서 직렬화해야 합니다. 실제 API Key를 사용한 호출 테스트 성공은 PR #1에 기록되어 있습니다. 로컬 모의 테스트와 개별 자원 작업의 실계정 검증 범위는 [TEST_RESULTS.md](../templates/ktcloud-g/TEST_RESULTS.md)를 따릅니다.

## 참고 원본

[1] [kt cloud @G 이용 방법](https://cloud.kt.com/docs/open-api-guide/g/guide/how-to-use/)

[2] [Private Subnet·NIC API](https://cloud.kt.com/docs/open-api-guide/g/computing/private-subnet/)

[3] [Networking API](https://cloud.kt.com/docs/open-api-guide/g/computing/networking/)

[4] [Ansible Playbook 소개](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_intro.html)

상위 Confluence의 확정 정책 변경은 별도 합의가 필요합니다. 이 문서는 구현 범위 제안이며 팀의 승인이나 개별 작업의 실계정 성공을 대신하지 않습니다.
