# G4 Seoul RDS Multi-AZ 사전 확인

G4 종료 조건은 RDS PostgreSQL의 Private 연결·Migration·실제 read/write와 Multi-AZ **설정 상태 확인**이다. AZ 장애 Failover 실증은 이 Gate의 조건이 아니다. 이 문서는 IaC 준비와 배포 후 조회 범위를 구분한다.

## 코드와 적용 전 확인

- `01-network`의 DB subnet은 `ap-northeast-2a`, `ap-northeast-2c`에 있다.
- `03-data`의 `labbit-seoul-rds`는 G4 배포에서 `multi_az = true`를 요청한다. 이는 한 개의 대기 인스턴스를 두는 RDS DB instance 배포이며, 두 개의 읽기 대기 인스턴스를 두는 Multi-AZ DB cluster로 전환하는 설정이 아니다.
- Infra 담당자가 서울 리전의 PostgreSQL `16.9` / `db.t3.micro` 조합에서 `MultiAZCapable=true`인지 확인한다. 조회 결과가 비어 있거나 `false`이면 instance class/engine 결정을 먼저 검토한다.
- Infra 담당자가 현재 Terraform state, 기존 DB 존재 여부, `03-data`의 `terraform plan` 범위를 확인한다. 예상하지 않은 교체·삭제가 있으면 적용하지 않는다.
- Multi-AZ는 비용이 추가된다. [AWS PostgreSQL 요금](https://aws.amazon.com/rds/postgresql/pricing/)과 [D-09 예산 기준](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/7143434/D-09+MVP)에 따라 예상 가동시간 및 Review 후 유지·정리 대상을 적용 전에 확인한다.

이 PR은 Terraform 코드만 준비한다. 실제 `plan`/`apply`와 비용 승인, 기존 자원 전환은 Infra 배포 담당자가 수행한다.

```bash
aws rds describe-orderable-db-instance-options --region ap-northeast-2 \
  --engine postgres --engine-version 16.9 --db-instance-class db.t3.micro \
  --query 'OrderableDBInstanceOptions[].{Class:DBInstanceClass,MultiAZCapable:MultiAZCapable}' \
  --output table
```

## 배포 후 읽기 전용 Evidence

AWS 계정·리전을 확인한 뒤 다음 조회 결과의 시각과 함께 `DBInstanceStatus=available`, `MultiAZ=true`, 서로 다른 Primary/Secondary AZ, `PubliclyAccessible=false`를 기록한다. 값이 준비 중이면 완료로 표시하지 않는다.

```bash
aws rds describe-db-instances --region ap-northeast-2 \
  --db-instance-identifier labbit-seoul-rds \
  --query 'DBInstances[0].{Status:DBInstanceStatus,MultiAZ:MultiAZ,PrimaryAZ:AvailabilityZone,SecondaryAZ:SecondaryAvailabilityZone,Public:PubliclyAccessible}' \
  --output table
```

이 조회는 G4의 DB 구성 증거 중 하나다. Migration·실제 read/write 성공과 종료 후 Resource/비용 판단은 [AWS Gate 완료조건](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398877/03.+AWS+Gate)에 따라 별도 Evidence로 남긴다.
