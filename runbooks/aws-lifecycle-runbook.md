# AWS 인프라 라이프사이클 (생성 및 파괴) 런북

> **목적**: 예산 보호를 위한 안전한 인프라 프로비저닝 및 100% 클린업(Cleanup) 가이드
> **주의사항**: 이 프로젝트는 상태(State)가 3개의 디렉토리로 격리되어 있습니다. 따라서 명령어 실행 순서가 꼬이면 리소스가 고립(Orphaned)되어 불필요한 과금이 발생할 수 있으니 **반드시 아래의 순서를 엄수**해야 합니다.

---

## 1. 인프라 생성 (Provisioning) 순서
네트워크(뼈대) ➔ 컴퓨팅(클러스터) ➔ 데이터(DB) 순으로 바깥에서 안쪽으로 생성합니다.

### Step 1: Network (VPC, Subnet, NAT)
```bash
cd aws/terraform/environments/seoul/01-network
terraform init
terraform apply -auto-approve
```
* **과금 주의**: NAT Gateway가 켜져 있으면(`enable_nat_gateway = true`) 이때부터 시간당 과금이 시작됩니다.

### Step 2: Cluster (EKS, IAM, ALB)
```bash
cd ../02-cluster
terraform init
terraform apply -auto-approve
```
* **체크포인트**: EKS 클러스터가 뜨는 데 약 10~15분이 소요됩니다. (배포 시 `access_entries.tf`에 의해 root 및 admin1~admin8 팀원 EKS 관리자 권한이 자동 프로비저닝됩니다.)

### Step 3: Data (RDS, ECR, Secrets Manager)
```bash
cd ../03-data
terraform init
terraform apply -auto-approve
```

---

## 2. 인프라 파괴 (Cleanup / Destroy) 순서
** 매우 중요**: 파괴는 생성의 정확히 **역순**으로 진행해야 합니다. 
(예: VPC를 먼저 지우려 하면, 안에 있는 RDS와 EKS 때문에 삭제가 거부(Dependency Error)됩니다.)

### Step 1: Data 파괴 (RDS, ECR)
```bash
cd aws/terraform/environments/seoul/03-data
terraform destroy -auto-approve
```
**주의**: ECR에 도커 이미지가 남아있으면 삭제가 안 될 수 있습니다. 필요시 콘솔에서 이미지를 먼저 비워주세요.

### Step 2: Cluster 파괴 (EKS, ALB)
```bash
cd ../02-cluster
terraform destroy -auto-approve
```

### Step 3: Network 파괴 (VPC, NAT)
```bash
cd ../01-network
terraform destroy -auto-approve
```

---

##  3. 최종 과금 누수 체크리스트
AWS 웹 콘솔에서 아래 항목들이 0개인지 눈으로 직접 확인하세요.

- [ ] **VPC > NAT Gateways**: 남아있는 NAT 게이트웨이가 없는지 확인 
- [ ] **EC2 > Load Balancers (ALB)**: 고립된 로드밸런서가 없는지 확인
- [ ] **EC2 > Elastic IPs (EIP)**: 연결이 끊긴 채 방치된 고정 IP가 없는지 확인
- [ ] **EC2 > Volumes (EBS)**: 삭제되지 않은 볼륨(디스크)이 없는지 확인
