# Seoul EKS KMS 관리자 역할 사전 검증

- 기준: main `18cc518` + 본 PR의 공통 KMS 역할/Namespace metadata 보존 변경.
- 환경: AWS Seoul 조회/plan, Terraform 1.15.0, 기존 `02-cluster` backend와 default workspace.
- 이 문서는 사전 검증이며 IAM 역할 생성·권한 적용 완료 기록이 아님.

## 결과

| 검사 | 결과 |
| --- | --- |
| 기존 팀 그룹 조회 | 구성원 8명, 기존 AdministratorAccess 연결 확인 |
| 오프라인 계약/차트 검사 | 13개 PASS (KMS 계약 6개 + Namespace 3개 + Istio 배치 4개) |
| Terraform validate | PASS |
| 전체 Terraform plan | PASS, detailed exit 2: create 1 / update 3 / delete 0 |
| 앱 Namespace | no-op, labels/annotations의 before/after 동일 |
| 생성 예정 trust 검사 | 정확한 팀원 IAM ARN 8개, MFA=true, sts:AssumeRole만 허용 |
| IAM Access Analyzer ValidatePolicy | RESOURCE_POLICY / AWS::IAM::AssumeRolePolicyDocument, findings 0 |
| 원격 state | plan 전후 LastModified·ContentLength 동일, lock 해제 확인 |
| Apply | 미실행 |

## Plan 변경 목록

- 추가: `aws_iam_role.eks_kms_admin`
- 변경: `helm_release.istiod`, `helm_release.istio_ingressgateway`
  (이미 main에 있는 배치 PR의 미적용 변경)
- 변경: `module.eks_cluster.module.eks.module.kms.aws_kms_key.this[0]`
  (KMS 관리자 입력을 공통 역할 ARN으로 연결)

새 역할 ARN은 생성 후 확정되므로 이 최초 plan에서 KMS policy 전체 after 값은 unknown.
소스 계약 검사는 role ARN 전달을 확인하지만 실제 KeyAdministration policy와
팀원들의 유효 권한은 apply 후 다시 검증해야 함.

## Namespace 보존 보완

- 최초 검사에서는 추가 1/변경 4 중 Namespace metadata 제거가 포함돼 적용 보류했음.
- 두 고정 라벨을 명시하고 Argo 추적 annotation 키 하나만 ignore_changes로 분리한 뒤,
  재검증에서 Namespace가 no-op으로 바뀜. 단순히 metadata 전체를 무시하지 않음.
- 현재 GitOps Namespace의 두 라벨과 값 일치 확인. PSA restricted 라벨은 별도 GitOps 관리를 유지.
- 최신 검사에서 전체 plan complete=true/errored=false. 기존 metadata before/after 동일.

## 적용 승인 전 미검증

- 역할/KMS 정책/IAM 변경은 리뷰와 별도 적용 승인 필요.
- 실제 팀원 AssumeRole 성공, 비회원·MFA 없는 요청 거부, CloudTrail identity,
  서로 다른 실행자의 no-op KMS plan은 **NOT VERIFIED**.
- Access Analyzer 지적사항 0은 실제 접근 제어/수명주기 검증 PASS가 아님.
- 그룹 구성원은 plan 시점 snapshot이며 변경은 새 apply까지 trust에 반영되지 않음.

## 로컬 환경 처리

Provider 버전은 변경하지 않고 작업 복사본에만 Mac h1 체크섬을 추가해 검증.
검증용 checksum 변경은 PR에 포함하지 않음. 원본 로그/plan/state에는 민감정보가
포함될 수 있어 로컬 전용으로 보관하고 Git/채팅에는 원문을 공유하지 않음.
실제 사용자 이름, 계정 번호, 키/토큰, private key 값은 이 문서에 포함하지 않음.
