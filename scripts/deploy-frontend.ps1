#requires -Version 5.1
param(
  [string]$OutputsFile = (Join-Path $PSScriptRoot '..\infra\outputs.json'),
  [string]$Region = 'ap-south-1',
  [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'

function Resolve-AwsExe {
  $cmd = Get-Command aws -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  $candidate = Join-Path $env:LOCALAPPDATA 'Programs\Amazon\AWSCLIV2\aws.exe'
  if (Test-Path $candidate) { return $candidate }
  throw 'AWS CLI not found on PATH (install AWS CLI v2 first).'
}

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontend = Join-Path $root 'frontend'
$aws = Resolve-AwsExe
$npmCmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
if ($npmCmd) { $npmExe = $npmCmd.Source } else { $npmExe = (Get-Command npm -ErrorAction Stop).Source }

if (-not (Test-Path $OutputsFile)) {
  throw "CDK outputs file not found: $OutputsFile (deploy infra first)."
}
$outputs = Get-Content $OutputsFile -Raw | ConvertFrom-Json
$stack = $outputs.SecretSantaStack
if (-not $stack) { throw 'SecretSantaStack outputs missing.' }

$env:VITE_API_BASE_URL = $stack.ApiUrl
$env:VITE_AWS_REGION = $Region
$env:VITE_COGNITO_USER_POOL_ID = $stack.UserPoolId
$env:VITE_COGNITO_CLIENT_ID = $stack.UserPoolClientId

Push-Location $frontend
try {
  if (-not $SkipBuild) {
    if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
      Write-Output 'Installing frontend dependencies...'
      & $npmExe install --no-audit --no-fund
      if ($LASTEXITCODE -ne 0) { throw 'npm install failed.' }
    }
    Write-Output 'Building frontend...'
    & $npmExe run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
  }

  $dist = Join-Path $frontend 'dist'
  if (-not (Test-Path (Join-Path $dist 'index.html'))) { throw 'dist/index.html missing.' }
  $zip = Join-Path ([System.IO.Path]::GetTempPath()) ("secret-santa-frontend-" + [guid]::NewGuid().ToString('N') + ".zip")

  try {
    # Build the zip with forward-slash entry names; PowerShell 5.1 Compress-Archive
    # writes backslash separators that Amplify treats as flat filenames.
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::Open($zip, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
      $distFull = (Resolve-Path $dist).Path.TrimEnd('\')
      Get-ChildItem -Path $dist -Recurse -File | ForEach-Object {
        $rel = $_.FullName.Substring($distFull.Length + 1).Replace('\', '/')
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
          $archive, $_.FullName, $rel, [System.IO.Compression.CompressionLevel]::Optimal
        ) | Out-Null
      }
    } finally {
      $archive.Dispose()
    }
    Write-Output ("Uploading {0:N0} KB to Amplify app {1} ..." -f ((Get-Item $zip).Length / 1KB), $stack.AmplifyAppId)

    $appId = $stack.AmplifyAppId
    $branch = $stack.AmplifyBranchName
    $deployment = & $aws amplify create-deployment --app-id $appId --branch-name $branch --region $Region --output json | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw 'amplify create-deployment failed.' }
    $jobId = $deployment.jobId
    $uploadUrl = $deployment.zipUploadUrl

    $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
    if ($curl) {
      & curl.exe -sS -X PUT -H "Content-Type: application/zip" --upload-file $zip $uploadUrl
      if ($LASTEXITCODE -ne 0) { throw 'Amplify zip upload failed.' }
    } else {
      Invoke-WebRequest -Uri $uploadUrl -Method Put -InFile $zip -ContentType 'application/zip' -UseBasicParsing | Out-Null
    }

    & $aws amplify start-deployment --app-id $appId --branch-name $branch --job-id $jobId --region $Region --output json | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'amplify start-deployment failed.' }

    $status = 'PENDING'
    for ($i = 0; $i -lt 60; $i++) {
      Start-Sleep -Seconds 4
      $status = (& $aws amplify get-job --app-id $appId --branch-name $branch --job-id $jobId --region $Region --query 'job.summary.status' --output text).Trim()
      Write-Output ("Deployment job {0}: {1}" -f $jobId, $status)
      if ($status -in @('SUCCEED', 'FAILED', 'CANCELLED')) { break }
    }
    if ($status -ne 'SUCCEED') { throw "Amplify deployment did not succeed (status: $status)." }
    Write-Output ("Live URL: " + $stack.AmplifyOrigin)
  } finally {
    if (Test-Path $zip) { Remove-Item $zip -Force -ErrorAction SilentlyContinue }
  }
} finally {
  Pop-Location
}
