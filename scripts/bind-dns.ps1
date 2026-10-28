# scripts/bind-dns.ps1
# 목적: Ingress ALB 호스트를 자동 감지하여 Route53 Alias A 레코드(labbit, grafana, *.preview) 등록 및 WAF Web ACL 바인딩
$ErrorActionPreference = "Stop"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " [Labbit] Route53 DNS & WAF Auto-Binding  " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# 1. Ingress에서 ALB DNS 주소 조회 (최대 3분 대기)
Write-Host "`n[1/4] Ingress ALB DNS 주소를 조회합니다..." -ForegroundColor Yellow
$albDns = ""
$timeoutSeconds = 180
$elapsed = 0

while (-not $albDns -and $elapsed -lt $timeoutSeconds) {
    try {
        $albDns = (kubectl get ingress -n istio-system labbit-ingress -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>$null)
    } catch {}
    
    if (-not $albDns) {
        Write-Host "  ALB가 아직 프로비저닝 중입니다... (10초 대기 중, 경과: ${elapsed}s)" -ForegroundColor DarkGray
        Start-Sleep -Seconds 10
        $elapsed += 10
    }
}

if (-not $albDns) {
    Write-Host "[ERROR] Ingress ALB를 찾을 수 없습니다. ArgoCD 또는 Ingress 매니페스트 배포 여부를 확인하세요." -ForegroundColor Red
    exit 1
}
Write-Host "  감지된 ALB DNS: $albDns" -ForegroundColor Green

# 2. Route53 Hosted Zone ID 및 ALB Canonical Hosted Zone ID 조회
Write-Host "`n[2/4] Route53 Zone ID 및 ALB Zone ID를 조회합니다..." -ForegroundColor Yellow
$domainName = "jinnythecloud.cloud"
$rawZoneId = (aws route53 list-hosted-zones-by-name --dns-name "$domainName." --query "HostedZones[0].Id" --output text)
$zoneId = $rawZoneId.Replace("/hostedzone/", "")

$albZoneId = (aws elbv2 describe-load-balancers --region ap-northeast-2 --query "LoadBalancers[?DNSName=='$albDns'].CanonicalHostedZoneId" --output text)

Write-Host "  Route53 Zone ID : $zoneId" -ForegroundColor Gray
Write-Host "  ALB Hosted Zone : $albZoneId" -ForegroundColor Gray

# 3. Route53 Alias A 레코드 자동 등록 (labbit, grafana, *.preview)
Write-Host "`n[3/4] Route53 Alias A 레코드(labbit, grafana, *.preview)를 UPSERT 합니다..." -ForegroundColor Yellow
$records = @("labbit.$domainName", "grafana.$domainName", "*.preview.$domainName")

foreach ($subdomain in $records) {
    $changeBatch = @"
{
  "Comment": "Auto map $subdomain to ALB via bind-dns.ps1",
  "Changes": [
    {
      "Action": "UPSERT",
      "ResourceRecordSet": {
        "Name": "$subdomain",
        "Type": "A",
        "AliasTarget": {
          "HostedZoneId": "$albZoneId",
          "DNSName": "$albDns",
          "EvaluateTargetHealth": false
        }
      }
    }
  ]
}
"@
    $tempFile = [System.IO.Path]::GetTempFileName()
    Set-Content -Path $tempFile -Value $changeBatch -Encoding ascii
    
    aws route53 change-resource-record-sets --hosted-zone-id "$zoneId" --change-batch "file://$tempFile" | Out-Null
    Remove-Item -Path $tempFile -Force
    Write-Host "  [OK] $subdomain -> $albDns 매핑 완료" -ForegroundColor Green
}

# 4. WAF Web ACL 연결 (LBT-50 원칙)
Write-Host "`n[4/4] AWS WAFv2 Web ACL (Count 모드)을 ALB에 연계합니다..." -ForegroundColor Yellow
$albArn = (aws elbv2 describe-load-balancers --region ap-northeast-2 --query "LoadBalancers[?DNSName=='$albDns'].LoadBalancerArn" --output text)

# 1) Terraform output에서 WAF ARN 추출 시도 ($PSScriptRoot 기준 절대경로 산출)
$wafArn = ""
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$clusterDir = Join-Path (Split-Path -Parent $scriptDir) "aws\terraform\environments\seoul\02-cluster"

if (Test-Path $clusterDir) {
    Push-Location $clusterDir
    $wafArn = (terraform output -raw waf_web_acl_arn 2>$null)
    Pop-Location
}

# 2) Terraform 조회가 안 될 경우 AWS CLI를 통한 Fallback 직접 조회
if (-not $wafArn) {
    $wafArn = (aws wafv2 list-web-acls --scope REGIONAL --region ap-northeast-2 --query "WebACLs[?Name=='labbit-seoul-alb-waf'].ARN" --output text 2>$null)
}

if ($wafArn) {
    aws wafv2 associate-web-acl --web-acl-arn "$wafArn" --resource-arn "$albArn" --region ap-northeast-2 | Out-Null
    Write-Host "  [OK] WAF 연결 완료: $wafArn" -ForegroundColor Green
} else {
    Write-Host "  [WARN] WAF ARN을 조회할 수 없어 WAF 바인딩을 건너뜁니다." -ForegroundColor Yellow
}

# 5. 접속 검증
Write-Host "`n[검증] Public 도메인(https://labbit.$domainName) 접속 확인..." -ForegroundColor Cyan
Start-Sleep -Seconds 5
try {
    $res = Invoke-WebRequest -Uri "https://labbit.$domainName" -Method Head -TimeoutSec 10 -UseBasicParsing
    Write-Host "  [SUCCESS] 응답 코드: $($res.StatusCode) OK!" -ForegroundColor Green
} catch {
    Write-Host "  [INFO] DNS 전파에 1~2분이 소요될 수 있습니다. 잠시 후 브라우저에서 확인하세요." -ForegroundColor Yellow
}

Write-Host "`n==========================================" -ForegroundColor Cyan
Write-Host " DNS & WAF 바인딩이 성공적으로 완료되었습니다." -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Cyan
