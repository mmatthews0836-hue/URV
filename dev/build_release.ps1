param(
    [Parameter(Mandatory = $true)][string]$OutputRoot,
    [switch]$AllowUnsignedCandidate
)

$ErrorActionPreference = 'Stop'
$output = [System.IO.Path]::GetFullPath($OutputRoot)
if (Test-Path -LiteralPath $output) {
    throw 'Choose a new output directory; existing builds are never overwritten.'
}
$arguments = @('--output-root', $output)
if ($AllowUnsignedCandidate) { $arguments += '--allow-unsigned-candidate' }
& (Join-Path $PSScriptRoot 'build_release.bat') @arguments
if ($LASTEXITCODE -ne 0) { throw 'Release build failed; see the build output.' }
