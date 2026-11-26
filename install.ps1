param(
    [switch]$Claude,
    [switch]$Global
)

$ErrorActionPreference = "Stop"
$SrcDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$SkillName = "oss-api-scout"

function Install-Skill([string]$BaseDir) {
    $Dest = Join-Path $BaseDir $SkillName
    New-Item -ItemType Directory -Force -Path (Join-Path $Dest "scripts"), (Join-Path $Dest "references") | Out-Null
    Copy-Item (Join-Path $SrcDir "SKILL.md"), (Join-Path $SrcDir "LICENSE") $Dest -Force
    Copy-Item (Join-Path $SrcDir "scripts\*.py") (Join-Path $Dest "scripts") -Force
    Copy-Item (Join-Path $SrcDir "references\*.md") (Join-Path $Dest "references") -Force
    Write-Host "Installed $SkillName -> $Dest"
}

if ($Global) {
    Install-Skill (Join-Path $HOME ".gemini\config\skills")
    Install-Skill (Join-Path $HOME ".claude\skills")
    Install-Skill (Join-Path $HOME ".agents\skills")
} elseif ($Claude) {
    Install-Skill ".claude\skills"
} else {
    Install-Skill ".agents\skills"
}

