# CloudNine UX - Automated AWS Deployment Script (Clean Account)
# Covers Features: F01-F10 (Full Serverless + ECS Fargate Stack)
# Runs on Windows PowerShell 5.1 and on PowerShell 7 (also Linux, e.g. AWS CloudShell). Safe to rerun.
# -LlmProvider mock installs without an API key; the worker's findings are then simulated.

param(
    [string]$GeminiApiKey = "",
    [ValidateSet("gemini", "mock")]
    [string]$LlmProvider = "gemini",
    [string]$Region = "us-east-1",
    [string]$GeminiModel = "gemini-3.5-flash-lite",
    [string]$NotificationEmail = "",
    [string]$AdminEmail = "admin@cloudnine-demo.com",
    [Parameter(Mandatory=$true)][string]$AdminPassword,
    [string]$UserEmail = "user@cloudnine-demo.com",
    [Parameter(Mandatory=$true)][string]$UserPassword,
    [switch]$SkipDocker
)

$ErrorActionPreference = "Stop"
$LlmProvider = $LlmProvider.ToLower()
if ($LlmProvider -eq "gemini" -and -not $GeminiApiKey) {
    throw "-GeminiApiKey is required with -LlmProvider gemini. To install without a key use -LlmProvider mock."
}
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
$root = Split-Path -Parent $PSScriptRoot
# Generated files go in a fresh directory of this run's own: a random name, no -Force (an existing
# path is an error), closed to other users before anything is written. The user temp folder on Windows
# is private already. $IsWindows does not exist in Windows PowerShell 5.1.
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("cloud-nine-deploy-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {   # the body is not indented; the finally block at the end removes $tmp
if ([System.IO.Path]::DirectorySeparatorChar -eq '/') {
    & chmod 700 $tmp
    if ($LASTEXITCODE -ne 0) { throw "chmod of the temp directory failed." }
}

function Write-JsonFile($path, $obj) {
    $json = if ($obj -is [string]) { $obj } else { $obj | ConvertTo-Json -Depth 15 }
    [System.IO.File]::WriteAllText($path, $json, $utf8NoBom)
}

# Returns the CLI's stdout only; "" when an -AllowFail call fails, or when the CLI's own output matches
# -IgnoreError (for "already exists" on a rerun). Secrets are masked in the error.
function Invoke-Aws($argsList, [switch]$AllowFail, [string]$IgnoreError = "") {
    # For this call only: under "Stop", Windows PowerShell 5.1 turns redirected native stderr
    # into a terminating error, which would abort even -AllowFail calls.
    $ErrorActionPreference = "Continue"
    $out = @(& aws @argsList 2>&1)
    if ($LASTEXITCODE -ne 0) {
        if ($AllowFail) { return "" }
        $cliOutput = ($out | ForEach-Object { "$_" }) -join "`n"
        if ($IgnoreError -and $cliOutput -match $IgnoreError) { return "" }
        $message = "AWS CLI failed: aws $($argsList -join ' ')`n$cliOutput"
        for ($i = 0; $i -lt $argsList.Count - 1; $i++) {
            if ($argsList[$i] -in "--value", "--password") {
                $message = $message.Replace([string]$argsList[$i + 1], "***")
            }
        }
        throw $message
    }
    $stdout = $out | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] }
    return ($stdout -join "`n").Trim()
}

function Assert-LastExit($step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed." }
}

# Runs docker and throws $failure on a non-zero exit. docker writes progress and errors to stderr, which
# stays on the console ("Continue" for the same Windows PowerShell 5.1 reason as in Invoke-Aws).
function Invoke-Docker($argsList, $failure) {
    $ErrorActionPreference = "Continue"
    & docker @argsList
    if ($LASTEXITCODE -ne 0) { throw $failure }
}

# Free space in GB on the disk holding $path, or $null when it cannot be told: on Windows and macOS
# Docker's data is inside a VM, so the path is not on this machine.
function Get-FreeGB($path) {
    if ([System.IO.Path]::DirectorySeparatorChar -ne '/' -or -not $path) { return $null }
    if (-not (Test-Path $path -ErrorAction SilentlyContinue)) { return $null }
    $fields = -split [string](& df -Pk $path | Select-Object -Last 1)
    if ($LASTEXITCODE -ne 0 -or $fields.Count -lt 4 -or $fields[3] -notmatch '^\d+$') { return $null }
    return [math]::Round([double]$fields[3] / 1MB, 1)   # 1MB kilobytes are one GB
}

