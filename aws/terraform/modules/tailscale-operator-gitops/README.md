# AWS EKS Tailscale Operator: Terraform → Argo CD

## 실행 순서

1. 팀 관리자가 Tailnet 정책에 `tag:labbit-aws-operator`와 `tag:labbit-aws-ops-ui`를 준비하고, Terraform 실행자에게 `federated_keys` 쓰기 권한이 있는 Tailscale 신뢰 자격 증명을 **최초 한 번** 제공한다. GitHub Actions OIDC 또는 Tailscale OAuth client 환경변수를 사용할 수 있다. Local Operator의 자격 증명은 재사용하지 않는다.
2. 기존 순서대로 Seoul `01-network`, `02-cluster`를 `terraform apply`한다. `02-cluster`가 EKS와 **그 클러스터의** OIDC issuer에 연결된 Tailscale federated identity를 생성한다. Argo CD는 이 시점에 없어도 된다. AWS IAM OIDC provider는 EKS 모듈의 IRSA 설정이 만든다. 이것과 Tailscale의 OIDC 신뢰 관계는 서로 다른 리소스다.
3. Argo CD 담당자가 EKS에 Argo CD를 설치한다. `Application` CRD, `argocd` namespace, multi-source Application 기능(Argo CD 2.6+)이 있어야 한다.
4. 담당자의 설치 자동화 마지막 단계에서 `02-cluster` 디렉터리의 `python bootstrap-argocd.py --apply`를 실행한다. 스크립트는 Terraform state의 client ID·audience와 현재 `kubectl` EKS endpoint를 확인하고 Tailscale Operator Application을 만든다. 이후 Operator Helm 리소스와 Pod는 Argo CD가 동기화한다. `--apply` 없이 실행하면 생성될 Application을 확인만 한다.
5. AWS의 `argocd-server`와 Grafana Service가 준비되면 같은 스크립트에 `--with-ops-ui --apply`를 붙여 두 운영 화면의 Tailnet Ingress Application도 만든다.

```mermaid
flowchart LR
    T[Terraform 01-network, 02-cluster apply] --> E[EKS와 OIDC issuer]
    E --> F[Tailscale federated identity]
    F --> A[Argo CD 설치]
    A --> B[bootstrap-argocd.py --apply]
    B --> O[Argo CD: Operator 동기화]
    O --> U[선택: 운영 화면 Ingress 동기화]
```

**Terraform apply와 Argo CD 설치만으로는 완료되지 않는다.** 차트의 `oauth.clientId`와 `oauth.audience`는 이번 EKS issuer로 Terraform이 생성한 값이다. 정적 GitOps values에 미리 적을 수 없으므로 4번 bootstrap 호출이 필요하다. 이를 Argo CD 설치 파이프라인 마지막 단계에 넣으면 재생성 때마다 AWS 콘솔에서 값을 옮길 필요는 없다. 현재 저장소에는 그 설치 파이프라인이 없으며 이 연결은 Argo CD 담당자가 해야 한다.

Terraform 실행자의 Tailscale 권한 설정이 없으면 `02-cluster` 전체 apply가 실패한다. 이 권한은 Argo CD가 만드는 것이 아니며, 아무 사전 준비 없는 계정에서 Terraform만 실행해 자동으로 얻을 수도 없다. AWS 권한, Terraform backend 접근, `whitelist_ips`, 네트워크 state, DNS/ACM 설정도 기존 `02-cluster`의 선행 조건이다. 최초 Tailscale 신뢰 자격 증명을 만드는 사람은 허용할 CI 저장소와 환경을 제한해야 한다.

Tailnet 정책에는 기존 규칙을 유지한 채 다음 소유 관계를 추가한다.

```json
"tagOwners": {
  "tag:labbit-aws-operator": ["autogroup:admin"],
  "tag:labbit-aws-ops-ui": ["tag:labbit-aws-operator"]
}
```

Operator identity의 subject는 `system:serviceaccount:tailscale:operator`이다. Operator는 장기 OAuth Secret 대신 1시간 수명의 서비스 계정 토큰을 사용한다. EKS issuer의 공개 discovery/JWKS와 Pod의 Tailscale API·DERP outbound 접근이 가능해야 한다. EKS API endpoint를 Tailscale 때문에 추가 공개할 필요는 없다.

## 삭제와 재생성

Argo CD가 살아 있는 동안 운영 화면 Application을 먼저 삭제하고 프록시 삭제를 확인한 다음 Operator Application을 삭제한다. 그 뒤 Tailnet에서 **현재 클러스터의** 잔여 AWS 기기를 확인하고 `02-cluster terraform destroy`를 진행한다. 동일 태그·호스트명을 쓰는 신구 EKS가 동시에 존재할 수 있어, 이전 PR의 태그/호스트명만으로 전체 기기를 자동 삭제하는 destroy provisioner는 제거했다. Terraform destroy 단독 실행으로 Tailnet 기기 정리까지 보장하지 않는다. 이 삭제 절차는 아직 CI에 연결되지 않았다.

## 검증 상태

Terraform 정적 검증 및 bootstrap 스크립트 단위 검증은 PR에서 수행할 수 있다. 실제 AWS apply, Argo CD 동기화, Tailscale 토큰 교환, Grafana Service, destroy 순서는 EKS 접근 권한과 운영 환경이 있어야 통합 검증할 수 있다. 검증 전에는 자동 배포 완료로 간주하지 않는다.

참고: [Tailscale Operator workload identity](https://tailscale.com/docs/kubernetes-operator/manage-and-configure/workload-identity-federation), [Tailscale Terraform resource](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/resources/federated_identity), [Provider 인증](https://tailscale.com/docs/integrations/terraform-provider).
