# CLI stubs only. No AWS/Terraform binaries are executed.
$ErrorActionPreference = 'Stop'
$runner = Join-Path (Split-Path -Parent $PSScriptRoot) 'prepare-seoul-dr.ps1'
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$global:SeoulPrepCalls = [System.Collections.Generic.List[object]]::new()
$global:SeoulPrepWrongAccount = $false
$global:SeoulPrepMissingState = $false
$global:SeoulPrepFailInit = $false
$global:SeoulPrepPlanExit = 2
$passed = [System.Collections.Generic.List[string]]::new()

function global:aws {
    $global:SeoulPrepCalls.Add(@{ tool = 'aws'; arguments = @($args) })
    $global:LASTEXITCODE = 0
    switch ($args[0]) {
        'sts' { if ($global:SeoulPrepWrongAccount) { '{"Account":"000000000000"}' } else { '{"Account":"299311846289"}' } }
        'configure' { '{"AccessKeyId":"fixture-access","SecretAccessKey":"fixture-secret","SessionToken":"fixture-session"}' }
        's3api' { if ($global:SeoulPrepMissingState) { $global:LASTEXITCODE = 1 } else { '{}' } }
        default { throw 'Unexpected AWS command in preparation.' }
    }
}
function global:terraform {
    $global:SeoulPrepCalls.Add(@{ tool = 'terraform'; arguments = @($args) })
    $global:LASTEXITCODE = if ($args -contains 'plan') { $global:SeoulPrepPlanExit } elseif ($global:SeoulPrepFailInit -and $args -contains 'init') { 1 } else { 0 }
}
function Assert-Case {
    param([string]$Name, [scriptblock]$Action, [bool]$ShouldFail, [int]$ExpectedTerraform = -1)
    $global:SeoulPrepCalls.Clear()
    $failed = $false
    $failureMessage = ''
    try { & $Action | Out-Null } catch { $failed = $true; $failureMessage = $_.Exception.Message }
    if ($failed -ne $ShouldFail) { throw "$Name produced unexpected failure status: $failed ($failureMessage)" }
    $tfCalls = @($global:SeoulPrepCalls | Where-Object tool -eq 'terraform')
    if ($ExpectedTerraform -ge 0 -and $tfCalls.Count -ne $ExpectedTerraform) { throw "$Name had unexpected Terraform calls." }
    foreach ($call in $tfCalls) {
        if (@($call.arguments | Where-Object { $_ -in @('apply', 'destroy', 'import', 'refresh', 'state', 'workspace') }).Count) {
            throw "$Name attempted a mutation command."
        }
    }
    $passed.Add($Name)
}

$saved = @{}
foreach ($name in @('TF_WORKSPACE', 'TF_DATA_DIR', 'TF_CLI_ARGS', 'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN', 'AWS_PROFILE', 'AWS_REGION', 'AWS_DEFAULT_REGION')) {
    $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
    [Environment]::SetEnvironmentVariable($name, $null, 'Process')
}
$env:AWS_REGION = 'fixture-original-region'
$workspace = Join-Path $repo 'aws/terraform/environments/seoul/03-data/.terraform/environment'
$oldWorkspace = if (Test-Path -LiteralPath $workspace) { Get-Content -LiteralPath $workspace -Raw } else { $null }
try {
    Assert-Case 'validate uses only backend-disabled init/validate/mock tests' { & $runner -Stage Validate } $false 7
    if (@($global:SeoulPrepCalls | Where-Object tool -eq 'aws').Count) { throw 'Validate must not call AWS.' }

    $env:TF_WORKSPACE = 'unexpected'
    Assert-Case 'nondefault env workspace rejected before any CLI' { & $runner -Stage Network } $true 0
    if ($global:SeoulPrepCalls.Count) { throw 'Workspace guard ran after a CLI call.' }
    $env:TF_WORKSPACE = $null

    $env:TF_CLI_ARGS = '-target=unexpected'
    Assert-Case 'argument injection rejected even in validate' { & $runner -Stage Validate } $true 0
    $env:TF_CLI_ARGS = $null

    $env:TF_DATA_DIR = 'unexpected'
    Assert-Case 'alternate Terraform data dir rejected' { & $runner -Stage Network } $true 0
    $env:TF_DATA_DIR = $null

    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $workspace) | Out-Null
    Set-Content -LiteralPath $workspace -Value 'unexpected'
    Assert-Case 'local nondefault workspace rejected before any CLI' { & $runner -Stage Network } $true 0
    Set-Content -LiteralPath $workspace -Value 'default'

    Assert-Case 'cluster requires admin CIDRs' { & $runner -Stage Cluster } $true 0
    Assert-Case 'cluster rejects public wildcard' { & $runner -Stage Cluster -AdminCidrs '0.0.0.0/0' } $true 0
    Assert-Case 'cluster rejects malformed address' { & $runner -Stage Cluster -AdminCidrs '999.1.1.1/32' } $true 0
    Assert-Case 'plans outside ignored tree rejected' { & $runner -Stage Network -OutputDirectory (Join-Path $repo 'outside-plan') } $true 0

    $global:SeoulPrepWrongAccount = $true
    Assert-Case 'wrong AWS account stops before Terraform' { & $runner -Stage Network } $true 0
    $global:SeoulPrepWrongAccount = $false

    $global:SeoulPrepMissingState = $true
    Assert-Case 'absent remote state stops before backend init' { & $runner -Stage Network } $true 0
    $global:SeoulPrepMissingState = $false

    $global:SeoulPrepFailInit = $true
    Assert-Case 'init failure cannot proceed to plan' { & $runner -Stage Network } $true 1
    $global:SeoulPrepFailInit = $false

    Assert-Case 'network accepts detailed plan exit2 without apply' { & $runner -Stage Network } $false 2
    $plan = @($global:SeoulPrepCalls | Where-Object { $_.tool -eq 'terraform' -and $_.arguments -contains 'plan' })[0]
    if ($plan.arguments -notcontains '-lock=false' -or $plan.arguments -notcontains '-input=false') { throw 'Read-only plan controls missing.' }
    if ($env:AWS_REGION -ne 'fixture-original-region' -or $env:AWS_ACCESS_KEY_ID) { throw 'Temporary credentials/env were not restored.' }

    $global:SeoulPrepPlanExit = 1
    Assert-Case 'plan failure is propagated' { & $runner -Stage Network } $true 2
    $global:SeoulPrepPlanExit = 2
    Assert-Case 'data forwards reviewed candidate and never applies' { & $runner -Stage Data } $false 2
    Assert-Case 'cluster forwards explicit restricted CIDRs' { & $runner -Stage Cluster -AdminCidrs '192.0.2.10/32' } $false 2
    [pscustomobject]@{ status = 'PASS'; kind = 'CLI_STUB_ONLY'; passed = $passed.Count; cases = @($passed) } | ConvertTo-Json -Depth 4
}
finally {
    if ($null -eq $oldWorkspace) { Remove-Item -LiteralPath $workspace -Force -ErrorAction SilentlyContinue }
    else { Set-Content -LiteralPath $workspace -Value $oldWorkspace -NoNewline }
    foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process') }
    Remove-Item Function:\aws, Function:\terraform -ErrorAction SilentlyContinue
}