if ($env:ProgramFiles -and -not (Get-Command npm.cmd -ErrorAction SilentlyContinue) -and (Test-Path (Join-Path $env:ProgramFiles "nodejs/npm.cmd"))) {
    $env:Path = (Join-Path $env:ProgramFiles "nodejs") + ";$env:Path"
}
# Windows has npm.cmd; Linux shells such as AWS CloudShell have plain npm
$npm = if (Get-Command npm.cmd -ErrorAction SilentlyContinue) { "npm.cmd" } else { "npm" }

# Checked before anything is created in AWS. One build needed about 3.5 GB in a measured run.
$dockerRoot = ""
if (-not $SkipDocker) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "Docker is not installed. Install it, or use -SkipDocker if the worker image is already in ECR."
    }
    $dockerRoot = Invoke-Docker @("info", "--format", "{{.DockerRootDir}}") "Docker is not running. Start it and run the script again."
    Invoke-Docker @("buildx", "version") "docker buildx is required to build the worker image and was not found. Docker Desktop and AWS CloudShell include it; on Linux install the docker-buildx-plugin package (docker-buildx on some distributions)." | Out-Null
    $freeGB = Get-FreeGB $dockerRoot
    if ($null -ne $freeGB -and $freeGB -lt 4) {
        throw "Only $($freeGB.ToString('0.0', [cultureinfo]::InvariantCulture)) GB free on the disk with Docker's data ($dockerRoot). Building the worker image needs about 3.5 GB, so this script asks for 4 GB. 'docker system df' shows what Docker keeps there; remove what you do not need (the script never deletes it) and run again, or use -SkipDocker if the image is already in ECR."
    }
}

Write-Host "=== 1. Checking AWS Account & Default Network ===" -ForegroundColor Cyan
$accountId = Invoke-Aws @("sts", "get-caller-identity", "--query", "Account", "--output", "text")
$roleArn   = "arn:aws:iam::${accountId}:role/LabRole"
$vpcId     = Invoke-Aws @("ec2", "describe-vpcs", "--filters", "Name=isDefault,Values=true", "--region", $Region, "--query", "Vpcs[0].VpcId", "--output", "text")
$subnets   = (Invoke-Aws @("ec2", "describe-subnets", "--filters", "Name=vpc-id,Values=$vpcId", "--region", $Region, "--query", "Subnets[0:2].SubnetId", "--output", "json") | ConvertFrom-Json)
$sgId      = Invoke-Aws @("ec2", "describe-security-groups", "--filters", "Name=vpc-id,Values=$vpcId", "Name=group-name,Values=default", "--region", $Region, "--query", "SecurityGroups[0].GroupId", "--output", "text")

$tableName      = "CloudNineJobs"
$reportsBucket  = "cloud-nine-reports-$accountId"
$frontendBucket = "cloud-nine-frontend-$accountId"
$demoBucket     = "cloud-nine-demo-$accountId"
$frontendUrl    = "http://$frontendBucket.s3-website-$Region.amazonaws.com"
$demoUrl        = "http://$demoBucket.s3-website-$Region.amazonaws.com"
Write-Host "Account: $accountId | VPC: $vpcId | Role: LabRole" -ForegroundColor Green

Write-Host "`n=== 2. DynamoDB Table ($tableName) ===" -ForegroundColor Cyan
$existingTable = Invoke-Aws @("dynamodb", "describe-table", "--table-name", $tableName, "--region", $Region, "--query", "Table.TableName", "--output", "text") -AllowFail
if ($existingTable -ne $tableName) {
    Invoke-Aws @("dynamodb", "create-table", "--table-name", $tableName, "--attribute-definitions", "AttributeName=jobId,AttributeType=S", "AttributeName=itemType,AttributeType=S", "--key-schema", "AttributeName=jobId,KeyType=HASH", "AttributeName=itemType,KeyType=RANGE", "--billing-mode", "PAY_PER_REQUEST", "--region", $Region) | Out-Null
    Invoke-Aws @("dynamodb", "wait", "table-exists", "--table-name", $tableName, "--region", $Region) | Out-Null
}
Write-Host "DynamoDB ready." -ForegroundColor Green

