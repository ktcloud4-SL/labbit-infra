# scripts/deploy-seoul.ps1
# 목적: 01-network -> 02-cluster -> 03-data 순차 프로비저닝 및 EKS 연결 자동화
$ErrorActionPreference = "Stop"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " [Labbit] AWS Seoul 01-02-03 Deploy Script" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

$baseDir = Get-Location

# 1. 01-network 배포
Write-Host "`n[Step 1/3] 01-network (VPC, Subnet, NAT, S3 Endpoint) 프로비저닝 시작..." -ForegroundColor Yellow
Set-Location "$baseDir/aws/terraform/environments/seoul/01-network"
terraform init
terraform apply -auto-approve
if ($LASTEXITCODE -ne 0) { throw "01-network 배포 실패!" }

# 2. 02-cluster 배포
Write-Host "`n[Step 2/3] 02-cluster (EKS 1.36, LBC, Istio CNI/Gateway, WAF) 프로비저닝 시작..." -ForegroundColor Yellow
Set-Location "$baseDir/aws/terraform/environments/seoul/02-cluster"
terraform init
terraform apply -auto-approve
if ($LASTEXITCODE -ne 0) { throw "02-cluster 배포 실패!" }

# EKS kubeconfig 갱신
Write-Host "`n  EKS kubeconfig를 갱신합니다..." -ForegroundColor Cyan
aws eks update-kubeconfig --region ap-northeast-2 --name labbit-seoul-cluster

# 3. 03-data 배포
Write-Host "`n[Step 3/3] 03-data (RDS Multi-AZ, Secrets Manager, 관측성 S3/Pod Identity) 프로비저닝 시작..." -ForegroundColor Yellow
Set-Location "$baseDir/aws/terraform/environments/seoul/03-data"
terraform init
terraform apply -auto-approve
if ($LASTEXITCODE -ne 0) { throw "03-data 배포 실패!" }

Set-Location $baseDir

Write-Host "`n==========================================" -ForegroundColor Green
Write-Host " [SUCCESS] 인프라 01 -> 02 -> 03 배포 완료! " -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green

# 4. Ingress / DNS 바인딩 선택
Write-Host "`n[안내] CI/CD의 ArgoCD가 앱과 Ingress를 배포한 후," -ForegroundColor Cyan
Write-Host "다음 명령어로 ALB 도메인을 Route53에 연결할 수 있습니다:" -ForegroundColor White
Write-Host "  .\scripts\bind-dns.ps1`n" -ForegroundColor Yellow

$bindNow = Read-Host "지금 바로 Ingress 생성을 대기하여 DNS를 바인딩하시겠습니까? (Y/N)"
if ($bindNow -eq 'Y' -or $bindNow -eq 'y') {
    & "$baseDir/scripts/bind-dns.ps1"
}