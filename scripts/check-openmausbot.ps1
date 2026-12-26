[CmdletBinding()]
param(
    [ValidateSet('Prepare','Check','Walkthrough')][string] $Mode = 'Check',
    [string] $SourceDirectory,
    [string] $OutputDirectory = (Join-Path ([IO.Path]::GetTempPath()) ('mentor-openmausbot-' + [guid]::NewGuid().ToString('N')))
)

$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
$desktopDirectory = Join-Path $repository 'desktop'
$python = Join-Path $desktopDirectory '.venv\Scripts\python.exe'
$revision = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'openmausbot-revision.txt') -Raw).Trim()
if (-not $SourceDirectory) {
    $SourceDirectory = Join-Path $env:LOCALAPPDATA ('Mentor-dots\runtime\openmausbot-' + $revision.Substring(0, 8))
}
$SourceDirectory = [IO.Path]::GetFullPath($SourceDirectory)
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)

if ($Mode -eq 'Prepare') {
    & (Join-Path $PSScriptRoot 'install-openmausbot.ps1') -SourceDirectory $SourceDirectory
    return
}

if (-not (Test-Path -LiteralPath $python)) { throw '请先按 INSTALL.md 准备 Mentor 的虚拟环境。' }
if (-not (Test-Path -LiteralPath (Join-Path $SourceDirectory 'node_modules'))) {
    throw '请先运行 install-openmausbot.ps1 安装运行环境。'
}
if ($Mode -eq 'Check' -and -not (Test-Path -LiteralPath (Join-Path $desktopDirectory 'tutor-agent\node_modules\@huiliyi37\dsh-office'))) {
    throw '请先在 desktop 目录运行 npm ci --prefix tutor-agent，安装办公工具。'
}
$launch = [System.Diagnostics.ProcessStartInfo]::new()
$launch.FileName = $python
$launch.WorkingDirectory = $desktopDirectory
$launch.UseShellExecute = $false
foreach ($name in @('DSKEY','DEEPSEEK_API_KEY','DASHSCOPE_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY')) {
    $launch.EnvironmentVariables.Remove($name)
}
$launch.EnvironmentVariables['MENTOR_OMB_SOURCE'] = $SourceDirectory
$launch.EnvironmentVariables['MENTOR_PILOT_OUTPUT'] = $OutputDirectory
$launch.Arguments = switch ($Mode) {
    'Walkthrough' { '-B -X utf8 smoke_openmausbot.py' }
    default { '-B -X utf8 -m unittest -v test_openmausbot_pilot test_office_agent_flow test_research test_preparation_agent' }
}
$verification = [System.Diagnostics.Process]::Start($launch)
try {
    $verification.WaitForExit()
    if ($verification.ExitCode -ne 0) { throw "OpenMausBot 检查未通过。输出目录为 $OutputDirectory" }
} finally {
    $verification.Dispose()
}
Write-Output $OutputDirectory