Write-Host "`n=== 3. S3 Buckets, Static Hosting, CORS & 30-Day Lifecycle ===" -ForegroundColor Cyan
# The reports bucket stays fully private (get-job hands out presigned URLs). The two site buckets
# must allow a public bucket policy, or S3 rejects it.
foreach ($b in @($reportsBucket, $frontendBucket, $demoBucket)) {
    Invoke-Aws @("s3api", "create-bucket", "--bucket", $b, "--region", $Region) -AllowFail | Out-Null
    $blockPolicy = if ($b -eq $reportsBucket) { "true" } else { "false" }
    Invoke-Aws @("s3api", "put-public-access-block", "--bucket", $b, "--public-access-block-configuration", "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=$blockPolicy,RestrictPublicBuckets=$blockPolicy", "--region", $Region) | Out-Null
    Start-Sleep -Seconds 2
    if ($b -eq $reportsBucket) {
        # an earlier version of this script made the reports bucket public
        Invoke-Aws @("s3api", "delete-bucket-policy", "--bucket", $b, "--region", $Region) | Out-Null
        continue
    }
    $polPath = "$tmp/policy-$b.json"
    Write-JsonFile $polPath @{
        Version   = "2012-10-17"
        Statement = @(@{
            Sid       = "PublicReadGetObject"
            Effect    = "Allow"
            Principal = "*"
            Action    = "s3:GetObject"
            Resource  = "arn:aws:s3:::$b/*"
        })
    }
    Invoke-Aws @("s3api", "put-bucket-policy", "--bucket", $b, "--policy", "file://$polPath", "--region", $Region) | Out-Null
}

foreach ($siteBucket in @($frontendBucket, $demoBucket)) {
    Invoke-Aws @("s3", "website", "s3://$siteBucket/", "--index-document", "index.html", "--error-document", "index.html", "--region", $Region) | Out-Null
}

$corsPath = "$tmp/reports-cors.json"
Write-JsonFile $corsPath @{
    CORSRules = @(@{
        AllowedHeaders = @("*")
        AllowedMethods = @("GET", "HEAD")
        AllowedOrigins = @("*")
        ExposeHeaders  = @("ETag")
        MaxAgeSeconds  = 3000
    })
}
Invoke-Aws @("s3api", "put-bucket-cors", "--bucket", $reportsBucket, "--cors-configuration", "file://$corsPath", "--region", $Region) | Out-Null

$lcPath = "$tmp/reports-lifecycle.json"
Write-JsonFile $lcPath @{
    Rules = @(@{
        ID         = "ExpireAuditArtifacts30Days"
        Status     = "Enabled"
        Filter     = @{ Prefix = "" }
        Expiration = @{ Days = 30 }
    })
}
Invoke-Aws @("s3api", "put-bucket-lifecycle-configuration", "--bucket", $reportsBucket, "--lifecycle-configuration", "file://$lcPath", "--region", $Region) | Out-Null
Write-Host "S3 buckets configured." -ForegroundColor Green

Write-Host "`n=== 4. SNS Topic ===" -ForegroundColor Cyan
$topicArn = Invoke-Aws @("sns", "create-topic", "--name", "cloud-nine-notifications", "--region", $Region, "--query", "TopicArn", "--output", "text")
if ($NotificationEmail) {
    Invoke-Aws @("sns", "subscribe", "--topic-arn", $topicArn, "--protocol", "email", "--notification-endpoint", $NotificationEmail, "--region", $Region) | Out-Null
    Write-Host "SNS email subscription sent to $NotificationEmail (confirm via inbox)." -ForegroundColor Yellow
}

Write-Host "`n=== 5. Cognito User Pool, RBAC Groups & Seed Users ===" -ForegroundColor Cyan
$poolId = Invoke-Aws @("cognito-idp", "list-user-pools", "--max-results", "30", "--region", $Region, "--query", "UserPools[?Name=='cloud-nine-users'].Id | [0]", "--output", "text")
if (-not $poolId -or $poolId -eq "None") {
    $poolId = Invoke-Aws @("cognito-idp", "create-user-pool", "--pool-name", "cloud-nine-users", "--username-attributes", "email", "--auto-verified-attributes", "email", "--region", $Region, "--query", "UserPool.Id", "--output", "text")
}
$clientId = Invoke-Aws @("cognito-idp", "list-user-pool-clients", "--user-pool-id", $poolId, "--max-results", "10", "--region", $Region, "--query", "UserPoolClients[?ClientName=='cloud-nine-web-client'].ClientId | [0]", "--output", "text")
if (-not $clientId -or $clientId -eq "None") {
    $clientId = Invoke-Aws @("cognito-idp", "create-user-pool-client", "--user-pool-id", $poolId, "--client-name", "cloud-nine-web-client", "--no-generate-secret", "--explicit-auth-flows", "ALLOW_USER_PASSWORD_AUTH", "ALLOW_REFRESH_TOKEN_AUTH", "ALLOW_USER_SRP_AUTH", "--region", $Region, "--query", "UserPoolClient.ClientId", "--output", "text")
}

