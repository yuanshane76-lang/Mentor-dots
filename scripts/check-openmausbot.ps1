[CmdletBinding()]
param(
    [ValidateSet('Prepare','Check','Walkthrough','Preview')][string] $Mode = 'Check',
    [string] $SourceDirectory = (Join-Path ([IO.Path]::GetTempPath()) 'mentor-omb-579b3ffa'),
    [string] $OutputDirectory = (Join-Path ([IO.Path]::GetTempPath()) ('mentor-pilot-' + [guid]::NewGuid().ToString('N')))
)

$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
$desktopDirectory = Join-Path $repository 'desktop'
$python = Join-Path $desktopDirectory '.venv\Scripts\python.exe'
$revision = '579b3ffa540bbf7e8ca62c87bd3143f11db36f98'
$SourceDirectory = [IO.Path]::GetFullPath($SourceDirectory)
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)

if ($Mode -eq 'Prepare') {
    $package = Join-Path $SourceDirectory 'package.json'
    $pin = Join-Path $SourceDirectory 'mentor-source-revision.txt'
    if (-not (Test-Path -LiteralPath $pin)) {
        if ((Test-Path -LiteralPath $SourceDirectory) -and
            (Get-ChildItem -LiteralPath $SourceDirectory -Force | Select-Object -First 1)) {
            throw '请选择一个空的上游依赖目录。已有检出可直接供 Check 或 Preview 使用。'
        }
        New-Item -ItemType Directory -Path $SourceDirectory -Force | Out-Null
        $archive = Join-Path $SourceDirectory 'openmausbot-source.tar.gz'
        $uri = 'https://codeload.github.com/milind-soni/OpenMausBot/tar.gz/' + $revision
        Invoke-WebRequest -Uri $uri -OutFile $archive -TimeoutSec 300
        & tar.exe -xf $archive -C $SourceDirectory --strip-components 1 --exclude '*/enterprise' --exclude '*/enterprise/*'
        if ($LASTEXITCODE -ne 0) { throw '上游开源目录解压失败。' }
        Set-Content -LiteralPath $pin -Value $revision -Encoding utf8
        Remove-Item -LiteralPath $archive
    }
    if ((Get-Content -LiteralPath $pin -Raw).Trim() -ne $revision -or
        (Test-Path -LiteralPath (Join-Path $SourceDirectory 'enterprise'))) {
        throw '请使用固定版本的 OpenMausBot 开源目录。'
    }
    $manifest = Get-Content -LiteralPath $package -Raw | ConvertFrom-Json
    if ($manifest.packageManager -ne 'pnpm@10.33.0') { throw '上游锁文件版本与本轮验收不一致。' }
    Push-Location -LiteralPath $SourceDirectory
    try {
        $env:COREPACK_HOME = Join-Path $SourceDirectory 'corepack-cache'
        & corepack 'pnpm@10.33.0' --filter openmausbot install --frozen-lockfile --ignore-scripts
        if ($LASTEXITCODE -ne 0) { throw 'OpenMausBot 服务依赖安装失败。' }
    } finally {
        Pop-Location
    }
    Write-Output $SourceDirectory
    return
}

if (-not (Test-Path -LiteralPath $python)) { throw '请先按 INSTALL.md 准备 Mentor 的虚拟环境。' }
if (-not (Test-Path -LiteralPath (Join-Path $SourceDirectory 'node_modules'))) {
    throw '请先运行 check-openmausbot.ps1 -Mode Prepare。'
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
    'Preview' { '-B -X utf8 pilot_desktop.py' }
    'Walkthrough' { '-B -X utf8 smoke_openmausbot.py' }
    default { '-B -X utf8 -m unittest -v test_openmausbot_pilot' }
}
$candidateProcess = [System.Diagnostics.Process]::Start($launch)
try {
    $candidateProcess.WaitForExit()
    if ($candidateProcess.ExitCode -ne 0) { throw "候选版未通过。输出目录为 $OutputDirectory" }
} finally {
    $candidateProcess.Dispose()
}
Write-Output $OutputDirectory
