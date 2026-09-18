# Labbit Infrastructure

Labbit 플랫폼 인프라·운영 설정 저장소입니다.

## 먼저 읽기

- [kt cloud 1차 환경 자동화 범위·도구 경계](docs/ktcloud-phase1-scope.md)
- [kt cloud @G Python 템플릿과 실행법](templates/ktcloud-g/README.md)
- 앱 실행 인터페이스의 원본: [rabbit-app/runtime](https://github.com/ktcloud4-SL/rabbit-app/tree/main/runtime)

**현재 상태: 팀 검토용 템플릿.** 로컬 모의 테스트만 수행했으며 실제 kt cloud API 인증·자원 생성·연결은 검증하지 않았습니다. 코드 등록은 팀의 아키텍처 확정이나 배포 완료를 의미하지 않습니다.

## 관리 경계 제안

| 영역 | 수단 | 이번 제출 상태 |
|---|---|---|
| kt cloud 자원 | Python Open API, 필요 시 콘솔 | @G VM·사설망·NIC·공인 IP·포트포워딩 예제 |
| VM 내부 OS·Kubernetes | Ansible, 초기 부팅은 선택적으로 cloud-init | 사용 범위만 제안; 플레이북은 미포함 |
| Kubernetes 앱·플랫폼 컴포넌트 | Helm + Argo CD | 기존 B/C/D 책임 유지; 배포 정의는 후속 |
| AWS 기반 자원 | Terraform AWS Provider | AWS 단계; 이번 제출에 코드 없음 |

같은 자원의 설정을 Python/Ansible/Terraform/Argo CD에서 중복 관리하지 않습니다. 단계별 담당자가 검토하고 실제 환경의 최종 설정 원본을 정합니다.

API Key·Secret Key, 실제 환경 설정, 개인키, Job/자원 기록은 Git에 커밋하지 않습니다. 클라우드 생성·변경·삭제는 검토와 별도 실행 승인을 거쳐 수행합니다.