Invoke-Aws @("cognito-idp", "create-group", "--user-pool-id", $poolId, "--group-name", "Admins", "--precedence", "1", "--region", $Region) -AllowFail | Out-Null
Invoke-Aws @("cognito-idp", "create-group", "--user-pool-id", $poolId, "--group-name", "Users", "--precedence", "10", "--region", $Region) -AllowFail | Out-Null

foreach ($u in @(@{ Email = $AdminEmail; Pass = $AdminPassword; Group = "Admins" }, @{ Email = $UserEmail; Pass = $UserPassword; Group = "Users" })) {
    Invoke-Aws @("cognito-idp", "admin-create-user", "--user-pool-id", $poolId, "--username", $u.Email, "--user-attributes", "Name=email,Value=$($u.Email)", "Name=email_verified,Value=true", "--message-action", "SUPPRESS", "--region", $Region) -AllowFail | Out-Null
    Invoke-Aws @("cognito-idp", "admin-set-user-password", "--user-pool-id", $poolId, "--username", $u.Email, "--password", $u.Pass, "--permanent", "--region", $Region) | Out-Null
    Invoke-Aws @("cognito-idp", "admin-add-user-to-group", "--user-pool-id", $poolId, "--username", $u.Email, "--group-name", $u.Group, "--region", $Region) | Out-Null
}
Write-Host "Cognito ready: Pool=$poolId | Client=$clientId" -ForegroundColor Green

Write-Host "`n=== 6. ECR Repository & Worker Docker Image ===" -ForegroundColor Cyan
$repoUri = "$accountId.dkr.ecr.$Region.amazonaws.com/cloud-nine-worker"
Invoke-Aws @("ecr", "create-repository", "--repository-name", "cloud-nine-worker", "--region", $Region) -AllowFail | Out-Null
if (-not $SkipDocker) {
    Write-Host "Building the worker image and pushing it to ECR. This takes a few minutes."
    $ecrPass = Invoke-Aws @("ecr", "get-login-password", "--region", $Region)
    $ecrPass | docker login --username AWS --password-stdin "$accountId.dkr.ecr.$Region.amazonaws.com"
    if ($LASTEXITCODE -ne 0) { throw "Docker login failed." }
    # A docker-container builder pushes without unpacking the Playwright base image into Docker's own
    # storage (see worker/Dockerfile). It is this run's own, and is removed with its cache below.
    $builder = "cloud-nine-builder-" + [guid]::NewGuid().ToString("N").Substring(0, 12)
    $buildFailed = "Docker build or push failed; docker's own error is above. 'no space left on device' or 'ResourceExhausted' means the disk is full: check 'docker system df' and 'docker buildx ls' (an interrupted run can leave a cloud-nine-builder-* behind; remove it with 'docker buildx rm <name>')."
    $freeGB = Get-FreeGB $dockerRoot
    if ($null -ne $freeGB) { $buildFailed += " Free before the build: $($freeGB.ToString('0.0', [cultureinfo]::InvariantCulture)) GB." }
    Invoke-Docker @("buildx", "create", "--name", $builder, "--driver", "docker-container") "Could not create the buildx builder." | Out-Null
    Push-Location "$root/worker"
    try {
        # linux/amd64 because the Fargate task is x86_64, also when this machine is arm64
        Invoke-Docker @("buildx", "build", "--builder", $builder, "--platform", "linux/amd64", "--provenance=false", "--tag", "${repoUri}:latest", "--push", ".") $buildFailed
    } finally {
        Pop-Location
        try {
            Invoke-Docker @("buildx", "rm", $builder) "exit code not zero" | Out-Null
        } catch {
            Write-Warning "Could not remove the buildx builder. Remove it with: docker buildx rm $builder"
        }
    }
    Write-Host "Worker image pushed to ${repoUri}:latest" -ForegroundColor Green
}

