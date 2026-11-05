# scripts/destroy-seoul.ps1
# 목적: K8s Ingress 선삭제 -> 03-data -> 02-cluster -> 01-network 역순 클린업 및 종속성 자동 해제
$ErrorActionPreference = "Stop"

Write-Host "==========================================" -ForegroundColor Red
Write-Host " [Labbit] AWS Seoul 100% Teardown Script  " -ForegroundColor Red
Write-Host " 주의: 모든 인프라와 RDS 데이터가 삭제됩니다!" -ForegroundColor Yellow
Write-Host "==========================================" -ForegroundColor Red

$confirm = Read-Host "`n정말로 전체 인프라를 삭제하시겠습니까? (yes 입력)"
if ($confirm -ne 'yes') {
    Write-Host "작업이 취소되었습니다." -ForegroundColor Gray
    exit 0
}

$baseDir = Get-Location

# [사전 검사] 오사카 Read Replica 연결 여부 확인 (있으면 서울 RDS 삭제 거부 방지)
Write-Host "`n[Pre-check] 서울 RDS의 Cross-Region 복제본(Read Replica) 잔여 여부 확인..." -ForegroundColor Cyan
try {
    $replicas = (aws rds describe-db-instances --db-instance-identifier labbit-seoul-rds --region ap-northeast-2 --query "DBInstances[0].ReadReplicaDBInstanceIdentifiers" --output text 2>$null)
    if ($replicas -and $replicas.Trim() -ne "" -and $replicas -ne "None") {
        Write-Host "`n[ERROR] 서울 RDS에 오사카 Read Replica가 아직 연결되어 있습니다: $replicas" -ForegroundColor Red
        Write-Host "AWS 정책상 복제본이 연결되어 있으면 서울 DB를 삭제할 수 없습니다." -ForegroundColor Red
        Write-Host "먼저 오사카 리소스(osaka/warm-standby)를 destroy한 후 다시 실행해 주세요." -ForegroundColor Yellow
        exit 1
    }
    Write-Host "  [OK] 연결된 Read Replica 없음." -ForegroundColor Green
} catch {
    Write-Host "  [INFO] RDS가 아직 없거나 조회되지 않습니다. 계속 진행합니다." -ForegroundColor Gray
}

# 0. K8s Ingress (ALB) 먼저 삭제하여 VPC 종속성(Dependency Lock) 에러 방지
Write-Host "`n[Step 0/4] K8s Ingress 및 ALB 리소스를 먼저 정리합니다..." -ForegroundColor Yellow
try {
    kubectl delete ingress -n istio-system labbit-ingress --timeout=60s 2>$null
    Write-Host "  Ingress 삭제 요청 전달 완료. AWS 상에서 ALB가 완전히 내려갈 때까지 대기합니다..." -ForegroundColor Gray
    
    # AWS ALB 완전 삭제 Polling (최대 3분 대기)
    $albRemaining = $true
    $waitSec = 0
    while ($albRemaining -and $waitSec -lt 180) {
        $albCount = (aws elbv2 describe-load-balancers --region ap-northeast-2 --query "length(LoadBalancers[?contains(DNSName, 'labbit-seoul-alb')])" 2>$null)
        if ($albCount -eq "0" -or -not $albCount) {
            $albRemaining = $false
            Write-Host "  [OK] AWS 상에서 ALB가 완전히 삭제되었습니다." -ForegroundColor Green
        } else {
            Start-Sleep -Seconds 10
            $waitSec += 10
            Write-Host "  ALB 삭제 진행 중... (${waitSec}s 경과)" -ForegroundColor DarkGray
        }
    }
} catch {
    Write-Host "  [INFO] 클러스터에 접속할 수 없거나 Ingress가 이미 존재하지 않습니다." -ForegroundColor Gray
}

# 1. 03-data 파괴 (삭제 보호 가드 사전 자동 해제)
Write-Host "`n[Step 1/4] 03-data (RDS, Secrets, 관측성 S3, SSM 관리 EC2) 리소스 파괴 시작..." -ForegroundColor Yellow

# 1-1. RDS 삭제 보호(Deletion Protection) 자동 해제
try {
    Write-Host "  RDS 삭제 보호(Deletion Protection) 사전 해제 시도..." -ForegroundColor DarkGray
    aws rds modify-db-instance --db-instance-identifier labbit-seoul-rds --no-deletion-protection --apply-immediately --region ap-northeast-2 2>$null | Out-Null
    Write-Host "  [OK] RDS 삭제 방지 해제 완료." -ForegroundColor Green
    Start-Sleep -Seconds 3
} catch {
    Write-Host "  [INFO] RDS 삭제 보호 변경 건너뜀 (DB가 없거나 이미 해제됨)" -ForegroundColor Gray
}

