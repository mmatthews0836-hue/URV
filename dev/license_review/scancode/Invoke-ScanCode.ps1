<#
.SYNOPSIS
Run ScanCode Toolkit on selected URV review targets.

.DESCRIPTION
Creates JSON reports with license, copyright, package, and file information.
The script never installs ScanCode and never uploads data. It selects explicit
targets and excludes Git internals, virtual environments, generated build
output, caches, and the review package from the source profile unless those
locations are selected explicitly by the Artifact profile.

.PARAMETER Profile
Source   - full repository source and documentation scan.
Notices  - repository ThirdPartyLicenses inventory and candidate notice package.
           Creates separate reports for each target.
Artifact - candidate-003 dist folder containing URV.exe and its recipient
           notice package.
All      - Source, Notices, and Artifact reports.

.PARAMETER ScanCodeExe
ScanCode command name or path. Must already be installed by the user.

.PARAMETER CandidateRoot
Folder for candidate-003 (contains dist\URV.exe and dist\THIRD-PARTY-NOTICES).
Defaults to URV_CANDIDATE_ROOT, then the OneDrive URV development builds folder,
then a sibling C:\URV-builds\candidate-003 if present.

.PARAMETER OutputDirectory
Directory for JSON reports and the command log. Defaults to a folder under the
system temp directory.

.PARAMETER Processes
Number of ScanCode worker processes.
#>
[CmdletBinding()]
param(
    [ValidateSet("Source", "Notices", "Artifact", "All")]
    [string]$Profile = "Source",
    [string]$ScanCodeExe = "scancode",
    [string]$CandidateRoot = "",
    [string]$OutputDirectory = "",
    [ValidateRange(1, 32)]
    [int]$Processes = 4
)

$ErrorActionPreference = "Stop"

$scriptDir = $PSScriptRoot
$reviewDir = Split-Path -Parent $scriptDir
$devDir = Split-Path -Parent $reviewDir
$repoRoot = Split-Path -Parent $devDir

function Resolve-CandidateRoot {
    param([string]$Requested)
    $candidates = @()
    if ($Requested) {
        $candidates += $Requested
    }
    if ($env:URV_CANDIDATE_ROOT) {
        $candidates += $env:URV_CANDIDATE_ROOT
    }
    $candidates += (Join-Path $HOME "OneDrive\URV development\builds\candidate-003")
    $candidates += "C:\URV-builds\candidate-003"
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Container)) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }
    return ""
}

if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path ([System.IO.Path]::GetTempPath()) "urv-license-review\scancode"
}
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$OutputDirectory = (Resolve-Path -LiteralPath $OutputDirectory).Path
$logPath = Join-Path $OutputDirectory "scancode-command-log.txt"

function Write-Log {
    param([string]$Message)
    $line = "[{0}] {1}" -f (Get-Date).ToString("o"), $Message
    Write-Host $Message
    Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
}

$scanCodeCommand = Get-Command $ScanCodeExe -ErrorAction SilentlyContinue
if ($null -eq $scanCodeCommand) {
    throw "ScanCode Toolkit was not found ('$ScanCodeExe'). Install it separately; this script does not install tools."
}
$scanCodePath = $scanCodeCommand.Source
Write-Log "ScanCode CLI: $scanCodePath"

$resolvedCandidate = Resolve-CandidateRoot -Requested $CandidateRoot
$needCandidate = ($Profile -eq "Artifact" -or $Profile -eq "All")
if ($needCandidate -and -not $resolvedCandidate) {
    throw "Candidate-003 folder was not found. Pass -CandidateRoot or set URV_CANDIDATE_ROOT."
}
if ($resolvedCandidate) {
    $candidateExe = Join-Path $resolvedCandidate "dist\URV.exe"
    $candidateNotices = Join-Path $resolvedCandidate "dist\THIRD-PARTY-NOTICES"
    if (-not (Test-Path -LiteralPath $candidateExe -PathType Leaf)) {
        throw "Candidate executable is missing: $candidateExe"
    }
    if (-not (Test-Path -LiteralPath $candidateNotices -PathType Container)) {
        throw "Candidate notice package is missing: $candidateNotices"
    }
    Write-Log "Candidate root: $resolvedCandidate"
} else {
    Write-Log "Candidate root not found; notice and artifact profiles limited to repository notices."
}