Write-Host "`n=== 7. ECS Fargate Cluster & Task Definition ===" -ForegroundColor Cyan
Invoke-Aws @("logs", "create-log-group", "--log-group-name", "/ecs/cloud-nine-worker-task", "--region", $Region) -AllowFail | Out-Null
Invoke-Aws @("logs", "put-retention-policy", "--log-group-name", "/ecs/cloud-nine-worker-task", "--retention-in-days", "14", "--region", $Region) -AllowFail | Out-Null
Invoke-Aws @("ecs", "create-cluster", "--cluster-name", "cloud-nine-cluster", "--region", $Region) -IgnoreError "already exists" | Out-Null

$tdPath = "$tmp/ecs-taskdef.json"
$container = @{
    name             = "cloud-nine-worker"
    image            = "${repoUri}:latest"
    essential        = $true
    environment      = @(
        @{ name = "S3_BUCKET"; value = $reportsBucket },
        @{ name = "JOBS_TABLE"; value = $tableName },
        @{ name = "LLM_PROVIDER"; value = $LlmProvider },
        @{ name = "GEMINI_MODEL"; value = $GeminiModel }
    )
    logConfiguration = @{
        logDriver = "awslogs"
        options   = @{
            "awslogs-group"         = "/ecs/cloud-nine-worker-task"
            "awslogs-region"        = $Region
            "awslogs-stream-prefix" = "ecs"
        }
    }
}
if ($LlmProvider -eq "gemini") {
    Invoke-Aws @("ssm", "put-parameter", "--name", "/cloud-nine/gemini-api-key", "--value", $GeminiApiKey, "--type", "SecureString", "--overwrite", "--region", $Region) | Out-Null
    $container.secrets = @(@{ name = "GEMINI_API_KEY"; valueFrom = "arn:aws:ssm:${Region}:${accountId}:parameter/cloud-nine/gemini-api-key" })
}
Write-JsonFile $tdPath @{
    family                  = "cloud-nine-worker-task"
    networkMode             = "awsvpc"
    requiresCompatibilities = @("FARGATE")
    cpu                     = "2048"
    memory                  = "4096"
    executionRoleArn        = $roleArn
    taskRoleArn             = $roleArn
    containerDefinitions    = @($container)
}
Invoke-Aws @("ecs", "register-task-definition", "--cli-input-json", "file://$tdPath", "--region", $Region) | Out-Null
Write-Host "ECS cluster & task definition registered." -ForegroundColor Green

Write-Host "`n=== 8. Deploying Lambda Functions ===" -ForegroundColor Cyan
function Deploy-Lambda($fnName, $envMap) {
    Write-Host "Deploying $fnName"
    $srcDir  = "$root/aws-export/lambdas/$fnName"
    $zipPath = "$tmp/$fnName.zip"
    Remove-Item $zipPath -ErrorAction SilentlyContinue
    Compress-Archive -Path "$srcDir/*" -DestinationPath $zipPath -Force

    $envPath = "$tmp/env-$fnName.json"
    Write-JsonFile $envPath @{ Variables = $envMap }

    $exists = Invoke-Aws @("lambda", "get-function", "--function-name", $fnName, "--region", $Region, "--query", "Configuration.FunctionName", "--output", "text") -AllowFail
    if ($exists -eq $fnName) {
        # a run that was cut off can leave an update still in progress
        Invoke-Aws @("lambda", "wait", "function-updated", "--function-name", $fnName, "--region", $Region) | Out-Null
        Invoke-Aws @("lambda", "update-function-code", "--function-name", $fnName, "--zip-file", "fileb://$zipPath", "--region", $Region) | Out-Null
        Invoke-Aws @("lambda", "wait", "function-updated", "--function-name", $fnName, "--region", $Region) | Out-Null
        Invoke-Aws @("lambda", "update-function-configuration", "--function-name", $fnName, "--environment", "file://$envPath", "--timeout", "30", "--memory-size", "256", "--region", $Region) | Out-Null
    } else {
        Invoke-Aws @("lambda", "create-function", "--function-name", $fnName, "--runtime", "python3.12", "--role", $roleArn, "--handler", "lambda_function.lambda_handler", "--zip-file", "fileb://$zipPath", "--timeout", "30", "--memory-size", "256", "--environment", "file://$envPath", "--region", $Region) | Out-Null
    }
    Invoke-Aws @("lambda", "wait", "function-active-v2", "--function-name", $fnName, "--region", $Region) | Out-Null
    return Invoke-Aws @("lambda", "get-function", "--function-name", $fnName, "--region", $Region, "--query", "Configuration.FunctionArn", "--output", "text")
}

