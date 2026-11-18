[CmdletBinding()]
param(
    [string]$PackageDir = '',
    [string]$ClusterContext = 'arn:aws:eks:ap-northeast-2:299311846289:cluster/labbit-seoul-cluster',
    [string]$Namespace = 'labbit',
    [int]$TimeoutSeconds = 600
)

$ErrorActionPreference = 'Stop'
if (Test-Path Variable:PSNativeCommandUseErrorActionPreference) { $PSNativeCommandUseErrorActionPreference = $false }

# 1. 패키지 경로 자동 탐색 (미지정 시 상위 폴더의 migration_job 자동 감지)
if ([string]::IsNullOrWhiteSpace($PackageDir)) {
    $defaultCandidate = Join-Path $PSScriptRoot 'fixtures\dr-synthetic'
    if (Test-Path -LiteralPath $defaultCandidate) {
        $PackageDir = (Resolve-Path $defaultCandidate).Path
    } else {
        throw "DR 패키지 경로(-PackageDir)를 찾을 수 없습니다. 경로를 지정해 주세요."
    }
}


Write-Host " [Labbit] Seoul DR Synthetic Fixture Seed & Verify" -ForegroundColor Cyan
Write-Host "  * 패키지 경로 : $PackageDir"
Write-Host "  * EKS 컨텍스트: $ClusterContext"
Write-Host "  * 네임스페이스: $Namespace"

# 2. 필수 파일 존재 검증
$pkgJsonPath = Join-Path $PackageDir 'package.json'
$configJsonPath = Join-Path $PackageDir '00-config.json'
$seedJobPath = Join-Path $PackageDir '20-seed-job.json'
$verifyJobPath = Join-Path $PackageDir '30-verify-job.json'

foreach ($file in @($pkgJsonPath, $configJsonPath, $seedJobPath, $verifyJobPath)) {
    if (-not (Test-Path -LiteralPath $file)) {
        throw "필수 패키지 파일 누락: $file"
    }
}

# 3. RUN_ID 및 Job Prefix 파싱
$m = Get-Content -LiteralPath $pkgJsonPath -Raw | ConvertFrom-Json
$stem = 'dr57-' + ([guid]$m.run_id).ToString('N')
Write-Host "  * RUN ID     : $($m.run_id)"
Write-Host "  * Job Prefix : $stem"

# 4. 필수 선행 K8s 리소스 사전 점검
Write-Host "`n[1/5] 사전 필수 리소스(SA / CSI / GHCR Secret) 점검 중..." -ForegroundColor Yellow
kubectl --context $ClusterContext -n $Namespace get sa backend 2>$null
if ($LASTEXITCODE -ne 0) { throw "backend ServiceAccount가 $Namespace 네임스페이스에 없습니다." }

kubectl --context $ClusterContext -n $Namespace get secretproviderclass labbit-db-secret-provider 2>$null
if ($LASTEXITCODE -ne 0) { throw "SecretProviderClass(labbit-db-secret-provider)가 준비되지 않았습니다." }

kubectl --context $ClusterContext -n $Namespace get secret ghcr-secret 2>$null
if ($LASTEXITCODE -ne 0) { throw "Image Pull Secret(ghcr-secret)이 준비되지 않았습니다." }

Write-Host ">>> 사전 점검 완료 (모든 필수 리소스 준비됨)" -ForegroundColor Green

# 5. ConfigMap 적용 (합성 SQL 및 Helper 스크립트)
Write-Host "`n[2/5] 00-config.json (합성 SQL 및 헬퍼) ConfigMap 적용 중..." -ForegroundColor Yellow
kubectl --context $ClusterContext apply -f $configJsonPath
if ($LASTEXITCODE -ne 0) { throw "ConfigMap 적용 실패" }

# 6. Seed Job 생성 및 완료 대기
$seedJobName = "$stem-seed"
Write-Host "`n[3/5] 20-seed-job.json ($seedJobName) 생성 및 실행 대기..." -ForegroundColor Yellow
kubectl --context $ClusterContext -n $Namespace delete job $seedJobName --ignore-not-found=true 2>$null

