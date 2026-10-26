# Seoul EKS KMS 공통 관리자 역할 — LBT-55 follow-up

## 목적과 범위

EKS 모듈은 `kms_key_administrators`가 비어 있으면 Terraform 실행 identity를
관리자로 사용한다. 서로 다른 팀원이 plan할 때 관리자 Principal이 바뀌는 것을
방지하기 위해 서울 EKS 키의 관리자를 `labbit-seoul-kms-admin` 역할로 고정한다.

- 기존 `infra-admin-group`의 IAM 사용자 전체를 조회해 trust의 ARN 목록으로 지정.
- `aws:PrincipalArn` 정확한 ARN 비교 및 `aws:MultiFactorAuthPresent = true` 모두 필요.
- 해당 그룹/사용자/AdministratorAccess 정책의 소유권은 기존 global/iam에 유지.
- 최대 역할 세션 1시간. 공용 사용자·장기 Access Key·비밀번호 공유를 만들지 않음.
- 역할에 AWS AdministratorAccess 또는 전 계정 KMS 관리 정책을 붙이지 않음.
  같은 계정의 해당 EKS 키 정책 `KeyAdministration` statement에서 권한 부여.
- 키의 암호화/복호화 사용자, EKS cluster role, default 계정 위임 정책은 유지.
- 앱 Namespace의 `name: labbit`, `istio-injection: enabled`를 GitOps와 같은 값으로 명시.
  Argo 추적 annotation 하나만 외부 소유로 유지하며 labels/annotations 전체를 무시하지 않음.
  PSA 라벨은 기존 GitOps 관리를 유지한다. 두 저장소의 고정 라벨을 바꿀 때 함께 조율한다.
- Istio/Argo 설치 설정, 다른 리전/키는 이 변경 범위 밖.

키 관리자에게는 정책 변경·비활성화·삭제 예약 같은 강한 권한이 있으므로
팀원 전체에 허용하는 선택을 IAM/인프라 담당자가 리뷰해야 한다.
이 역할은 EKS/AWS 전체를 관리하는 Terraform 실행 역할이 아니다.

## 중요한 한계

현재 그룹 구성원은 AdministratorAccess를 이미 갖고 있다. 기존 키 정책의
계정 IAM 위임도 유지하므로 **모든 키 관리 작업이 반드시 이 역할로만 가능하도록
강제하는 보안 경계가 아니다.** 기존 관리자 권한 축소/SCP/명시적 Deny는 범위 밖.
이 변경의 목적은 공통 관리 경로와 안정된 Principal이며 권한 최소화 완료를 뜻하지 않는다.

IAM group ARN을 role trust Principal로 쓰지 않는다. Terraform이 group 구성원의
ARN을 trust에 기록하므로, 구성원 변경은 새 plan/apply까지 역할 trust에 반영되지 않는다.
퇴사/권한 회수 시 기존 identity 권한 및 발급 세션의 회수도 별도 확인한다.
MFA 등록 여부와 실제 요청의 MFA context는 다르다. MFA가 확인되지 않는 세션은
거부되며, 테스트 실패를 이유로 MFA 조건을 제거하지 않는다.

## 검증과 배포

1. 실제 group 구성원이 승인된 팀원 전체인지 확인. 빈 그룹이면 precondition으로 중단.
2. 별도 작업 폴더·동일 backend/default workspace에서 전체 plan 확인.
   IAM 역할 추가 및 EKS KMS 관리자 정책 변경 외 변경을 모두 별도 리뷰한다.
3. trust policy를 IAM Access Analyzer `ValidatePolicy`로 문법/정책 검사.
   이 검사는 실제 AssumeRole/MFA 거부/키 관리 동작의 증거가 아니다.
4. Namespace가 no-op이고 라벨/추적 정보가 plan에서 그대로 유지되는지 확인.
   이 PR의 metadata 보존 코드가 누락된 revision으로 apply하지 않는다.
5. 권한/배포 담당자 승인 후에만 apply. 새 역할이 먼저 생성되고 키 정책에 추가되도록
   Terraform의 역할 ARN 참조 의존성을 사용한다. KMS lockout safety check를 우회하지 않는다.
6. 적용 후 승인된 팀원들이 각자 MFA로 로그인하고 Switch Role/AssumeRole 검증.
   비회원·MFA 없는 세션은 거부되는지 확인. 인증 코드/키/STS 토큰은 채팅·Git에 남기지 않는다.
7. 읽기 전용 KMS 조회와 CloudTrail의 실제 assumed-role identity 확인.
   키 비활성화·삭제 예약 같은 파괴적 관리 작업은 시험하지 않는다.
8. 서로 다른 승인된 실행자의 전체 plan에서 KeyAdministration이 개인 ARN으로
   돌아가지 않는지 확인. 소스·정적 검증만으로 이 runtime 검증을 완료 처리하지 않는다.

Role ARN은 승인 후 `eks_kms_admin_role_arn` output에서 확인 가능.
CLI에서 AssumeRole 성공 여부만 확인하려면 `--query AssumedRoleUser.Arn`을 사용하고
전체 STS 응답(임시 자격정보 포함)을 출력하지 않는다. 본인 MFA 입력은 로컬에서만 수행.
역할 활성화 전에는 현재 개인 관리자 Principal을 임의 제거/수정하지 않는다.

## 오프라인 계약 검사

기존 `tests/requirements-scheduling.txt`를 별도 가상환경에 설치한 후:

```bash
python -m unittest discover -s tests -p 'test_kms_admin.py' -v
```

그룹 조회만 하는지, trust의 회원 제한·MFA·세션, EKS 모듈 전달을 검사한다.
실계정 권한 부여나 AWS API 호출은 하지 않는다.

## 복구와 수명주기

문제가 있으면 역할을 유지한 채 팀이 승인한 기존 관리자 Principal로 키 정책을 먼저
복구한다. fallback default 계정 위임을 보존하고, 키 정책에서 역할 참조를 제거하기
전 역할을 삭제하지 않는다. 클러스터 삭제 후 KMS 키가 삭제 예약/유지 상태인지까지
확인하고 역할 정리 여부를 결정한다. 개인 CLI identity fallback으로 되돌리는 단순
Git revert는 실행자에 따라 관리자가 다시 변할 수 있으므로 복구 절차로 자동 실행하지 않는다.

## 공식 참고

- [여러 IAM 주체의 KMS 접근](https://docs.aws.amazon.com/kms/latest/developerguide/iam-policies.html#iam-policies-multiple-principals)
- [MFA API 접근 조건](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_mfa_configure-api-require.html)
- [Trust policy와 PrincipalArn](https://aws.amazon.com/blogs/security/how-to-use-trust-policies-with-iam-roles/)