$finalizeArn = Deploy-Lambda "cloud-nine-finalize-job" @{ TABLE_NAME = $tableName; FRONTEND_URL = $frontendUrl }
$listArn     = Deploy-Lambda "cloud-nine-list-jobs"    @{ TABLE_NAME = $tableName }
$getArn      = Deploy-Lambda "cloud-nine-get-job"      @{ TABLE_NAME = $tableName; REPORTS_BUCKET = $reportsBucket }
$deleteArn   = Deploy-Lambda "cloud-nine-delete-job"   @{ TABLE_NAME = $tableName; REPORTS_BUCKET = $reportsBucket }

Write-Host "`n=== 9. Step Functions Orchestrator ===" -ForegroundColor Cyan
$sfnDefPath = "$tmp/sfn-def.json"
Write-JsonFile $sfnDefPath @{
    Comment       = "Cloud Nine Customers - Parallel Persona UX Testing Orchestrator"
    QueryLanguage = "JSONPath"
    StartAt       = "RunPersonasInParallel"
    States        = @{
        RunPersonasInParallel = @{
            Type           = "Map"
            ItemsPath      = '$.personas'
            MaxConcurrency = 3
            ItemSelector   = @{
                "jobId.$"     = '$.jobId'
                "url.$"       = '$.url'
                "goal.$"      = '$.goal'
                "viewport.$"  = '$.viewport'
                "personaId.$" = '$$.Map.Item.Value'
            }
            ItemProcessor  = @{
                ProcessorConfig = @{ Mode = "INLINE" }
                StartAt         = "RunPersonaWorker"
                States          = @{
                    RunPersonaWorker = @{
                        TimeoutSeconds = 420
                        Type       = "Task"
                        Resource   = "arn:aws:states:::ecs:runTask.sync"
                        Parameters = @{
                            LaunchType           = "FARGATE"
                            Cluster              = "arn:aws:ecs:${Region}:${accountId}:cluster/cloud-nine-cluster"
                            TaskDefinition       = "cloud-nine-worker-task"
                            NetworkConfiguration = @{
                                AwsvpcConfiguration = @{
                                    Subnets        = @($subnets)
                                    SecurityGroups = @($sgId)
                                    AssignPublicIp = "ENABLED"
                                }
                            }
                            Overrides            = @{
                                ContainerOverrides = @(@{
                                    Name        = "cloud-nine-worker"
                                    Environment = @(
                                        @{ Name = "JOB_ID"; "Value.$" = '$.jobId' },
                                        @{ Name = "PERSONA"; "Value.$" = '$.personaId' },
                                        @{ Name = "URL"; "Value.$" = '$.url' },
                                        @{ Name = "GOAL"; "Value.$" = '$.goal' },
                                        @{ Name = "VIEWPORT"; "Value.$" = '$.viewport' }
                                    )
                                })
                            }
                        }
                        Catch      = @(@{ ErrorEquals = @("States.ALL"); ResultPath = '$.error'; Next = "PersonaWorkerFailed" })
                        End        = $true
                    }
                    PersonaWorkerFailed = @{ Type = "Pass"; End = $true }
                }
            }
            ResultPath     = '$.mapResults'
            Next           = "FinalizeJob"
        }
        FinalizeJob = @{
            Type       = "Task"
            Resource   = "arn:aws:states:::lambda:invoke"
            Parameters = @{ FunctionName = $finalizeArn; Payload = @{ "jobId.$" = '$.jobId' } }
            Next       = "NotifyCompletion"
        }
        NotifyCompletion = @{
            Type       = "Task"
            Resource   = "arn:aws:states:::sns:publish"
            Parameters = @{
                TopicArn    = $topicArn
                "Subject.$" = '$.Payload.notificationSubject'
                "Message.$" = '$.Payload.notificationMessage'
            }
            ResultPath = '$.snsResult'
            Catch      = @(@{ ErrorEquals = @("States.ALL"); ResultPath = '$.notifyError'; Next = "NotificationSkipped" })
            End        = $true
        }
        NotificationSkipped = @{ Type = "Pass"; End = $true }
    }
}