$sourceIgnorePatterns = @(
    '.git',
    '.freebuff',
    '.venv',
    '__pycache__',
    '*.pyc',
    '*.pyo',
    '**/dev/license_review',
    '**/dev/build/**',
    '**/dev/dist/**',
    '*.log',
    '*~$*'
)
$sourceRoots = @($repoRoot)
$repoNotices = Join-Path $devDir "ThirdPartyLicenses"
$artifactRoot = ""
if ($resolvedCandidate) {
    $artifactRoot = Join-Path $resolvedCandidate "dist"
    $allowedArtifactEntries = @("THIRD-PARTY-NOTICES", "URV.exe")
    $actualArtifactEntries = @(Get-ChildItem -LiteralPath $artifactRoot -Force | Select-Object -ExpandProperty Name)
    $entryDiff = @(Compare-Object -ReferenceObject $allowedArtifactEntries -DifferenceObject $actualArtifactEntries)
    if ($entryDiff.Count -gt 0) {
        throw "Candidate dist must contain only URV.exe and THIRD-PARTY-NOTICES. Found: $($actualArtifactEntries -join ', ')"
    }
}

function Invoke-ScanCodeOne {
    param(
        [string]$Name,
        [string[]]$Roots,
        [string[]]$IgnorePatterns
    )
    if ($Roots.Count -ne 1) {
        throw "ScanCode report '$Name' must have exactly one target. Split multiple targets into separate reports."
    }
    $reportPath = Join-Path $OutputDirectory ("scancode-" + $Name + ".json")
    $scanArgs = @(
        "-l", "-c", "-p", "-i",
        "--json-pp", $reportPath,
        "-n", [string]$Processes
    )
    foreach ($pattern in $IgnorePatterns) {
        $scanArgs += @("--ignore", $pattern)
    }
    foreach ($root in $Roots) {
        if (-not (Test-Path -LiteralPath $root)) {
            throw "Scan target does not exist: $root"
        }
        $scanArgs += $root
    }
    Write-Log ("Starting ScanCode report '" + $Name + "' with targets: " + ($Roots -join "; "))
    Write-Log ("Command: `"" + $scanCodePath + "`" " + ($scanArgs -join " "))
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = & $scanCodePath @scanArgs 2>&1
        $exitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($output) {
        $outputText = ($output | Out-String).Trim()
        Write-Log ("ScanCode output:`n" + $outputText)
    }
    if ($exitCode -ne 0) {
        throw "ScanCode report '$Name' failed with exit code $exitCode."
    }
    if (-not (Test-Path -LiteralPath $reportPath -PathType Leaf)) {
        throw "ScanCode did not create the expected report: $reportPath"
    }
    Write-Log "Completed report '$Name': $reportPath"
    return $reportPath
}

$reports = @()
switch ($Profile) {
    "Source" {
        $reports += Invoke-ScanCodeOne -Name "source" -Roots $sourceRoots -IgnorePatterns $sourceIgnorePatterns
    }
    "Notices" {
        $reports += Invoke-ScanCodeOne -Name "notices" -Roots @($repoNotices) -IgnorePatterns @()
        if ($resolvedCandidate) {
            $reports += Invoke-ScanCodeOne -Name "notices-candidate" -Roots @($candidateNotices) -IgnorePatterns @()
        }
    }
    "Artifact" {
        $reports += Invoke-ScanCodeOne -Name "artifact" -Roots @($artifactRoot) -IgnorePatterns @("*.log", "*~$*")
    }
    "All" {
        $reports += Invoke-ScanCodeOne -Name "source" -Roots $sourceRoots -IgnorePatterns $sourceIgnorePatterns
        $reports += Invoke-ScanCodeOne -Name "notices" -Roots @($repoNotices) -IgnorePatterns @()
        $reports += Invoke-ScanCodeOne -Name "notices-candidate" -Roots @($candidateNotices) -IgnorePatterns @()
        $reports += Invoke-ScanCodeOne -Name "artifact" -Roots @($artifactRoot) -IgnorePatterns @("*.log", "*~$*")
    }
}

Write-Log ("Finished profile '" + $Profile + "'. Reports: " + ($reports -join "; "))
Write-Log "No data was uploaded. ScanCode ran locally only."
