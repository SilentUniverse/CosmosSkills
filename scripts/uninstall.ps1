<#
.SYNOPSIS
    Uninstall CosmosSkills links, distributed contracts/helpers, policies,
    hook scripts, hook wiring in settings/config JSON, and ~/.cosmos/models.json.

.DESCRIPTION
    Safely scans installed CosmosSkills locations, verifies ownership before
    deleting (unless -Force is specified), displays a preview, and asks for
    confirmation (unless -Yes is specified) before removing anything.
    Foreign links, user skill directories, _backup-* folders, and the local
    CosmosSkills repository itself are never deleted.

.PARAMETER Target
    Target skills folder. Default: ~/.claude/skills

.PARAMETER ClaudeRoot
    Target Claude root folder. Default: ~/.claude

.PARAMETER DryRun
    Preview only.

.PARAMETER Force
    Remove known Cosmos paths even if content ownership cannot be proven.
    Foreign links and real user directories are still preserved.

.PARAMETER Yes
    Skip interactive confirmation prompt.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1 -DryRun
    powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
#>

[CmdletBinding()]
param(
    [string]$Target = (Join-Path $HOME ".claude/skills"),
    [string]$ClaudeRoot = (Join-Path $HOME ".claude"),
    [switch]$DryRun,
    [switch]$Force,
    [switch]$Yes
)

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$sharedInstall = -not ($PSBoundParameters.ContainsKey("Target") -or $PSBoundParameters.ContainsKey("ClaudeRoot"))

$policyHelpers = @("verify-artifacts.py", "workflow-state.py", "feature_doc.py", "evidence.py", "TEST-POLICY.md", "test_governance.py", "test-governance.py", "workflow_ui.py")
$contractFiles = @("ARTIFACT-FORMAT.md", "REPORT-FORMAT.md")
$staleGates = @("verify-artifacts.ps1", "verify-artifacts.sh", "eval_campaign.py", "eval.py", "eval_metrics.py")
$retiredHelpers = @("workflow_contract.py", "historical_proof.py", "workflow_runtime.py", "workflow_batch.py", "checkpoint_store.py", "workflow_managed.py", "workflow_incremental.py", "workflow_jobs.py", "workflow_resources.py", "workflow_members.py", "process_tree.py")
$hookFiles = @("guard-shell.py", "block-legacy-cli.sh", "block-dangerous-git.sh", "block-legacy-cli.ps1", "block-dangerous-git.ps1")

function Assert-SafeRootPath {
    param(
        [string]$Label,
        [string]$PathValue
    )

    if ([string]::IsNullOrWhiteSpace($PathValue)) {
        Write-Error ("Refusing empty {0} path." -f $Label)
        exit 2
    }
    $full = [IO.Path]::GetFullPath($PathValue)
    $pathRoot = [IO.Path]::GetPathRoot($full)
    if ($full -eq $pathRoot) {
        Write-Error ("Refusing filesystem root as {0} path: {1}" -f $Label, $PathValue)
        exit 2
    }
}

Assert-SafeRootPath "Target" $Target
Assert-SafeRootPath "ClaudeRoot" $ClaudeRoot

$removeLinks = New-Object System.Collections.Generic.List[string]
$removeFiles = New-Object System.Collections.Generic.List[string]
$pruneJsons = New-Object System.Collections.Generic.List[object]
$keptItems = New-Object System.Collections.Generic.List[string]

function Add-UniqueItem {
    param(
        [System.Collections.Generic.List[string]]$List,
        [string]$Value
    )

    if (-not $List.Contains($Value)) {
        $List.Add($Value)
    }
}

function Get-PathEntry {
    param([string]$Path)

    $parent = Split-Path -Parent $Path
    if (-not $parent -or -not (Test-Path -LiteralPath $parent)) { return $null }
    $leaf = Split-Path -Leaf $Path
    return Get-ChildItem -LiteralPath $parent -Force |
        Where-Object { $_.Name -eq $leaf } |
        Select-Object -First 1
}

function Test-IsReparsePoint {
    param($Item)

    if ($null -eq $Item) { return $false }
    return ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0
}