$sfnArn = Invoke-Aws @("stepfunctions", "list-state-machines", "--region", $Region, "--query", "stateMachines[?name=='cloud-nine-orchestrator'].stateMachineArn | [0]", "--output", "text")
if ($sfnArn -and $sfnArn -ne "None") {
    Invoke-Aws @("stepfunctions", "update-state-machine", "--state-machine-arn", $sfnArn, "--definition", "file://$sfnDefPath", "--role-arn", $roleArn, "--region", $Region) | Out-Null
} else {
    $sfnArn = Invoke-Aws @("stepfunctions", "create-state-machine", "--name", "cloud-nine-orchestrator", "--definition", "file://$sfnDefPath", "--role-arn", $roleArn, "--region", $Region, "--query", "stateMachineArn", "--output", "text")
}
$createArn = Deploy-Lambda "cloud-nine-create-job" @{ TABLE_NAME = $tableName; STATE_MACHINE_ARN = $sfnArn }
Write-Host "Step Functions & all 5 Lambdas ready." -ForegroundColor Green

Write-Host "`n=== 10. HTTP API Gateway + Cognito JWT Authorizer ===" -ForegroundColor Cyan
$apiId = Invoke-Aws @("apigatewayv2", "get-apis", "--region", $Region, "--query", "Items[?Name=='cloud-nine-api'].ApiId | [0]", "--output", "text")
$corsApiPath = "$tmp/api-cors.json"
Write-JsonFile $corsApiPath @{
    AllowOrigins = @("*")
    AllowMethods = @("GET", "POST", "DELETE", "OPTIONS")
    AllowHeaders = @("Content-Type", "Authorization")
}
if (-not $apiId -or $apiId -eq "None") {
    $apiId = Invoke-Aws @("apigatewayv2", "create-api", "--name", "cloud-nine-api", "--protocol-type", "HTTP", "--cors-configuration", "file://$corsApiPath", "--region", $Region, "--query", "ApiId", "--output", "text")
}
$apiEndpoint = Invoke-Aws @("apigatewayv2", "get-api", "--api-id", $apiId, "--region", $Region, "--query", "ApiEndpoint", "--output", "text")

$jwtPath = "$tmp/jwt-config.json"
Write-JsonFile $jwtPath @{
    Audience = @($clientId)
    Issuer   = "https://cognito-idp.$Region.amazonaws.com/$poolId"
}
$authId = Invoke-Aws @("apigatewayv2", "get-authorizers", "--api-id", $apiId, "--region", $Region, "--query", "Items[?Name=='CognitoJWT'].AuthorizerId | [0]", "--output", "text")
if (-not $authId -or $authId -eq "None") {
    $authId = Invoke-Aws @("apigatewayv2", "create-authorizer", "--api-id", $apiId, "--name", "CognitoJWT", "--authorizer-type", "JWT", "--identity-source", '$request.header.Authorization', "--jwt-configuration", "file://$jwtPath", "--region", $Region, "--query", "AuthorizerId", "--output", "text")
}

