param(
  [string]$WebhookConfigPath = "data/private/discord-webhooks.json",
  [string]$StatePath = "data/private/discord-message-state.json",
  [string[]]$Channels = @(),
  [switch]$ForceNewPost,
  [switch]$DryRun,
  [switch]$PassThru
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-ObjectPropertyValue {
  param([AllowNull()][object]$InputObject, [string]$Name)
  if ($null -eq $InputObject) { return $null }
  $property = $InputObject.PSObject.Properties[$Name]
  if ($property) { return $property.Value }
  return $null
}

function Invoke-PostScript {
  param(
    [string]$ScriptPath,
    [string]$WebhookUrl,
    [hashtable]$Arguments
  )

  $Arguments.WebhookUrl = $WebhookUrl
  if ($DryRun) { $Arguments.DryRun = $true }
  if ($ScriptPath -eq "scripts/post-discord-format-status.ps1") {
    $Arguments.TestingStackSafeMode = $true
  }

  # Keep the original ErrorRecord so HTTP status survives the call.
  & $ScriptPath @Arguments | Out-Host
}

if (-not (Test-Path -LiteralPath $WebhookConfigPath)) {
  throw "Missing webhook config at '$WebhookConfigPath'. Copy data/private/discord-webhooks.example.json to that path and fill in the channel webhook URLs."
}

$config = Get-Content -LiteralPath (Resolve-Path -LiteralPath $WebhookConfigPath).Path -Raw | ConvertFrom-Json
$channelWebhooks = Get-ObjectPropertyValue -InputObject $config -Name "channels"
if ($null -eq $channelWebhooks) {
  throw "Webhook config must include a 'channels' object."
}

$stack = @(
  [pscustomobject]@{ channel = "32-team-redraft-testing"; guideKey = "redraft32"; statusScript = "scripts/post-discord-format-status.ps1"; statusArgs = @{ FormatKey = "redraft32" } },
  [pscustomobject]@{ channel = "best-ball-gauntlet-testing"; guideKey = "bbg"; statusScript = "scripts/post-discord-format-status.ps1"; statusArgs = @{ FormatKey = "bbg" } },
  [pscustomobject]@{ channel = "best-ball-union-testing"; guideKey = "bestball"; statusScript = "scripts/post-discord-bbu-status.ps1"; statusArgs = @{} },
  [pscustomobject]@{ channel = "chopped-testing"; guideKey = "chopped"; statusScript = "scripts/post-discord-format-status.ps1"; statusArgs = @{ FormatKey = "chopped" } },
  [pscustomobject]@{ channel = "co-manager-testing"; guideKey = "comanager"; statusScript = "scripts/post-discord-format-status.ps1"; statusArgs = @{ FormatKey = "comanager" } },
  [pscustomobject]@{ channel = "dynasty-bracket-testing"; guideKey = "dynastybracket"; statusScript = "scripts/post-discord-dynasty-bracket-status.ps1"; statusArgs = @{} },
  [pscustomobject]@{ channel = "dynasty-testing"; guideKey = "dynasty"; statusScript = "scripts/post-discord-format-status.ps1"; statusArgs = @{ FormatKey = "dynasty" } },
  [pscustomobject]@{ channel = "keeper-testing"; guideKey = "keeper"; statusScript = "scripts/post-discord-format-status.ps1"; statusArgs = @{ FormatKey = "keeper" } },
  [pscustomobject]@{ channel = "pickem-testing"; guideKey = "pickem"; statusScript = "scripts/post-discord-format-status.ps1"; statusArgs = @{ FormatKey = "pickem" } },
  [pscustomobject]@{ channel = "redraft-bracket-testing"; guideKey = "bracket"; statusScript = "scripts/post-discord-redraft-bracket-status.ps1"; statusArgs = @{} },
  [pscustomobject]@{ channel = "redraft-testing"; guideKey = "redraft"; statusScript = "scripts/post-discord-redraft-status.ps1"; statusArgs = @{} },
  [pscustomobject]@{ channel = "sacrifice-testing"; guideKey = "sacrifice"; statusScript = "scripts/post-discord-format-status.ps1"; statusArgs = @{ FormatKey = "sacrifice" } }
)

if ($Channels.Count -gt 0) {
  $wanted = @{}
  foreach ($channel in @($Channels | ForEach-Object { ([string]$_) -split "," } | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
    $wanted[$channel] = $true
  }
  $stack = @($stack | Where-Object { $wanted.ContainsKey($_.channel) })
}

$results = foreach ($item in $stack) {
  $webhookUrl = [string](Get-ObjectPropertyValue -InputObject $channelWebhooks -Name $item.channel)
  if ([string]::IsNullOrWhiteSpace($webhookUrl)) {
    [pscustomobject]@{
      channel = $item.channel
      guideKey = $item.guideKey
      status = "skipped"
      reason = "Missing webhook URL"
    }
    continue
  }

  Write-Host ("Posting status board for {0}..." -f $item.channel)
  $statusArgs = @{} + $item.statusArgs
  $statusArgs.StatePath = $StatePath
  if ($ForceNewPost) { $statusArgs.ForceNewPost = $true }
  try {
    Invoke-PostScript -ScriptPath $item.statusScript -WebhookUrl $webhookUrl -Arguments $statusArgs
  } catch {
    $statusProperty = $_.Exception.PSObject.Properties["Response"]
    $status = if ($statusProperty -and $statusProperty.Value) { "HTTP $([int]$statusProperty.Value.StatusCode)" } else { $_.Exception.GetType().Name }
    # Do not print the exception message or response body: either can contain a webhook URL.
    Write-Warning ("{0} failed: {1} in {2} at line {3}." -f $item.channel, $status, $item.statusScript, $_.InvocationInfo.ScriptLineNumber)
    [pscustomobject]@{ channel = $item.channel; guideKey = $item.guideKey; status = "failed"; reason = $status }
    continue
  }

  [pscustomobject]@{
    channel = $item.channel
    guideKey = $item.guideKey
    status = if ($DryRun) { "dry-run" } else { "posted" }
    reason = ""
  }
}

if ($PassThru) {
  $results
} else {
  $posted = @($results | Where-Object { $_.status -in @("posted", "dry-run") }).Count
  $skipped = @($results | Where-Object { $_.status -eq "skipped" }).Count
  $failed = @($results | Where-Object { $_.status -eq "failed" }).Count
  Write-Host ("Testing channel stack complete. Processed: {0}; skipped: {1}; failed: {2}." -f $posted, $skipped, $failed)
  if ($failed -gt 0) {
    throw "$failed testing channel(s) failed; see individual warnings above."
  }
}
