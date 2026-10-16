# AWS Tailscale Operator의 Terraform·Argo CD 자동 배포

## 목적과 현재 상태

새 EKS를 만들 때마다 사람이 SSH로 접속하거나 Operator 비밀번호를 입력하지 않도록 한다. Terraform은 EKS OIDC 신뢰 관계와 Argo CD Application을 만들고, Argo CD는 Operator·운영 화면을 배포한다. Operator는 1시간 수명의 서비스 계정 토큰으로 인증하며 장기 OAuth Secret을 만들지 않는다.

이 모듈과 실행 예시는 **준비한 코드**다. 기존 `environments/seoul/02-cluster`에서는 호출하지 않고 AWS에 plan/apply/destroy를 실행하지 않았다. 현재 저장소에는 AWS용 Argo CD 초기 배포·CI 연결이 없어, 전체 자동화가 연결된 상태는 아니다.

```mermaid
flowchart LR
    E[새 EKS 생성] --> B[Argo CD 초기 설치]
    E --> I[새 OIDC issuer]
    I --> F[Terraform: Tailscale 신뢰 관계]
    F --> A[Terraform: Argo CD Application]
    B --> A
    A --> O[Argo CD: Operator와 운영 화면 배포]
    O --> T[단기 토큰으로 기기 자동 등록]
```

## 팀 공통으로 최초 한 번 준비할 것

- Tailnet HTTPS와 아래 AWS 태그 소유 관계를 준비한다. Local 태그·OAuth와 분리한다.
- CI 전용 신뢰 자격 증명을 한 번 설정한다. `federated_keys` 쓰기로 EKS별 신뢰 관계를 관리하고 `devices:core` 쓰기로 AWS 기기를 정리할 수 있어야 한다. AWS Operator 태그와 그것이 소유하는 AWS 운영 화면 태그로 범위를 제한한다.
- GitHub Actions라면 `id-token: write`를 허용하고 `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_AUDIENCE`를 CI 설정에 저장한다. Provider와 정리 스크립트가 매 실행의 OIDC 토큰을 요청한다. 다른 CI는 매 실행의 토큰을 `TAILSCALE_IDENTITY_TOKEN`으로 전달한다. 기존 CI OAuth 방식도 환경변수로 지원하지만 Local 자격 증명은 재사용하지 않는다.
- `TF_VAR_tailnet_dns_suffix`에 현재 Tailnet DNS 도메인을 저장한다. 비밀값이 아니며 삭제 대상 확인에 사용한다.
- CI 실행기는 EKS API에 접근 가능한 기존 네트워크와 EKS 권한을 가져야 한다. 최초 단계에서는 아직 설치하지 않은 Operator 자신을 통해 접속할 수 없다.

```json
"tagOwners": {
  "tag:labbit-aws-operator": ["autogroup:admin"],
  "tag:labbit-aws-ops-ui": ["tag:labbit-aws-operator"]
}
```

위 태그를 기존 정책에 추가하며 전체 Tailnet 정책을 예시로 대체하지 않는다. CI 신뢰는 허용할 저장소·배포 환경을 정확히 지정한다. 최초 신뢰 설정 이후에는 각 클러스터에서 비밀번호를 입력하지 않는다.

## 자동 생성 순서

1. 기존 절차로 네트워크·EKS를 생성한다.
2. Argo CD와 Application CRD를 먼저 설치한다. **현재 팀 배포 흐름에 추가해야 하는 선행 작업**이다. Kubernetes Provider가 plan 때 CRD를 조회하므로 EKS·Argo CD가 없는 상태에서 이 모듈을 최초 plan에 합치지 않는다.
3. `aws/terraform/examples/tailscale-operator-gitops`처럼 이번 EKS의 `identity.oidc.issuer`를 모듈에 전달한다.
4. Terraform이 생성한 client ID·audience를 Argo CD Helm parameter에 자동 전달한다. 식별자이며 장기 비밀값이 아니다.
5. Argo CD가 공식 차트 `1.104.1`과 AWS values로 Operator를 배포한다. Kubernetes API 서버 프록시는 꺼져 있다.
6. AWS Argo CD·Grafana Service를 준비한 뒤 CI의 `enable_ops_ui`를 true로 실행하면 운영 화면도 자동 관리한다. 예상 이름은 `argocd/argocd-server`의 Pod selector와 `observability/kube-prometheus-stack-grafana:80`이다. 플랫폼 담당자가 다른 이름을 사용하면 Manifest를 먼저 맞춘다.

