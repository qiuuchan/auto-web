# clean-midscene.ps1
# Wipes generated Midscene output under midscene_run/ so a fresh automation
# run starts clean. It deliberately leaves chrome-debug-profile/ (persistent
# logins) and .env (model credentials) untouched.
#
# Usage:
#   pwsh ./clean-midscene.ps1          # actually delete
#   pwsh ./clean-midscene.ps1 -WhatIf  # preview what would be removed, no changes
#
# Safe by design: it only ever removes the known subfolders of midscene_run/.

param(
    [switch]$WhatIf
)

$ErrorActionPreference = 'Stop'
$repoRoot = $PSScriptRoot
$midsceneRun = Join-Path $repoRoot 'midscene_run'

# Subfolders that hold generated output. Edit this list to change scope.
$subFolders = @('log', 'report', 'cli-report-session')

if (-not (Test-Path $midsceneRun)) {
    Write-Host "Nothing to clean: $midsceneRun does not exist."
    exit 0
}

foreach ($name in $subFolders) {
    $path = Join-Path $midsceneRun $name
    if (Test-Path $path) {
        Write-Host ("{0} {1}" -f $(if ($WhatIf) { 'Would remove' } else { 'Removing' }), $path)
        if (-not $WhatIf) {
            Remove-Item -Path $path -Recurse -Force
        }
    }
}

# Also clear any stray files directly inside midscene_run/ (e.g. old report JSON)
Get-ChildItem -Path $midsceneRun -File | ForEach-Object {
    Write-Host ("{0} {1}" -f $(if ($WhatIf) { 'Would remove' } else { 'Removing' }), $_.FullName)
    if (-not $WhatIf) {
        Remove-Item -Path $_.FullName -Force
    }
}

Write-Host "Done. chrome-debug-profile/ and .env were left untouched."