function Get-JunctionTarget {
    param([string]$Path)

    $item = Get-PathEntry $Path
    if ($null -eq $item) { return $null }
    if ($item.LinkTarget) {
        $linkTarget = $item.LinkTarget
        if (-not [IO.Path]::IsPathRooted($linkTarget)) {
            $linkTarget = Join-Path (Split-Path -Parent $Path) $linkTarget
        }
        return [IO.Path]::GetFullPath($linkTarget)
    }
    $name = [regex]::Escape((Split-Path -Leaf $Path))
    $parent = Split-Path -Parent $Path
    foreach ($line in (cmd /c dir /aL "$parent")) {
        if ($line -match "\s$name\s+\[(.+)\]\s*$") { return ($Matches[1] -replace '^\\\?\?\\', '') }
    }
    return $null
}

function Test-PathUnderRoot {
    param(
        [string]$Candidate,
        [string]$RootPath
    )

    if (-not $Candidate) { return $false }
    try {
        $trim = [char[]]@('\', '/')
        $resolvedRoot = [IO.Path]::GetFullPath($RootPath).TrimEnd($trim)
        $rootPrefix = $resolvedRoot + [IO.Path]::DirectorySeparatorChar
        $candidatePath = [IO.Path]::GetFullPath($Candidate).TrimEnd($trim)
        return ($candidatePath.Equals($resolvedRoot, [StringComparison]::OrdinalIgnoreCase) -or
            $candidatePath.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase))
    }
    catch {
        return $false
    }
}

function Test-LinkPointsIntoRepo {
    param([string]$LinkPath)

    $candidate = Get-JunctionTarget $LinkPath
    if (-not $candidate) { return $false }
    if (Test-PathUnderRoot $candidate $root) { return $true }

    # Resolve an existing ancestor when the target dir in the repo was renamed/deleted,
    # or when the repo path itself contains symlinks (e.g. /var -> /private/var).
    $cur = $candidate
    while ($cur -and -not (Test-Path -LiteralPath $cur -PathType Container)) {
        $parent = Split-Path -Parent $cur
        if (-not $parent -or $parent -eq $cur) { break }
        $cur = $parent
    }
    if ($cur -and (Test-Path -LiteralPath $cur -PathType Container)) {
        try {
            $curInfo = Get-Item -LiteralPath $cur -Force
            $realCur = if ($curInfo.ResolvedTarget) { $curInfo.ResolvedTarget } else { $curInfo.FullName }
            $rootInfo = Get-Item -LiteralPath $root -Force
            $realRoot = if ($rootInfo.ResolvedTarget) { $rootInfo.ResolvedTarget } else { $rootInfo.FullName }
            return (Test-PathUnderRoot $realCur $realRoot)
        }
        catch {
            return $false
        }
    }
    return $false
}

function Remove-LinkEntry {
    param([string]$Path)

    $item = Get-PathEntry $Path
    if ($null -eq $item -or -not (Test-IsReparsePoint $item)) { return }
    if ($item.PSIsContainer) {
        [System.IO.Directory]::Delete($Path)
    }
    else {
        [System.IO.File]::Delete($Path)
    }
}

function Test-FileMatchesSource {
    param(
        [string]$DeployedPath,
        [string]$SourcePath
    )

    if (-not (Test-Path -LiteralPath $DeployedPath -PathType Leaf)) { return $false }
    if (-not (Test-Path -LiteralPath $SourcePath -PathType Leaf)) { return $false }
    try {
        $deployedText = [IO.File]::ReadAllText($DeployedPath, [Text.Encoding]::UTF8).Replace("`r`n", "`n")
        $sourceText = [IO.File]::ReadAllText($SourcePath, [Text.Encoding]::UTF8).Replace("`r`n", "`n")
        return [string]::Equals($deployedText, $sourceText, [StringComparison]::Ordinal)
    }
    catch {
        return $false
    }
}

