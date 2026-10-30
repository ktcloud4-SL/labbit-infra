# Osaka 선행 자원 — 비배포 준비

별도 state `osaka/prerequisites/terraform.tfstate`. 기존 서울 코드의 계정/Pod Identity 패턴을 사용하며 Warm Standby 전략을 따른다. 현재 **적용하지 않았다**.

전용 EKS bootstrap 관리자 역할, 용도별 Osaka KMS 2개, DSN Secret **metadata만**, DNS 검증 ACM 요청, REGIONAL WAF를 준비한다. role trust는 명시한 같은 계정 IAM principal만 허용한다. role의 AWS identity policy는 해당 Osaka cluster DescribeCluster이며, Kubernetes cluster-admin은 foundation access entry에서 부여한다. KMS policy는 account delegation과 그 안정적인 관리 역할을 유지한다. 실제 assume/grant/서비스 권한은 AWS 적용 후 검증 대상이다.

Secret version/DSN 원문, DNS record/Hosted Zone, ACM validation 완료 resource, DB Promote, 앱/Argo auto-sync를 생성하지 않는다. WAF는 초기 `count`가 기본값이다. `block`을 선택하면 별도의 `waf_enforcement_approval_reference`가 필요하다. 참조 문자열은 실제 승인 여부를 검증하는 기능이 아니며, 승인된 변경 절차로만 입력한다. WAF Count는 공격 차단이나 Standby 업무 API/Fencing 정책이 아니다.

## 준비/실행 경계

1. [사용자 결정 목록](../../../../../runbooks/operations/aws-osaka-user-decisions.md) 확인. 제안 config의 approval flag는 준비 상태 기록일 뿐 배포 승인이 아니다.
2. 승인된 시점에 독립 backend/실제 plan을 검토하고 prerequisites를 적용한다. 현재는 `init -backend=false`, validate, Mock plan만 수행했다.
3. `terraform output -json delivery_handoff` **한 output만** Git 밖에 보관해 assembler에 전달한다. 전체 state/전체 output을 전달하지 않는다. 출력의 역할/KMS/Secret 참조로 foundation 입력을 생성한다. 고정 대상 cluster 이름은 `labbit-osaka-cluster`이다.
4. 서울 DB backup=0 → 7일 전환은 `seoul/03-data`에 준비한 opt-in으로 **별도 서울 변경 plan·담당자·변경 시간 승인 후** 수행한다. 기본값 0이며 Osaka 코드가 서울 DB를 수정하지 않는다. 이후 source metadata를 다시 조회한다.
5. foundation 적용 후 실제 `delivery_handoff`를 assembler에 전달해 bootstrap 입력을 생성한다. bootstrap token은 prerequisite role을 assume한다. 역할 assume 권한·EKS API allowlist·실제 cluster-admin 동작을 확인한다.
6. replica endpoint가 생긴 뒤 승인된 비밀 관리 경로에서 raw DSN 문자열 version을 넣고 CSI file mount/읽기 전용 연결을 검사한다. password/DSN을 출력하지 않는다. GitOps credential은 별도 전달한다.
7. ACM output의 DNS 검증 record를 권한자가 적용하고 **ISSUED**·정확한 FQDN을 확인한 후에만 bootstrap optional Ingress 입력을 활성화한다. 기본 `alb_entry=null`. 이 과정은 Route53 서비스 전환 승인이 아니다.

## 검증 및 실패/정리

```powershell
terraform init -backend=false -input=false
terraform fmt -check
terraform validate
terraform test
```

6개 Mock plan은 metadata-only(Secret version 없음), 안정적인 같은 계정 trust, foreign/STS 거절, WAF 기본 Count 및 Block 승인 참조 누락 거절을 검사한다. 실제 key grant·Secret encryption·ACM 발급·WAF/ALB 연결은 검사하지 않는다.

Secret/RDS 권한 분리와 GitOps 인수 항목은 [보안 준비 계약](../../../../../runbooks/security/aws-osaka-security-handoff.md)을 따른다. 두 Osaka KMS 키는 용도별 별도 CMK이며 KMS Multi-Region Key 복제 구성을 뜻하지 않는다. Terraform 실행 주체의 RDS 생성/복제 권한과 source/destination KMS grant는 Backend Pod Identity에 주지 않으며 실제 실행 주체·키 정책의 허용 여부를 별도로 검증한다.

부분 실패/timeout은 같은 state와 실제 자원을 대조하고 재시도한다. 보호된 KMS/Secret 때문에 일괄 destroy는 실패하도록 설계했다. retention/recovery window 및 Secret/DB snapshot 복구에 필요한 KMS 보존을 확인하고 승인된 별도 폐기 변경으로만 보호를 해제한다. ACM DNS 검증 record는 외부 소유이므로 정리 책임을 기록한다. ALB/WAF 연결을 먼저 해제하고 bootstrap/foundation 정리 후 마지막으로 선행 자원 보존/폐기를 판단한다. 이미 발급·연결된 인증서는 replacement/cleanup을 별도 확인한다.
