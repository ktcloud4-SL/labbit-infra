# Preparation only: never applies, destroys, syncs GitOps, or writes remote locks.
[CmdletBinding()]
param(
    [ValidateSet('Validate', 'Network', 'Cluster', 'Data')]
    [string]$Stage = 'Validate',
    [string]$Profile = 'labbit-admin3',
    [string[]]$AdminCidrs = @(),
    [string]$DataConfig = '',
    [string]$OutputDirectory = ''
)
$ErrorActionPreference = 'Stop'
$repoDir = Split-Path -Parent $PSScriptRoot
$seoulDir = Join-Path $repoDir 'aws/terraform/environments/seoul'

function Invoke-Terraform {
    param([string]$Root, [string[]]$Arguments, [int[]]$AcceptedCodes = @(0))
    & terraform "-chdir=$Root" @Arguments
    if ($LASTEXITCODE -notin $AcceptedCodes) { throw "Terraform failed (exit $LASTEXITCODE); stop and inspect the current stage." }
}

# Reject alternate state workspaces/argument injection before any CLI call.
if (@(Get-ChildItem Env:TF_CLI_ARGS* | Where-Object Value).Count -gt 0 -or $env:TF_DATA_DIR -or
    ($env:TF_WORKSPACE -and $env:TF_WORKSPACE -ne 'default')) {
    throw 'Clear TF_CLI_ARGS*/TF_DATA_DIR and use the default workspace before preparation.'
}
foreach ($name in @('01-network', '02-cluster', '03-data')) {
    $workspaceFile = Join-Path $seoulDir "$name/.terraform/environment"
    if ((Test-Path -LiteralPath $workspaceFile) -and
        (Get-Content -LiteralPath $workspaceFile -Raw).Trim() -ne 'default') {
        throw 'A local Terraform workspace is not default. Review it before any initialization.'
    }
}

if ($Stage -eq 'Validate') {
    foreach ($name in @('01-network', '02-cluster', '03-data')) {
        $root = Join-Path $seoulDir $name
        Invoke-Terraform -Root $root -Arguments @('init', '-backend=false', '-input=false', '-lockfile=readonly', '-no-color')
        Invoke-Terraform -Root $root -Arguments @('validate', '-no-color')
    }
    Invoke-Terraform -Root (Join-Path $seoulDir '03-data') -Arguments @('test', '-no-color')
    return
}

if ($Stage -eq 'Cluster') {
    if ($AdminCidrs.Count -eq 0) { throw 'Supply the actual approved EKS API administrator CIDRs.' }
    foreach ($cidr in $AdminCidrs) {
        if ($cidr -notmatch '^(\d{1,3}\.){3}\d{1,3}/(\d|[12]\d|3[0-2])$' -or $cidr.EndsWith('/0')) {
            throw 'Use valid restricted IPv4 CIDRs; 0.0.0.0/0 is forbidden.'
        }
        $address = $null
        if (-not [System.Net.IPAddress]::TryParse($cidr.Split('/')[0], [ref]$address)) { throw 'Invalid administrator IP address.' }
    }
}
if ($Stage -eq 'Data') {
    if (-not $DataConfig) { $DataConfig = Join-Path $seoulDir '03-data/dr-source.example.json' }
    $DataConfig = (Resolve-Path -LiteralPath $DataConfig).Path
    $candidate = Get-Content -LiteralPath $DataConfig -Raw | ConvertFrom-Json
    if ($candidate.source_dr_enabled -ne $true -or $candidate.source_deletion_protection -ne $true -or $candidate.source_backup_retention_days -le 0 -or
        -not $candidate.source_final_snapshot_prefix -or $null -ne $candidate.db_quarantine) {
        throw 'Initial synthetic Source plan requires DR protection, positive backups, final snapshot prefix, and no active quarantine. Do not reuse this runner after fencing/promotion.'
    }
}