$routes = @(
    @{ Key = "POST /jobs";          FnName = "cloud-nine-create-job"; FnArn = $createArn },
    @{ Key = "GET /jobs";           FnName = "cloud-nine-list-jobs";  FnArn = $listArn },
    @{ Key = "GET /jobs/{jobId}";   FnName = "cloud-nine-get-job";    FnArn = $getArn },
    @{ Key = "DELETE /jobs/{jobId}"; FnName = "cloud-nine-delete-job"; FnArn = $deleteArn }
)
# A route that is already there keeps its integration; creating one on every run left unused copies.
$haveRoutes = @((Invoke-Aws @("apigatewayv2", "get-routes", "--api-id", $apiId, "--region", $Region, "--output", "json") | ConvertFrom-Json).Items | ForEach-Object { $_.RouteKey })
foreach ($r in $routes) {
    if ($haveRoutes -cnotcontains $r.Key) {
        $intId = Invoke-Aws @("apigatewayv2", "create-integration", "--api-id", $apiId, "--integration-type", "AWS_PROXY", "--integration-uri", $r.FnArn, "--payload-format-version", "2.0", "--region", $Region, "--query", "IntegrationId", "--output", "text")
        try {
            Invoke-Aws @("apigatewayv2", "create-route", "--api-id", $apiId, "--route-key", $r.Key, "--authorization-type", "JWT", "--authorizer-id", $authId, "--target", "integrations/$intId", "--region", $Region) -IgnoreError "already exists" | Out-Null
        } catch {
            # without its route the new integration would stay unused: the next run creates another one
            $routeError = $_
            try {
                Invoke-Aws @("apigatewayv2", "delete-integration", "--api-id", $apiId, "--integration-id", $intId, "--region", $Region) | Out-Null
            } catch {
                Write-Warning "Could not delete the unused API integration $intId."
            }
            throw $routeError
        }
    }
    Invoke-Aws @("lambda", "add-permission", "--function-name", $r.FnName, "--statement-id", "apigw-$apiId", "--action", "lambda:InvokeFunction", "--principal", "apigateway.amazonaws.com", "--source-arn", "arn:aws:execute-api:${Region}:${accountId}:${apiId}/*/*", "--region", $Region) -IgnoreError "already exists" | Out-Null
}
Invoke-Aws @("apigatewayv2", "create-stage", "--api-id", $apiId, "--stage-name", '$default', "--auto-deploy", "--region", $Region) -IgnoreError "already exists" | Out-Null
Write-Host "API Gateway ready: $apiEndpoint" -ForegroundColor Green

Write-Host "`n=== 11. CloudWatch Alarms (Observability) ===" -ForegroundColor Cyan
Invoke-Aws @("cloudwatch", "put-metric-alarm", "--alarm-name", "CloudNine-Orchestrator-Failures", "--namespace", "AWS/States", "--metric-name", "ExecutionsFailed", "--dimensions", "Name=StateMachineArn,Value=$sfnArn", "--statistic", "Sum", "--period", "300", "--evaluation-periods", "1", "--threshold", "1", "--comparison-operator", "GreaterThanOrEqualToThreshold", "--alarm-actions", $topicArn, "--region", $Region) | Out-Null
Invoke-Aws @("cloudwatch", "put-metric-alarm", "--alarm-name", "CloudNine-API-5xx", "--namespace", "AWS/ApiGateway", "--metric-name", "5xx", "--dimensions", "Name=ApiId,Value=$apiId", "--statistic", "Sum", "--period", "300", "--evaluation-periods", "1", "--threshold", "1", "--comparison-operator", "GreaterThanOrEqualToThreshold", "--alarm-actions", $topicArn, "--region", $Region) | Out-Null

Write-Host "`n=== 12. Building & Deploying Demo Site and Frontend ===" -ForegroundColor Cyan
Push-Location "$root/demo-site"
try {
    & $npm install
    Assert-LastExit "npm install"
    & $npm run build
    Assert-LastExit "npm run build"
    Invoke-Aws @("s3", "sync", "dist", "s3://$demoBucket", "--delete", "--region", $Region) | Out-Null
} finally { Pop-Location }

$envContent = @"
VITE_API_URL=$apiEndpoint
VITE_AWS_REGION=$Region
VITE_USER_POOL_ID=$poolId
VITE_USER_POOL_CLIENT_ID=$clientId
VITE_DEMO_URL=$demoUrl
"@
[System.IO.File]::WriteAllText("$root/frontend/.env", $envContent, $utf8NoBom)

Push-Location "$root/frontend"
try {
    & $npm install
    Assert-LastExit "npm install"
    & $npm run build
    Assert-LastExit "npm run build"
    Invoke-Aws @("s3", "sync", "dist", "s3://$frontendBucket", "--delete", "--region", $Region) | Out-Null
} finally { Pop-Location }

Write-Host "`n=============================================" -ForegroundColor Green
Write-Host " CloudNine UX Deployed Successfully!" -ForegroundColor Green
Write-Host "=============================================" -ForegroundColor Green
Write-Host "Frontend URL : $frontendUrl"
Write-Host "Demo Shop URL: $demoUrl"
Write-Host "API Endpoint : $apiEndpoint"
Write-Host "Cognito Pool : $poolId"
if ($LlmProvider -eq "mock") { Write-Host "LLM provider : mock (the findings in reports are simulated)" }
Write-Host "Admin Login  : $AdminEmail (password provided via parameter)"
Write-Host "User Login   : $UserEmail (password provided via parameter)"
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
