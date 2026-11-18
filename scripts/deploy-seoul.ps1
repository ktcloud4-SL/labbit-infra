# scripts/deploy-seoul.ps1
# 목적: global/ecr -> 01-network -> 02-cluster -> 03-data 순차 프로비저닝 및 EKS 연결 자동화
$ErrorActionPreference = "Stop"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " [Labbit] AWS Seoul 01-02-03 Deploy Script" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

$baseDir = Get-Location

# 0. global/ecr 배포 (영구 보존용 ECR 저장소 및 GitHub Actions OIDC)
Write-Host "`n[Step 0/3] global/ecr (공통 ECR 저장소 및 GitHub OIDC) 프로비저닝 시작..." -ForegroundColor Yellow
Set-Location "$baseDir/aws/terraform/environments/global/ecr"
terraform init
terraform apply -auto-approve
if ($LASTEXITCODE -ne 0) { throw "global/ecr 배포 실패!" }

# 1. 01-network 배포
Write-Host "`n[Step 1/3] 01-network (VPC, Subnet, NAT, S3 Endpoint) 프로비저닝 시작..." -ForegroundColor Yellow
Set-Location "$baseDir/aws/terraform/environments/seoul/01-network"
terraform init
terraform apply -auto-approve
if ($LASTEXITCODE -ne 0) { throw "01-network 배포 실패!" }

# 2. 02-cluster 배포 (IAM 권한 전파 지연 시 자동 재시도 로직 포함)
Write-Host "`n[Step 2/3] 02-cluster (EKS 1.36, LBC, Istio CNI/Gateway, WAF, ALB Ingress) 프로비저닝 시작..." -ForegroundColor Yellow
Set-Location "$baseDir/aws/terraform/environments/seoul/02-cluster"
terraform init
terraform apply -auto-approve
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [안내] EKS 최초 생성 직후 IAM 권한 전파(Propagation)로 인해 일시적으로 지연될 수 있습니다." -ForegroundColor Yellow
    Write-Host "  20초 대기 후 자동으로 재시도하여 잔여 Helm 차트 및 Ingress 배포를 완성합니다..." -ForegroundColor Cyan
    Start-Sleep -Seconds 20
    terraform apply -auto-approve
    if ($LASTEXITCODE -ne 0) { throw "02-cluster 배포 실패!" }
}

# EKS kubeconfig 갱신
Write-Host "`n  EKS kubeconfig를 갱신합니다..." -ForegroundColor Cyan
aws eks update-kubeconfig --region ap-northeast-2 --name labbit-seoul-cluster
if ($LASTEXITCODE -ne 0) { throw "EKS kubeconfig 갱신 실패!" }

# 3. 03-data 배포 (DR Source & SSM 관리 EC2 옵션 적용)
Write-Host "`n[Step 3/3] 03-data (RDS Multi-AZ, Secrets Manager, 관측성 S3/Pod Identity, SSM 관리 EC2) 프로비저닝 시작..." -ForegroundColor Yellow
Set-Location "$baseDir/aws/terraform/environments/seoul/03-data"
terraform init
if (Test-Path "dr-source.example.json") {
    Write-Host "  DR Source 설정(dr-source.example.json: 백업 7일, PG16.15, SSM 관리 EC2)을 적용합니다..." -ForegroundColor Cyan
    terraform apply -auto-approve -var-file="dr-source.example.json"
} else {
    terraform apply -auto-approve
}
if ($LASTEXITCODE -ne 0) { throw "03-data 배포 실패!" }

Set-Location $baseDir

Write-Host "`n==========================================" -ForegroundColor Green
Write-Host " [SUCCESS] 인프라 global/ecr -> 01 -> 02 -> 03 배포 완료! " -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green

# 3.5 GitOps Root App 자동 배포 (ArgoCD App-of-Apps 시동)
$gitopsDir = if ($env:GITOPS_DIR) { $env:GITOPS_DIR } else { Join-Path (Split-Path -Parent $baseDir) 'labbit-gitops' }
$rootAppPath = Join-Path $gitopsDir 'bootstrap/root-app-aws-seoul.yaml'
if (Test-Path -LiteralPath $rootAppPath) {
    Write-Host "`n[Step 3.5] ArgoCD Root App ($rootAppPath) 부트스트랩 배포 중..." -ForegroundColor Cyan
    kubectl apply -f $rootAppPath
    if ($LASTEXITCODE -ne 0) {
        throw "GitOps Root App 부트스트랩 배포 실패! (반환 코드: $LASTEXITCODE)"
    }
    Write-Host "`n==========================================" -ForegroundColor Green
    Write-Host " [SUCCESS] GitOps Root App 부트스트랩 등록 완료! " -ForegroundColor Green
    Write-Host "==========================================" -ForegroundColor Green
} else {
    Write-Host "`n  [경고] GitOps Root App 매니페스트를 찾을 수 없습니다: $rootAppPath" -ForegroundColor Yellow
    Write-Host "  수동 배포 명령어: kubectl apply -f <labbit-gitops경로>/bootstrap/root-app-aws-seoul.yaml" -ForegroundColor Yellow
}

# 4. Ingress / DNS 바인딩 선택
Write-Host "`n[안내] 02-cluster의 ALB Ingress 생성이 완료되었으므로," -ForegroundColor Cyan
Write-Host "다음 명령어로 ALB 도메인을 Route53에 연결할 수 있습니다:" -ForegroundColor White
Write-Host "  .\scripts\bind-dns.ps1`n" -ForegroundColor Yellow

$bindNow = Read-Host "지금 바로 DNS 바인딩을 실행하시겠습니까? (Y/N)"
if ($bindNow -eq 'Y' -or $bindNow -eq 'y') {
    & "$baseDir/scripts/bind-dns.ps1"
}
