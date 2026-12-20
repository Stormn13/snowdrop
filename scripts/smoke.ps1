#requires -Version 5.1
param(
  [string]$OutputsFile = (Join-Path $PSScriptRoot '..\infra\outputs.json'),
  [string]$Region = 'ap-south-1',
  [string]$HostEmail = '',
  [string]$HostPassword = '',
  [string]$Friend1Email = '',
  [string]$Friend1Password = '',
  [string]$Friend2Email = '',
  [string]$Friend2Password = '',
  [switch]$SkipCloudChecks
)

$ErrorActionPreference = 'Stop'

function Resolve-AwsExe {
  $cmd = Get-Command aws -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  $candidate = Join-Path $env:LOCALAPPDATA 'Programs\Amazon\AWSCLIV2\aws.exe'
  if (Test-Path $candidate) { return $candidate }
  throw 'AWS CLI not found on PATH (install AWS CLI v2 first).'
}

if (-not (Test-Path $OutputsFile)) { throw "CDK outputs file not found: $OutputsFile (deploy infra first)." }
$outputs = Get-Content $OutputsFile -Raw | ConvertFrom-Json
$stack = $outputs.SecretSantaStack

$env:SMOKE_API_URL = $stack.ApiUrl
$env:SMOKE_REGION = $Region
$env:SMOKE_CLIENT_ID = $stack.UserPoolClientId
if ($HostEmail) { $env:SMOKE_HOST_EMAIL = $HostEmail }
if ($HostPassword) { $env:SMOKE_HOST_PASSWORD = $HostPassword }
if ($Friend1Email) { $env:SMOKE_FRIEND1_EMAIL = $Friend1Email }
if ($Friend1Password) { $env:SMOKE_FRIEND1_PASSWORD = $Friend1Password }
if ($Friend2Email) { $env:SMOKE_FRIEND2_EMAIL = $Friend2Email }
if ($Friend2Password) { $env:SMOKE_FRIEND2_PASSWORD = $Friend2Password }

$smokePy = Join-Path $PSScriptRoot 'smoke.py'
$runStartMs = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$output = & python $smokePy 2>&1
$exitCode = $LASTEXITCODE
$output | ForEach-Object { Write-Output $_ }
if ($exitCode -ne 0) {
  throw "Smoke tests failed (exit $exitCode)."
}

if ($SkipCloudChecks) {
  Write-Output 'Skipping CloudWatch / DynamoDB checks.'
  exit 0
}

$aws = Resolve-AwsExe
$demoSid = ($output | Select-String -Pattern '^DEMO_SID=(.+)$' | ForEach-Object { $_.Matches[0].Groups[1].Value.Trim() } | Select-Object -First 1)
Write-Output ("`n== DynamoDB key + TTL audit (table {0}) ==" -f $stack.TableName)
$scan = & $aws dynamodb scan --table-name $stack.TableName --region $Region --output json | ConvertFrom-Json
$total = 0; $demo = 0; $real = 0; $history = 0; $missingTtl = 0; $unexpected = 0; $realWithTtl = 0; $sessionItems = 0
foreach ($item in $scan.Items) {
  $pk = $item.PK.S
  $total++
  $hasTtl = $null -ne $item.ttl -and $null -ne $item.ttl.N
  if ($pk.StartsWith('DEMO_SERIES#')) {
    $history++
    if (-not $hasTtl) { $missingTtl++; Write-Output ("  MISSING TTL: " + $pk + " / " + $item.SK.S) }
  } elseif ($pk.StartsWith('DEMO#')) {
    $demo++
    if ($demoSid -and $pk -eq ("DEMO#" + $demoSid)) { $sessionItems++ }
    if (-not $hasTtl) { $missingTtl++; Write-Output ("  MISSING TTL: " + $pk + " / " + $item.SK.S) }
  } elseif ($pk.StartsWith('EX#') -or $pk.StartsWith('SERIES#')) {
    $real++
    if ($hasTtl) { $realWithTtl++; Write-Output ("  UNEXPECTED TTL ON REAL ITEM: " + $pk + " / " + $item.SK.S) }
  } else {
    $unexpected++
    Write-Output ("  UNEXPECTED PK PREFIX: " + $pk)
  }
}
Write-Output ("  scanned={0} demoItems={1} demoHistory={2} realItems={3} sessionItems={4}" -f $total, $demo, $history, $real, $sessionItems)
if ($missingTtl -gt 0) { throw "Demo items missing TTL: $missingTtl" }
if ($realWithTtl -gt 0) { throw "Real items unexpectedly have TTL: $realWithTtl" }
if ($unexpected -gt 0) { throw "Unexpected table keys found: $unexpected" }
if ($demoSid -and $sessionItems -lt 10) { throw "Demo session $demoSid items not found in table (found $sessionItems)." }
Write-Output '  PASS: all demo keys carry TTL; real keys have none; no foreign key prefixes.'