대응하는 `labbit-gitops` 파일도 리뷰·병합되어 있어야 한다. Local root-app을 AWS에 그대로 복사하면 Local 노드 선택·스토리지·OAuth가 적용되므로 사용하지 않는다. 이 코드 자체가 기존 AWS bootstrap을 완성하는 것은 아니다.

EKS의 공개 OIDC discovery/JWKS는 토큰 공개키 검증용 별도 endpoint다. 이를 위해 EKS API 접근 범위를 넓히거나 Local API를 공개하지 않는다. 기존 outbound 경로로 Tailscale API·DERP에 접근해야 한다. 이 모듈은 NAT·VPC endpoint·EC2·LoadBalancer·Secrets Manager를 생성하지 않는다.

## 삭제와 기기 누적 방지

**CI는 이 모듈의 destroy 성공 후 EKS·네트워크 destroy를 실행해야 한다.** 별도 state의 EKS만 먼저 삭제하면 Kubernetes finalizer와 정리를 보장할 수 없다.

모듈 의존 관계가 다음 순서를 유지한다.

1. 운영 화면 Application을 삭제하고 Argo CD foreground finalizer로 프록시 정리를 기다린다.
2. Operator Application을 삭제한다.
3. CI의 `cleanup-tailnet.py --apply`가 남은 AWS 기기를 정리한다.
4. EKS용 Tailscale OIDC 신뢰 관계를 삭제한다.
5. 상위 CI가 EKS·네트워크를 삭제한다. 앞 단계 실패 시 다음 destroy로 진행하지 않는다.

정리 스크립트는 AWS 전용 태그·허용한 호스트 이름·지정한 Tailnet 도메인이 모두 맞는 기기만 대상으로 한다. Local 태그가 섞이거나 예상하지 않은 기기가 있으면 실패한다. 직접 실행 시 기본은 조회 모드이며 `--apply`가 있어야 삭제한다. 비밀값이나 HTTP 오류 응답 원문은 출력하지 않는다. GitHub Actions OIDC 또는 CI에서 공급한 단기 토큰을 지원하며 Terraform state에 인증값을 저장하지 않는다.

## 검증과 남은 연결

Terraform fmt·init(backend=false)·validate로 Provider 스키마를 확인하고, 삭제 경계·조회 모드·민감값 출력 방지를 실제 API 없는 단위 테스트로 확인한다. 실제 기기 삭제, EKS OIDC 교환, 신규 Argo CD 초기 부팅, 재생성·destroy는 AWS 재배포 시 통합 검증해야 한다.

아직 기존 CI에 자동 생성·삭제 순서를 연결하지 않았고 AWS Argo CD·Grafana bootstrap도 기존 코드에 없다. 이 연결과 통합 검증 전에는 전체 자동화 완료로 보고하지 않는다. 장기 저장소 하나에 비밀번호를 매번 새로 만드는 구조는 사용하지 않는다.

참고: [Operator OIDC](https://tailscale.com/docs/kubernetes-operator/manage-and-configure/workload-identity-federation), [공식 Terraform 리소스](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/resources/federated_identity), [Provider 인증](https://tailscale.com/docs/integrations/terraform-provider), [EKS 서비스 계정 OIDC](https://aws.amazon.com/blogs/containers/diving-into-iam-roles-for-service-accounts/).