# 1-2. 사설 관리 EC2 종료 보호(Termination Protection) 자동 해제
try {
    $mgmtInstance = (aws ec2 describe-instances --region ap-northeast-2 --filters "Name=tag:Name,Values=labbit-seoul-db-management" "Name=instance-state-name,Values=running,stopped" --query "Reservations[].Instances[].InstanceId" --output text 2>$null)
    if ($mgmtInstance -and $mgmtInstance.Trim() -ne "") {
        Write-Host "  관리 EC2($mgmtInstance) 종료 보호(Termination Protection) 해제 시도..." -ForegroundColor DarkGray
        aws ec2 modify-instance-attribute --instance-id $mgmtInstance.Trim() --no-disable-api-termination --region ap-northeast-2 2>$null
        Write-Host "  [OK] 관리 EC2 종료 보호 해제 완료." -ForegroundColor Green
        Start-Sleep -Seconds 2
    }
} catch {
    Write-Host "  [INFO] 관리 EC2 종료 보호 변경 건너뜀" -ForegroundColor Gray
}

# 1-3. 03-data Terraform Destroy 실행
Set-Location "$baseDir/aws/terraform/environments/seoul/03-data"
if (Test-Path "dr-source.example.json") {
    terraform destroy -auto-approve -var-file="dr-source.example.json"
} else {
    terraform destroy -auto-approve
}
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [안내] 03-data 1차 정리 실패 감지. 10초 후 2차 재시도합니다..." -ForegroundColor Cyan
    Start-Sleep -Seconds 10
    if (Test-Path "dr-source.example.json") {
        terraform destroy -auto-approve -var-file="dr-source.example.json"
    } else {
        terraform destroy -auto-approve
    }
    if ($LASTEXITCODE -ne 0) { throw "03-data 파괴 실패!" }
}

# 2. 02-cluster 파괴 (자동 재시도 로직 포함)
Write-Host "`n[Step 2/4] 02-cluster (EKS 클러스터, 노드그룹, WAF) 리소스 파괴 시작..." -ForegroundColor Yellow
Set-Location "$baseDir/aws/terraform/environments/seoul/02-cluster"
terraform destroy -auto-approve
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [안내] 02-cluster 리소스 정리 중 지연 감지. 15초 후 2차 정리를 자동 재시도합니다..." -ForegroundColor Cyan
    Start-Sleep -Seconds 15
    terraform destroy -auto-approve
    if ($LASTEXITCODE -ne 0) { throw "02-cluster 파괴 실패!" }
}

# 3. 01-network 파괴 (VPC 잔여 ENI 대기 후 삭제)
Write-Host "`n[Step 3/4] 01-network (VPC, 서브넷, NAT Gateway) 리소스 파괴 시작..." -ForegroundColor Yellow
Set-Location "$baseDir/aws/terraform/environments/seoul/01-network"
terraform destroy -auto-approve
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [안내] 서브넷 ENI 반환 대기 중입니다. 15초 대기 후 2차 정리를 자동 재시도합니다..." -ForegroundColor Cyan
    Start-Sleep -Seconds 15
    terraform destroy -auto-approve
    if ($LASTEXITCODE -ne 0) { throw "01-network 파괴 실패!" }
}

Set-Location $baseDir

# 4. 잔여 미부착 Orphaned EBS 볼륨 확인 및 자동 정리
Write-Host "`n[Step 4/4] 미부착 상태로 잔여 과금될 수 있는 고아(Orphaned) EBS 볼륨 점검..." -ForegroundColor Cyan
try {
    $orphanVolumes = aws ec2 describe-volumes --region ap-northeast-2 --filters Name=status,Values=available --query "Volumes[].VolumeId" --output text 2>$null
    if ($orphanVolumes -and $orphanVolumes.Trim() -ne "") {
        Write-Host "  발견된 미부착 잔여 EBS 볼륨: $orphanVolumes" -ForegroundColor Yellow
        foreach ($volId in $orphanVolumes.Split("`t `r`n", [System.StringSplitOptions]::RemoveEmptyEntries)) {
            Write-Host "  잔여 EBS 볼륨 삭제 처리 중: $volId" -ForegroundColor Yellow
            aws ec2 delete-volume --region ap-northeast-2 --volume-id $volId 2>$null
        }
        Write-Host "  [OK] 잔여 미부착 EBS 볼륨 정리 완료." -ForegroundColor Green
    } else {
        Write-Host "  [OK] 잔여 미부착 EBS 볼륨 없음 (0개)" -ForegroundColor Green
    }
} catch {
    Write-Host "  [INFO] EBS 볼륨 확인 중 예외 발생 (수동 확인 권장): $_" -ForegroundColor Gray
}

Write-Host "`n==========================================" -ForegroundColor Green
Write-Host " [SUCCESS] 인프라 03 -> 02 -> 01 역순 클린업 및 EBS 정리 완료! " -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