Write-Output "`n== CloudWatch zero-leak audit =="
# CloudWatch Logs ingestion can lag a few seconds behind Lambda responses.
Start-Sleep -Seconds 6
# Audit only streams written during this smoke run. Older streams from previous
# deployments remain until the 7-day retention expires.
$cutoffMs = $runStartMs - 60000
$streamsRaw = & $aws logs describe-log-streams --log-group-name /aws/lambda/secret-santa-api --order-by LastEventTime --descending --max-items 10 --region $Region --query 'logStreams[].logStreamName' --output text
$streamList = @()
if ($streamsRaw) { $streamList = ("$streamsRaw" -split '\s+' | Where-Object { $_ }) }
Write-Output ("  recent streams inspected: {0}" -f $streamList.Count)
$allowedKeys = @(
  'eventType','route','method','status','drawVersion','activeCount','boughtCount',
  'edgesFlipped','unaffectedCount','droppedCount','latencyMs','errorCode','errorType',
  'scopeId','mode'
)
$forbiddenMarkers = @(
  'receiverSub','giverSub','wishlistItems','shippingNote','addressLine',
  'Handmade ceramic mug','Smoke Secret Wishlist 4242','Smoke note 4242','Smoke addr 4242',
  'demo:host','demo:meera','demo:kabir','demo:ananya','demo:rohan','demo:isha'
)
$recordCount = 0; $violations = 0
foreach ($stream in $streamList) {
  $events = & $aws logs get-log-events --log-group-name /aws/lambda/secret-santa-api --log-stream-name "$stream" --region $Region --limit 500 --query 'events[].[timestamp,message]' --output text 2>$null
  if (-not $events) { continue }
  foreach ($line in $events) {
    $text = "$line"
    if ($text -notmatch '^(\d+)\s+(.*)$') { continue }
    $eventTs = [int64]$Matches[1]
    if ($eventTs -lt $cutoffMs) { continue }
    $message = $Matches[2]
    $idx = $message.IndexOf('{"eventType"')
    if ($idx -lt 0) { continue }
    $json = $message.Substring($idx)
    try { $record = $json | ConvertFrom-Json } catch { continue }
    $recordCount++
    foreach ($prop in $record.PSObject.Properties.Name) {
      if ($allowedKeys -notcontains $prop) {
        $violations++
        Write-Output ("  DISALLOWED LOG KEY: " + $prop + " in " + $json)
      }
    }
    foreach ($marker in $forbiddenMarkers) {
      if ($json.Contains($marker)) {
        $violations++
        Write-Output ("  LEAK MARKER '" + $marker + "' in: " + $json)
      }
    }
  }
}
Write-Output ("  scanned {0} structured log records across {1} stream(s)" -f $recordCount, $streamList.Count)
if ($recordCount -lt 5) { throw "Too few structured log records found ($recordCount) - logging may be broken." }
if ($violations -gt 0) { throw "CloudWatch zero-leak audit found $violations violation(s)." }
Write-Output '  PASS: every scanned log record uses whitelisted fields and contains no sensitive markers.'
