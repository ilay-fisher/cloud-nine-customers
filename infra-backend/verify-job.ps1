# CloudNine UX - read-only check of one job in AWS: DynamoDB rows, reports in S3, bucket privacy, logs.
# Prints PASS or FAIL per check and exits 1 if any check failed. It changes nothing in the account.
# Usage: ./verify-job.ps1 -JobId <id> [-Region us-east-1]

param(
    [Parameter(Mandatory = $true)]
    [string]$JobId,
    [string]$Region = "us-east-1"
)

$ErrorActionPreference = "Stop"
$logGroup = "/ecs/cloud-nine-worker-task"
$script:failed = $false

# Returns the CLI's stdout; throws with its stderr when the call fails.
function Invoke-Aws($argsList) {
    # see deploy.ps1: Windows PowerShell 5.1 and redirected native stderr
    $ErrorActionPreference = "Continue"
    $out = @(& aws @argsList 2>&1)
    if ($LASTEXITCODE -ne 0) { throw (($out | ForEach-Object { "$_" }) -join " ").Trim() }
    return (($out | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] }) -join "`n").Trim()
}

function Write-Check($ok, $check, $detail) {
    if ($ok) {
        Write-Host "PASS  $check"
    } else {
        Write-Host "FAIL  $check : $detail"
        $script:failed = $true
    }
}

# the query values go through a file: inline JSON loses its quotes on the way to the CLI
# Generated files go in a fresh directory of this run's own: a random name, no -Force (an existing
# path is an error), closed to other users before anything is written. The user temp folder on Windows
# is private already. $IsWindows does not exist in Windows PowerShell 5.1.
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("cloud-nine-verify-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    if ([System.IO.Path]::DirectorySeparatorChar -eq '/') {
        & chmod 700 $tmp
        if ($LASTEXITCODE -ne 0) { throw "chmod of the temp directory failed." }
    }
    $valuesPath = "$tmp/query-values.json"
    [System.IO.File]::WriteAllText($valuesPath, (@{ ":j" = @{ S = $JobId } } | ConvertTo-Json -Compress), [System.Text.UTF8Encoding]::new($false))
    $answer = Invoke-Aws @("dynamodb", "query", "--table-name", "CloudNineJobs", "--key-condition-expression", "jobId = :j", "--expression-attribute-values", "file://$valuesPath", "--consistent-read", "--region", $Region, "--output", "json")
    $items = @(($answer | ConvertFrom-Json).Items)
} catch {
    Write-Check $false "query CloudNineJobs for $JobId" "$_"
    exit 1
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}

$meta = $items | Where-Object { $_.itemType.S -eq "METADATA" }
Write-Check ([bool]$meta) "METADATA row" "no METADATA row for job $JobId"

$personas = @($meta.personas.L | ForEach-Object { $_.S } | Where-Object { $_ })
if (-not $personas) {
    $personas = @($items | Where-Object { $_.itemType.S -like "PERSONA#*" } | ForEach-Object { $_.itemType.S.Substring(8) })
}
Write-Check ($personas.Count -gt 0) "requested personas" "none found for job $JobId"

# the bucket the deployed API really reads; the name deploy.ps1 would give it otherwise
try {
    $bucket = Invoke-Aws @("lambda", "get-function-configuration", "--function-name", "cloud-nine-get-job", "--query", "Environment.Variables.REPORTS_BUCKET", "--region", $Region, "--output", "text")
} catch {
    $bucket = "cloud-nine-reports-" + (Invoke-Aws @("sts", "get-caller-identity", "--query", "Account", "--output", "text"))
}

foreach ($persona in $personas) {
    $row = $items | Where-Object { $_.itemType.S -eq "PERSONA#$persona" }
    if (-not $row) {
        Write-Check $false "row PERSONA#$persona" "missing"
        continue
    }
    $status = $row.status.S
    $problems = @()
    if ($status -ne "COMPLETED") {
        $problems += "status is $status $($row.error.S)"
    } else {
        if (-not $row.uxScore.N) { $problems += "no uxScore" }
        if (-not $row.reportKey.S) { $problems += "no reportKey" }
    }
    Write-Check (-not $problems) "row PERSONA#$persona" ($problems -join ", ")

    if ($status -ne "COMPLETED") { continue }
    $key = $row.reportKey.S
    if (-not $key) { $key = "reports/$JobId/$persona/report.json" }
    try {
        Invoke-Aws @("s3api", "head-object", "--bucket", $bucket, "--key", $key, "--region", $Region, "--output", "json") | Out-Null
        Write-Check $true "report.json of $persona"
    } catch {
        Write-Check $false "report.json of $persona" "s3://$bucket/$key : $_"
    }
}

$check = "reports bucket $bucket is not public"
try {
    $block = Invoke-Aws @("s3api", "get-public-access-block", "--bucket", $bucket, "--query", "PublicAccessBlockConfiguration", "--region", $Region, "--output", "json") | ConvertFrom-Json
    $blocked = $block.BlockPublicAcls -and $block.IgnorePublicAcls -and $block.BlockPublicPolicy -and $block.RestrictPublicBuckets
    Write-Check $blocked $check "public access block is not fully on"
} catch {
    Write-Check $false $check "$_"
}

# streams since the job was created (the last day if that is unknown)
$since = [DateTimeOffset]::UtcNow.AddDays(-1)
if ($meta.createdAt.S) { $since = [DateTimeOffset]$meta.createdAt.S }
$sinceMs = $since.ToUnixTimeMilliseconds()
$check = "log group $logGroup has a stream since the job started"
try {
    $answer = Invoke-Aws @("logs", "describe-log-streams", "--log-group-name", $logGroup, "--order-by", "LastEventTime", "--descending", "--max-items", "20", "--region", $Region, "--output", "json")
    $recent = @(($answer | ConvertFrom-Json).logStreams | Where-Object { $_.creationTime -ge $sinceMs -or $_.lastEventTimestamp -ge $sinceMs })
    Write-Check ($recent.Count -gt 0) $check "no log stream since $($since.ToString('u'))"
} catch {
    Write-Check $false $check "$_"
}

if ($script:failed) { exit 1 }
exit 0