kubectl --context $ClusterContext create -f $seedJobPath
if ($LASTEXITCODE -ne 0) { throw "Seed Job 생성 실패" }

kubectl --context $ClusterContext -n $Namespace wait --for=condition=complete "job/$seedJobName" --timeout="${TimeoutSeconds}s"
if ($LASTEXITCODE -ne 0) { throw "Seed Job 완료 대기 실패 ($TimeoutSeconds 초 초과)" }

$seedLines = @(kubectl --context $ClusterContext -n $Namespace logs "job/$seedJobName" -c seed)

# 7. Verify Job 생성 및 완료 대기
$verifyJobName = "$stem-verify"
Write-Host "`n[4/5] 30-verify-job.json ($verifyJobName) 생성 및 실행 대기..." -ForegroundColor Yellow
kubectl --context $ClusterContext -n $Namespace delete job $verifyJobName --ignore-not-found=true 2>$null

kubectl --context $ClusterContext create -f $verifyJobPath
if ($LASTEXITCODE -ne 0) { throw "Verify Job 생성 실패" }

kubectl --context $ClusterContext -n $Namespace wait --for=condition=complete "job/$verifyJobName" --timeout="${TimeoutSeconds}s"
if ($LASTEXITCODE -ne 0) { throw "Verify Job 완료 대기 실패 ($TimeoutSeconds 초 초과)" }

$verifyLines = @(kubectl --context $ClusterContext -n $Namespace logs "job/$verifyJobName" -c verify)

# 8. JSON 파싱 및 무결성 대조 검증 (조직 1, 유저 4, 클래스 1, 멤버십 4)
Write-Host "`n[5/5] 데이터 무결성 수학적 검증 대조 중..." -ForegroundColor Yellow
foreach ($item in @(@{name='seed';value=$seedLines}, @{name='verify';value=$verifyLines})) {
    $events = @($item.value | ForEach-Object { $_ | ConvertFrom-Json -ErrorAction Stop })
    $readbacks = @($events | Where-Object { $_.kind -eq 'PERSISTED_FIXTURE_READBACK' })
    $success = @($events | Where-Object { $_.status -eq 'SQL_AND_READBACK_SUCCEEDED' })
    if ($events.Count -ne 2 -or $readbacks.Count -ne 1 -or $success.Count -ne 1) { 
        throw "[$($item.name)] 로그 구조 또는 성공 상태(SQL_AND_READBACK_SUCCEEDED) 불일치" 
    }
    $r = $readbacks[0]
    if ($r.run_id -ne $m.run_id -or $r.in_recovery -ne $false) { 
        throw "[$($item.name)] Run ID 또는 Source role(in_recovery=false) 불일치" 
    }
    if (@($r.rows.organizations).Count -ne 1 -or @($r.rows.users).Count -ne 4 -or @($r.rows.classes).Count -ne 1 -or @($r.rows.class_memberships).Count -ne 4) { 
        throw "[$($item.name)] 합성 데이터 행 개수 불일치" 
    }
}
Write-Host ">>> [SUCCESS] Seed 및 Verify 데이터 무결성 검증 모두 통과! (SQL_AND_READBACK_SUCCEEDED)" -ForegroundColor Green

# 9. Evidence 아티팩트 저장 및 SHA256 해시 생성
$evidence = Join-Path $PackageDir 'evidence'
if (Test-Path -LiteralPath $evidence) {
    $backupEvidence = Join-Path $PackageDir ("evidence_backup_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
    Move-Item -LiteralPath $evidence -Destination $backupEvidence
}
New-Item -ItemType Directory -Path $evidence | Out-Null
$utf8 = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllText((Join-Path $evidence 'seed.jsonl'), (($seedLines -join "`n") + "`n"), $utf8)
[System.IO.File]::WriteAllText((Join-Path $evidence 'verify.jsonl'), (($verifyLines -join "`n") + "`n"), $utf8)

$hashes = Get-FileHash -LiteralPath "$evidence/seed.jsonl", "$evidence/verify.jsonl" -Algorithm SHA256

Write-Host " 최종 Evidence SHA256 해시값" -ForegroundColor Cyan
$hashes | Format-Table -AutoSize