function Test-IsCosmosPolicyFile {
    param([string]$Path)

    if (Test-FileMatchesSource $Path (Join-Path $root "claude/CLAUDE.md")) { return $true }
    try {
        $text = [IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8)
        if ($text.Contains("~/.claude/references/")) {
            $lines = $text -split "`r?`n", 6
            $headCount = [Math]::Min(5, $lines.Count)
            for ($i = 0; $i -lt $headCount; $i++) {
                if ($lines[$i] -match '^(Priority: host/system|# CLAUDE\.md)') {
                    return $true
                }
            }
        }
    }
    catch {
        return $false
    }
    return $false
}

function Test-IsCosmosHookFile {
    param(
        [string]$Path,
        [string]$Name
    )

    if (Test-FileMatchesSource $Path (Join-Path $root ("tooling/shell-guardrails/scripts/" + $Name))) { return $true }
    try {
        $text = [IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8)
        if ($text.Contains("PreToolUse hook") -and ($text.Contains("tool_input.command") -or $text.Contains("CLAUDE.md"))) {
            return $true
        }
    }
    catch {
        return $false
    }
    return $false
}

function Test-IsCosmosModelsJson {
    param([string]$Path)

    try {
        $raw = [IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8)
        $obj = $raw | ConvertFrom-Json
        if ($null -eq $obj -or $null -eq $obj.slots) { return $false }
        $propNames = @($obj.slots.PSObject.Properties | ForEach-Object { $_.Name })
        foreach ($slot in @("deep", "fast", "panel", "cross_judge")) {
            if ($propNames -contains $slot) { return $true }
        }
    }
    catch {
        return $false
    }
    return $false
}

