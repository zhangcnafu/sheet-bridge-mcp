param(
    [string]$BrowserPath = 'C:\Program Files\Google\Chrome\Application\chrome.exe',
    [int]$Port = 9222,
    [string]$Url = 'about:blank'
)
$ErrorActionPreference = 'Stop'
if ($Port -lt 1024 -or $Port -gt 65535) { throw 'Port must be 1024..65535' }
if (-not (Test-Path -LiteralPath $BrowserPath -PathType Leaf)) {
    throw 'Browser not found. Pass -BrowserPath for your Chrome or Edge executable.'
}
$projectRoot = Split-Path -Parent $PSScriptRoot
$profile = Join-Path $projectRoot '.state/browser'
New-Item -ItemType Directory -Path $profile -Force | Out-Null
# This is an interactive setup command: the user completes Microsoft sign-in in this window.
Start-Process -FilePath $BrowserPath -ArgumentList @(
    '--remote-debugging-address=127.0.0.1',
    "--remote-debugging-port=$Port",
    ('--user-data-dir="' + $profile + '"'),
    $Url
)
Write-Output "Dedicated browser opened. Sign in manually, then use cdp_url=http://127.0.0.1:$Port."
