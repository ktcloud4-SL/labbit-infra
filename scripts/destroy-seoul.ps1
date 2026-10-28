# scripts/destroy-seoul.ps1
# 목적: K8s Ingress 선삭제 -> 03-data -> 02-cluster -> 01-network 역순 클린업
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

# 0. 사전 필수 작업: K8s Ingress (ALB) 먼저 삭제하여 VPC 종속성(Dependency Lock) 에러 방지
Write-Host "`n[Step 0/3] K8s Ingress 및 ALB 리소스를 먼저 정리합니다..." -ForegroundColor Yellow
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

# 1. 03-data 파괴
Write-Host "`n[Step 1