if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $repoDir ('.local/seoul/' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '-' + $Stage.ToLower())
}
$outputPath = [System.IO.Path]::GetFullPath($OutputDirectory)
$allowedPath = [System.IO.Path]::GetFullPath((Join-Path $repoDir '.local/seoul')) + [System.IO.Path]::DirectorySeparatorChar
if (-not $outputPath.StartsWith($allowedPath, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Keep sensitive plans in this checkout''s ignored .local/seoul directory.'
}
if (Test-Path -LiteralPath $outputPath) { throw 'Use a fresh output directory; existing evidence must not be overwritten.' }
New-Item -ItemType Directory -Path $outputPath | Out-Null

# AWS provider5 does not read the newer AWS CLI login session directly.
# Export short-lived credentials to this process only; restore the original env on exit.
$envNames = @('AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN', 'AWS_PROFILE', 'AWS_REGION', 'AWS_DEFAULT_REGION')
$savedEnv = @{}
foreach ($envName in $envNames) { $savedEnv[$envName] = [Environment]::GetEnvironmentVariable($envName, 'Process') }
try {
    $identityText = & aws sts get-caller-identity --profile $Profile --output json
    if ($LASTEXITCODE -ne 0) { throw 'AWS login expired or STS lookup failed.' }
    $identity = $identityText | ConvertFrom-Json
    if ($identity.Account -ne '299311846289') { throw 'Wrong AWS account; no Terraform plan was run.' }
    $credentialText = & aws configure export-credentials --profile $Profile --format process
    if ($LASTEXITCODE -ne 0) { throw 'Failed to export temporary CLI credentials.' }
    $credentials = $credentialText | ConvertFrom-Json
    if (-not $credentials.AccessKeyId -or -not $credentials.SecretAccessKey) { throw 'Incomplete temporary credential response.' }
    $env:AWS_ACCESS_KEY_ID = $credentials.AccessKeyId
    $env:AWS_SECRET_ACCESS_KEY = $credentials.SecretAccessKey
    $env:AWS_SESSION_TOKEN = $credentials.SessionToken
    $env:AWS_PROFILE = $Profile
    $env:AWS_REGION = 'ap-northeast-2'
    $env:AWS_DEFAULT_REGION = 'ap-northeast-2'

    $name = @{ Network = '01-network'; Cluster = '02-cluster'; Data = '03-data' }[$Stage]
    $root = Join-Path $seoulDir $name
    # Existing default-workspace state only. Do not initialize an absent/new state here.
    $null = & aws s3api head-object --bucket labbit-tfstate-ktcloud4-sl --key "seoul/$name/terraform.tfstate" --region ap-northeast-2 --output json
    if ($LASTEXITCODE -ne 0) { throw 'Existing state metadata unavailable; stop before backend initialization.' }
    Invoke-Terraform -Root $root -Arguments @('init', '-reconfigure', '-input=false', '-lockfile=readonly', '-no-color')
    $planArguments = @('plan', '-input=false', '-lock=false', '-detailed-exitcode', '-no-color', "-out=$(Join-Path $outputPath 'review.tfplan')")
    if ($Stage -eq 'Cluster') {
        $inputFile = Join-Path $outputPath 'cluster-input.tfvars.json'
        @{ whitelist_ips = @($AdminCidrs) } | ConvertTo-Json | Set-Content -LiteralPath $inputFile -Encoding utf8
        $planArguments += "-var-file=$inputFile"
    }
    if ($Stage -eq 'Data') { $planArguments += "-var-file=$DataConfig" }
    Invoke-Terraform -Root $root -Arguments $planArguments -AcceptedCodes @(0, 2)
    Write-Host "Review plan saved privately under $outputPath. No resources were created; this script has no apply mode."
    Write-Host 'Before execution tomorrow: reconfirm scope/cost, refresh this stage with locking, inspect the entire plan, then apply the exact newly reviewed plan manually.'
}
finally {
    $credentialText = $null
    $credentials = $null
    foreach ($envName in $envNames) { [Environment]::SetEnvironmentVariable($envName, $savedEnv[$envName], 'Process') }
}
