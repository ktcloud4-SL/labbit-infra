# Labbit Infrastructure

Labbit 플랫폼 인프라·운영 설정 저장소입니다.

## 먼저 읽기

- [kt cloud 1차 환경 자동화 범위·도구 경계](docs/ktcloud-phase1-scope.md)
- [팀 실행 가이드 — GUI/Python 선택과 프로비저닝 절차](docs/ktcloud-team-workflow.md)
- [kt cloud @G Python 템플릿과 실행법](templates/ktcloud-g/README.md)
- [검증 기록 — 실제 API Key 테스트와 작업별 확인 범위](templates/ktcloud-g/TEST_RESULTS.md)
- [Confluence 팀 공유 가이드](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/13402123)
- 앱 실행 인터페이스의 원본: [rabbit-app/runtime](https://github.com/ktcloud4-SL/rabbit-app/tree/main/runtime)

**현재 상태: 팀 공유 템플릿 / 실제 API Key 호출 테스트 성공 기록 있음 / 공식 SDK 아님.** 최초 템플릿은 [PR #1](https://github.com/ktcloud4-SL/labbit-infra/pull/1)로 main에 병합되었습니다. 실제 API Key를 사용한 호출 테스트 성공 기록을 반영합니다. 구체적인 API명·Zone·자원 생성·연결·삭제의 작업별 검증 범위는 아직 기록이 없어 전체 지원을 보장하지 않습니다. 로컬 모의 테스트와 실계정 테스트의 근거는 TEST_RESULTS.md에서 구분합니다. 코드 등록은 팀의 아키텍처 확정이나 전체 환경 구축 완료를 의미하지 않습니다.

## 관리 경계 제안

| 영역 | 수단 | 현재 범위 |
|---|---|---|
| kt cloud 자원 | Python Open API + 콘솔 | @G VM·사설망·NIC·공인 IP·포트포워딩 예제; 작업별 확인 후 사용 |
| VM 내부 OS·Kubernetes | Ansible, 초기 부팅은 선택적으로 cloud-init | 사용 범위만 제안; 플레이북은 미포함 |
| Kubernetes 앱·플랫폼 컴포넌트 | Helm + Argo CD | 기존 B/C/D 책임 유지; 배포 정의는 후속 |
| AWS 기반 자원 | Terraform AWS Provider | AWS 단계; 이번 제출에 코드 없음 |

초기에는 기존 자원·일회성 설정·미구현 작업·정리는 콘솔로 처리하고, 반복되거나 재현이 필요한 작업부터 Python으로 확장합니다. 이미 만든 자원을 코드화 목적으로 다시 만들지 않습니다. **현재 Python 도구는 설정 비교/수정/삭제를 자동 조정하는 Terraform 대체 엔진이 아닙니다.**

같은 자원의 설정을 Python/Ansible/Terraform/Argo CD에서 중복 관리하지 않습니다. 공통 코드와 변경 의도는 Git으로 리뷰하고, 승인된 실행자가 한 번에 한 작업씩 수행합니다. GUI로 변경한 내용도 변경 기록에 남깁니다. merge/push만으로 클라우드 자원이 생성되게 하지 않습니다.

API Key·Secret Key, 실제 환경 설정, 개인키, Job/자원 기록은 Git에 커밋하지 않습니다. 클라우드 생성·변경·삭제는 검토와 별도 실행 승인을 거쳐 수행합니다.