function Test-IsCosmosHookCommand {
    param([string]$Command)

    if ([string]::IsNullOrWhiteSpace($Command)) { return $false }
    $norm = $Command.Replace('\', '/').ToLowerInvariant()
    $claudePrefix = $ClaudeRoot.Replace('\', '/').TrimEnd('/').ToLowerInvariant() + "/hooks/"
    foreach ($name in $hookFiles) {
        $lowerName = $name.ToLowerInvariant()
        if ($norm.Contains(".claude/hooks/" + $lowerName) -or $norm.Contains($claudePrefix + $lowerName)) {
            return $true
        }
    }
    return $false
}

function Invoke-HookConfigPrune {
    param(
        [string]$Path,
        [string]$Schema,
        [bool]$Apply
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return "missing" }
    $item = Get-PathEntry $Path
    if (Test-IsReparsePoint $item) { return "skip" }

    try {
        $raw = [IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8)
        $data = $raw | ConvertFrom-Json
    }
    catch {
        return "invalid"
    }

    if ($null -eq $data -or $null -eq $data.hooks) { return "unchanged" }
    $hooksObj = $data.hooks
    if ($Schema -eq "claude") {
        $container = $hooksObj
    }
    elseif ($Schema -eq "zcode") {
        if ($null -eq $hooksObj.events) { return "unchanged" }
        $container = $hooksObj.events
    }
    else {
        return "unchanged"
    }

    $preProp = $container.PSObject.Properties["PreToolUse"]
    if ($null -eq $preProp -or $null -eq $preProp.Value) { return "unchanged" }

    $preList = @($preProp.Value)
    $changed = $false
    $newPreList = New-Object System.Collections.Generic.List[object]

    foreach ($entry in $preList) {
        if ($null -ne $entry -and $null -ne $entry.PSObject.Properties["hooks"]) {
            $origHooks = @($entry.hooks)
            $keptHooks = New-Object System.Collections.Generic.List[object]
            foreach ($h in $origHooks) {
                if ($null -ne $h -and $null -ne $h.PSObject.Properties["command"] -and (Test-IsCosmosHookCommand ([string]$h.command))) {
                    $changed = $true
                }
                else {
                    $keptHooks.Add($h)
                }
            }
            if ($keptHooks.Count -gt 0) {
                if ($keptHooks.Count -ne $origHooks.Count) {
                    $entry.hooks = [object[]]@($keptHooks.ToArray())
                }
                $newPreList.Add($entry)
            }
            elseif ($origHooks.Count -eq 0) {
                $newPreList.Add($entry)
            }
            else {
                $changed = $true
            }
        }
        else {
            $newPreList.Add($entry)
        }
    }

    if (-not $changed) { return "unchanged" }
    if (-not $Apply) { return "needs_prune" }

    if ($newPreList.Count -gt 0) {
        $container.PreToolUse = [object[]]@($newPreList.ToArray())
    }
    else {
        $container.PSObject.Properties.Remove("PreToolUse")
    }

    if ($Schema -eq "claude") {
        $remaining = @($container.PSObject.Properties)
        if ($remaining.Count -eq 0) {
            $data.PSObject.Properties.Remove("hooks")
        }
    }
    elseif ($Schema -eq "zcode") {
        $remainingEvents = @($container.PSObject.Properties)
        if ($remainingEvents.Count -eq 0) {
            $hooksObj.PSObject.Properties.Remove("events")
        }
        $remainingHooks = @($hooksObj.PSObject.Properties | ForEach-Object { $_.Name })
        if ($remainingHooks.Count -eq 0 -or ($remainingHooks.Count -eq 1 -and $remainingHooks[0] -eq "enabled")) {
            $data.PSObject.Properties.Remove("hooks")
        }
    }

    $json = $data | ConvertTo-Json -Depth 20
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($Path, $json + "`n", $utf8NoBom)
    return "pruned"
}

function Invoke-ScanOwnedFile {
    param(
        [string]$Path,
        [string]$RepoSrc,
        [string]$MatcherType = "exact",
        [string]$HelperName = ""
    )

    $item = Get-PathEntry $Path
    if ($null -eq $item) { return $false }

    if (Test-IsReparsePoint $item) {
        if (Test-LinkPointsIntoRepo $Path) {
            Add-UniqueItem $removeLinks $Path
            return $true
        }
        $keptItems.Add(("Kept foreign link: {0}" -f $Path))
        return $false
    }

    if ($item.PSIsContainer) { return $false }

    if ($Force) {
        Add-UniqueItem $removeFiles $Path
        return $true
    }

    $matched = $false
    switch ($MatcherType) {
        "exact" { $matched = Test-FileMatchesSource $Path $RepoSrc }
        "policy" { $matched = Test-IsCosmosPolicyFile $Path }
        "hook" { $matched = Test-IsCosmosHookFile $Path $HelperName }
        "models" { $matched = Test-IsCosmosModelsJson $Path }
    }

    if ($matched) {
        Add-UniqueItem $removeFiles $Path
        return $true
    }

    $keptItems.Add(("Kept (ownership unproven; use -Force to remove): {0}" -f $Path))
    return $false
}

function Invoke-ScanSkillRoot {
    param(
        [string]$SkillsRoot,
        [bool]$IncludeSharedFiles
    )

    if (-not (Test-Path -LiteralPath $SkillsRoot -PathType Container)) { return }

    foreach ($entry in (Get-ChildItem -LiteralPath $SkillsRoot -Force)) {
        if (-not (Test-IsReparsePoint $entry)) { continue }
        if (Test-LinkPointsIntoRepo $entry.FullName) {
            Add-UniqueItem $removeLinks $entry.FullName
        }
        else {
            $keptItems.Add(("Kept foreign link: {0}" -f $entry.FullName))
        }
    }

    if ($IncludeSharedFiles) {
        foreach ($name in ($contractFiles + $policyHelpers)) {
            $f = Join-Path $SkillsRoot $name
            $item = Get-PathEntry $f
            if ($null -eq $item -or (Test-IsReparsePoint $item) -or $item.PSIsContainer) { continue }
            Invoke-ScanOwnedFile -Path $f -RepoSrc (Join-Path $root ("workflow/" + $name)) -MatcherType "exact" | Out-Null
        }
        foreach ($name in ($staleGates + $retiredHelpers)) {
            $f = Join-Path $SkillsRoot $name
            $item = Get-PathEntry $f
            if ($null -eq $item -or (Test-IsReparsePoint $item) -or $item.PSIsContainer) { continue }
            if ($Force) {
                Add-UniqueItem $removeFiles $f
            }
            else {
                $keptItems.Add(("Kept retired helper (ownership unproven; use -Force to remove): {0}" -f $f))
            }
        }
    }
}

# --- Phase 1: Read-only scan & plan ---
Invoke-ScanSkillRoot $Target $true
if ($sharedInstall) {
    Invoke-ScanSkillRoot (Join-Path $HOME ".agents/skills") $true
    Invoke-ScanSkillRoot (Join-Path $HOME ".zcode/skills") $true
}

Invoke-ScanOwnedFile -Path (Join-Path $ClaudeRoot "CLAUDE.md") -RepoSrc (Join-Path $root "claude/CLAUDE.md") -MatcherType "policy" | Out-Null

$cmSource = Join-Path $root "claude"
if (Test-Path -LiteralPath $cmSource -PathType Container) {
    Get-ChildItem -LiteralPath $cmSource -Filter "*.md" -File |
        Where-Object { $_.Name -ne "CLAUDE.md" } |
        ForEach-Object {
            $deployedRef = Join-Path (Join-Path $ClaudeRoot "references") $_.Name
            Invoke-ScanOwnedFile -Path $deployedRef -RepoSrc $_.FullName -MatcherType "exact" | Out-Null
        }
}

foreach ($h in $hookFiles) {
    $deployedHook = Join-Path (Join-Path $ClaudeRoot "hooks") $h
    $repoHook = Join-Path $root ("tooling/shell-guardrails/scripts/" + $h)
    Invoke-ScanOwnedFile -Path $deployedHook -RepoSrc $repoHook -MatcherType "hook" -HelperName $h | Out-Null
}

$claudeSettings = Join-Path $ClaudeRoot "settings.json"
$settingsStatus = Invoke-HookConfigPrune -Path $claudeSettings -Schema "claude" -Apply $false
if ($settingsStatus -eq "needs_prune") {
    $pruneJsons.Add([pscustomobject]@{ Schema = "claude"; Path = $claudeSettings })
}
elseif ($settingsStatus -eq "invalid") {
    $keptItems.Add(("Skipped invalid JSON config: {0}" -f $claudeSettings))
}

if ($sharedInstall) {
    $zcodeAgents = Join-Path $HOME ".zcode/AGENTS.md"
    $zcodeAgentsRemoved = Invoke-ScanOwnedFile -Path $zcodeAgents -RepoSrc (Join-Path $root "claude/CLAUDE.md") -MatcherType "policy"

    $dshHome = if ($env:DSH_HOME) { $env:DSH_HOME } else { Join-Path $HOME ".dsh" }
    $dshAgents = Join-Path $dshHome "AGENTS.md"
    $dshItem = Get-PathEntry $dshAgents
    if ($null -ne $dshItem) {
        if (Test-IsReparsePoint $dshItem) {
            $dshTarget = Get-JunctionTarget $dshAgents
            if (Test-LinkPointsIntoRepo $dshAgents) {
                Add-UniqueItem $removeLinks $dshAgents
            }
            elseif ($dshTarget -and [IO.Path]::GetFullPath($dshTarget).Equals([IO.Path]::GetFullPath($zcodeAgents), [StringComparison]::OrdinalIgnoreCase) -and ($zcodeAgentsRemoved -or $Force)) {
                Add-UniqueItem $removeLinks $dshAgents
            }
            else {
                $keptItems.Add(("Kept foreign link: {0}" -f $dshAgents))
            }
        }
        elseif (-not $dshItem.PSIsContainer) {
            Invoke-ScanOwnedFile -Path $dshAgents -RepoSrc (Join-Path $root "claude/CLAUDE.md") -MatcherType "policy" | Out-Null
        }
    }

    $zcodeConfig = Join-Path $HOME ".zcode/cli/config.json"
    $zcodeStatus = Invoke-HookConfigPrune -Path $zcodeConfig -Schema "zcode" -Apply $false
    if ($zcodeStatus -eq "needs_prune") {
        $pruneJsons.Add([pscustomobject]@{ Schema = "zcode"; Path = $zcodeConfig })
    }
    elseif ($zcodeStatus -eq "invalid") {
        $keptItems.Add(("Skipped invalid JSON config: {0}" -f $zcodeConfig))
    }

    $cosmosModels = Join-Path $HOME ".cosmos/models.json"
    Invoke-ScanOwnedFile -Path $cosmosModels -RepoSrc "" -MatcherType "models" | Out-Null
}

# --- Phase 2: Preview & Confirmation ---
Write-Host ("CosmosSkills uninstall target: {0} (ClaudeRoot: {1})" -f $Target, $ClaudeRoot) -ForegroundColor Cyan
if ($DryRun) { Write-Host "[DryRun] Preview only." -ForegroundColor Yellow }

$prefix = if ($DryRun) { "[DryRun] " } else { "" }
foreach ($p in $removeLinks) { Write-Host ("{0}Remove link: {1}" -f $prefix, $p) -ForegroundColor Yellow }
foreach ($p in $removeFiles) { Write-Host ("{0}Remove file: {1}" -f $prefix, $p) -ForegroundColor Yellow }
foreach ($cfg in $pruneJsons) { Write-Host ("{0}Prune Cosmos hooks from: {1}" -f $prefix, $cfg.Path) -ForegroundColor Yellow }
foreach ($item in $keptItems) { Write-Host $item -ForegroundColor DarkGray }

$totalActions = $removeLinks.Count + $removeFiles.Count + $pruneJsons.Count
if ($totalActions -eq 0) {
    Write-Host "Nothing to remove."
    exit 0
}

if ($DryRun) {
    Write-Host "Dry run done. Remove -DryRun to apply." -ForegroundColor Yellow
    exit 0
}

if (-not $Yes) {
    Write-Host ("Planned: {0} link(s), {1} file(s), {2} config edit(s)." -f $removeLinks.Count, $removeFiles.Count, $pruneJsons.Count) -ForegroundColor Cyan
    if ([Console]::IsInputRedirected) {
        Write-Host -NoNewline "Proceed with uninstall? [y/N]: "
        $reply = [Console]::In.ReadLine()
    }
    else {
        $reply = Read-Host "Proceed with uninstall? [y/N]"
    }
    if (-not $reply -or ($reply.Trim() -notmatch '^(?i)(y|yes)$')) {
        Write-Host "Uninstall cancelled. No files were changed."
        exit 0
    }
}

# --- Phase 3: Apply ---
$removedLinks = 0
$removedFiles = 0
$updatedConfigs = 0

foreach ($p in $removeLinks) {
    Remove-LinkEntry $p
    Write-Host ("Removed link: {0}" -f $p) -ForegroundColor Green
    $removedLinks++
}

foreach ($p in $removeFiles) {
    Remove-Item -LiteralPath $p -Force
    Write-Host ("Removed file: {0}" -f $p) -ForegroundColor Green
    $removedFiles++
}

foreach ($cfg in $pruneJsons) {
    $res = Invoke-HookConfigPrune -Path $cfg.Path -Schema $cfg.Schema -Apply $true
    if ($res -eq "pruned") {
        Write-Host ("Pruned Cosmos hooks from: {0}" -f $cfg.Path) -ForegroundColor Green
        $updatedConfigs++
    }
}

function Remove-IfEmptyDir {
    param([string]$DirPath)

    $item = Get-PathEntry $DirPath
    if ($null -eq $item -or (Test-IsReparsePoint $item) -or -not $item.PSIsContainer) { return }
    $children = @(Get-ChildItem -LiteralPath $DirPath -Force)
    if ($children.Count -eq 0) {
        Remove-Item -LiteralPath $DirPath -Force
        Write-Host ("Removed empty directory: {0}" -f $DirPath) -ForegroundColor Green
    }
}

Remove-IfEmptyDir (Join-Path $ClaudeRoot "references")
Remove-IfEmptyDir (Join-Path $ClaudeRoot "hooks")
if ($sharedInstall) {
    Remove-IfEmptyDir (Join-Path $HOME ".cosmos")
}

Write-Host ("Done: removed {0} link(s), {1} file(s), updated {2} config file(s)." -f $removedLinks, $removedFiles, $updatedConfigs) -ForegroundColor Cyan
Write-Host ("Local repository kept at: {0} (delete manually if no longer needed)." -f $root)
