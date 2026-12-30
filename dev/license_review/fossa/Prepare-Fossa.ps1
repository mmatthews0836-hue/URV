<#
.SYNOPSIS
Validate and prepare FOSSA CLI analysis for URV without uploading by default.

.DESCRIPTION
This script never creates or asks for API credentials, and it never runs
"fossa analyze" unless the caller supplies both -AuthorizeUpload and the
interactive confirmation word UPLOAD. Without -AuthorizeUpload it only checks
the local FOSSA CLI, validates the configuration paths, and runs local target
discovery. It does not install tools.

.PARAMETER FossaExe
FOSSA CLI command name or path. Must already be installed by the user.

.PARAMETER OutputDirectory
Directory for the script log. Defaults to a folder under the system temp dir.

.PARAMETER AuthorizeUpload
Explicitly authorizes "fossa analyze". Requires FOSSA_API_KEY in the existing
environment and an interactive UPLOAD confirmation. Not used by default.
#>
[CmdletBinding()]
param(
    [string]$FossaExe = "fossa",
    [string]$OutputDirectory = "",
    [switch]$AuthorizeUpload
)

$ErrorActionPreference = "Stop"

$scriptDir = $PSScriptRoot
$reviewDir = Split-Path -Parent $scriptDir
$devDir = Split-Path -Parent $reviewDir
$repoRoot = Split-Path -Parent $devDir
$configPath = Join-Path $scriptDir ".fossa.yml"

if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path ([System.IO.Path]::GetTempPath()) "urv-license-review\fossa"
}
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$logPath = Join-Path $OutputDirectory "fossa-command-log.txt"

function Write-Log {
    param([string]$Message)
    $line = "[{0}] {1}" -f (Get-Date).ToString("o"), $Message
    Write-Host $Message
    Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
}

Write-Log "Repository root: $repoRoot"
Write-Log "FOSSA config: $configPath"
Write-Log "Output log: $logPath"

if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) {
    throw "FOSSA configuration is missing: $configPath"
}
$configLines = Get-Content -LiteralPath $configPath
if (-not ($configLines | Where-Object { $_ -match '^\s*version:\s*3\s*$' })) {
    throw "FOSSA configuration must declare version: 3."
}
$configPaths = @()
foreach ($line in $configLines) {
    if ($line -match '^\s*path:\s*([^\s#]+)') {
        $configPaths += $Matches[1].Trim('"', "'")
    }
}
if ($configPaths.Count -eq 0) {
    throw "FOSSA configuration has no target path."
}
foreach ($relative in $configPaths) {
    $target = Join-Path $repoRoot $relative
    if (-not (Test-Path -LiteralPath $target)) {
        throw "Configured FOSSA target does not exist: $target"
    }
    if (Test-Path -LiteralPath $target -PathType Container) {
        Write-Log "Configured target directory exists: $relative"
    } else {
        Write-Log "Configured target file exists: $relative"
    }
}

$fossaCommand = Get-Command $FossaExe -ErrorAction SilentlyContinue
if ($null -eq $fossaCommand) {
    throw "FOSSA CLI was not found ('$FossaExe'). Install it separately; this script does not install tools."
}
$fossaPath = $fossaCommand.Source
Write-Log "FOSSA CLI: $fossaPath"

function Invoke-FossaNative {
    param([string[]]$Arguments)
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $nativeOutput = & $fossaPath @Arguments 2>&1
        $nativeExit = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }
    return [pscustomobject]@{ ExitCode = $nativeExit; Output = $nativeOutput }
}

Push-Location -LiteralPath $repoRoot
try {
    $versionResult = Invoke-FossaNative -Arguments @("--version")
    if ($versionResult.ExitCode -ne 0) {
        $versionResult = Invoke-FossaNative -Arguments @("version")
    }
    if ($versionResult.ExitCode -ne 0) {
        throw "Could not read the FOSSA CLI version."
    }
    Write-Log ("FOSSA version: " + (($versionResult.Output | Out-String).Trim()))

    # Local target discovery only. No source or dependency data is uploaded.
    Write-Log "Running local target discovery (fossa list-targets). No upload is performed."
    $discoveryResult = Invoke-FossaNative -Arguments @("list-targets", "--config", $configPath)
    if ($discoveryResult.Output) {
        $discoveryText = ($discoveryResult.Output | Out-String).Trim()
        Write-Log ("Target discovery output:`n" + $discoveryText)
    }
    if ($discoveryResult.ExitCode -ne 0) {
        throw "Local FOSSA target discovery failed. Check 'fossa list-targets --help' for your installed CLI version and confirm the pip target path."
    }

    if (-not $AuthorizeUpload) {
        Write-Log "No upload performed. External transmission is disabled without -AuthorizeUpload."
        Write-Log "Manual upload command after explicit authorization: fossa analyze --config `"$configPath`" (run from $repoRoot)"
        Write-Log "This script does not create or request API credentials."
        exit 0
    }

    if ([string]::IsNullOrWhiteSpace($env:FOSSA_API_KEY)) {
        throw "FOSSA_API_KEY is not set in the environment. This script does not create or request credentials."
    }
    Write-Log "WARNING: -AuthorizeUpload was supplied. The next step sends dependency metadata to FOSSA."
    $confirmation = Read-Host "Type UPLOAD to send dependency data to FOSSA, or anything else to cancel"
    if ($confirmation -cne "UPLOAD") {
        Write-Log "Upload cancelled at the interactive confirmation prompt."
        exit 2
    }

    $uploadResult = Invoke-FossaNative -Arguments @("analyze", "--config", $configPath)
    if ($uploadResult.Output) {
        $uploadText = ($uploadResult.Output | Out-String).Trim()
        Write-Log ("Analyze output:`n" + $uploadText)
    }
    if ($uploadResult.ExitCode -ne 0) {
        throw "FOSSA analyze failed with exit code $($uploadResult.ExitCode)."
    }
    Write-Log "FOSSA analyze completed after explicit authorization."
    exit 0
}
finally {
    Pop-Location
}
