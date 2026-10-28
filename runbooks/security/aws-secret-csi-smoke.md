# AWS Secret CSI 파일 주입 스모크 검증

관련 작업: [LBT-62](https://samsunglions.atlassian.net/browse/LBT-62), [LBT-98](https://samsunglions.atlassian.net/browse/LBT-98)

## 검증 대상

`labbit` 네임스페이스의 `labbit-app-sa`에 연결된 EKS Pod Identity로 Secrets Manager의
`labbit/seoul/rds-dsn`을 읽고, 스모크 Pod의 파일 `/mnt/secrets/database-dsn`으로
마운트한다. 실제 앱 배포에서는 Local과 AWS에서 동일한 파일 경로를 확정해
`LABBIT_DATABASE_DSN_FILE`로 전달한다. DSN 값 자체는 환경변수, 로그, 터미널 출력에
넣지 않는다.

AWS Terraform의 Pod Identity association, EKS Pod Identity Agent, Secrets Store CSI
Driver와 AWS Provider(ASCP), `labbit` 네임스페이스 및 `labbit-app-sa`가 준비된 뒤
아래 스모크를 실행한다. SecretProviderClass의 `usePodIdentity: "true"`는 ASCP가
기본값인 IRSA 대신 Pod Identity를 사용하도록 명시한다.

## 실행

저장소의 [`aws-secret-csi-smoke.yaml`](../manifests/aws-secret-csi-smoke.yaml)은
SecretProviderClass와 짧게 실행되는 Pod를 정의한다. Pod는 파일이 비어 있지 않고
읽을 수 있는지만 검사하며 **DSN 원문을 출력하지 않는다**.

```bash
kubectl -n labbit get serviceaccount labbit-app-sa
kubectl apply -f runbooks/manifests/aws-secret-csi-smoke.yaml
kubectl -n labbit wait --for=condition=Ready pod/secret-smoke-test-pod --timeout=120s
kubectl -n labbit logs pod/secret-smoke-test-pod
```

로그에는 `DSN file readable`만 보여야 한다. Pod가 Ready가 되지 않으면
`kubectl -n labbit describe pod secret-smoke-test-pod`의 Event를 확인한다. Secret
값을 화면에 출력하는 명령이나 디버그 로그는 증거로 남기지 않는다.

검증 후 두 리소스를 정리한다.

```bash
kubectl delete -f runbooks/manifests/aws-secret-csi-smoke.yaml
```

이 스모크는 **허가된 ServiceAccount의 파일 마운트**만 확인한다. 실제 비인가
ServiceAccount의 접근 거부, 앱의 DB 연결 및 Secret 회전은 AWS1 보안 통합에서
별도로 검증한다.
