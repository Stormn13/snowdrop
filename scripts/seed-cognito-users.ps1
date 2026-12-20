#requires -Version 5.1
param(
  [string]$OutputsFile = (Join-Path $PSScriptRoot '..\infra\outputs.json'),
  [string]$Region = 'ap-south-1',
  [string[]]$Emails = @(
    'santa.host@example.com',
    'santa.friend1@example.com',
    'santa.friend2@example.com'
  ),
  [string]$Password = ''
)

$ErrorActionPreference = 'Continue'

function Resolve-AwsExe {
  $cmd = Get-Command aws -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  $candidate = Join-Path $env:LOCALAPPDATA 'Programs\Amazon\AWSCLIV2\aws.exe'
  if (Test-Path $candidate) { return $candidate }
  throw 'AWS CLI not found on PATH (install AWS CLI v2 first).'
}

function New-TempPassword {
  $alphabet = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'.ToCharArray()
  $suffix = -join (1..10 | ForEach-Object { $alphabet | Get-Random })
  return "Ss1!$suffix"
}

$aws = Resolve-AwsExe
if (-not (Test-Path $OutputsFile)) { throw "CDK outputs file not found: $OutputsFile." }
$outputs = Get-Content $OutputsFile -Raw | ConvertFrom-Json
$stack = $outputs.SecretSantaStack
if (-not $stack -or -not $stack.UserPoolId) { throw 'UserPoolId missing from outputs.' }
$pool = $stack.UserPoolId

Write-Output "Seeding Cognito test accounts in $pool ($Region)"
foreach ($email in $Emails) {
  $exists = $false
  & $aws cognito-idp admin-get-user --user-pool-id $pool --username $email --region $Region --output json 2>$null | Out-Null
  if ($LASTEXITCODE -eq 0) { $exists = $true }

  if (-not $exists) {
    $attrs = @("Name=email,Value=$email", "Name=email_verified,Value=true")
    $createOut = & $aws cognito-idp admin-create-user --user-pool-id $pool --username $email --user-attributes $attrs --message-action SUPPRESS --region $Region --output json 2>&1
    if ($LASTEXITCODE -ne 0) { throw ("Failed to create user $email : " + ($createOut -join ' ')) }
  }

  $pwd = if ($Password) { $Password } else { New-TempPassword }
  $pwdOut = & $aws cognito-idp admin-set-user-password --user-pool-id $pool --username $email --password $pwd --permanent --region $Region --output json 2>&1
  if ($LASTEXITCODE -ne 0) { throw ("Failed to set password for $email : " + ($pwdOut -join ' ')) }

  $action = if ($exists) { 'updated' } else { 'created' }
  # Printed once to the console only; never written to disk or the repository.
  Write-Output ("EMAIL={0} PASSWORD={1} ACTION={2}" -f $email, $pwd, $action)
}
Write-Output 'Done. Use these temporary passwords to sign in; do not commit them anywhere.'
