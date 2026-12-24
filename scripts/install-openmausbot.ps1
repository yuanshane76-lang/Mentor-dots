[CmdletBinding()]
param([string] $SourceDirectory)

$ErrorActionPreference = 'Stop'
$revision = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'openmausbot-revision.txt') -Raw).Trim()
if ($revision -notmatch '^[0-9a-f]{40}$') { throw 'OpenMausBot 版本文件无效。' }
if (-not $SourceDirectory) {
    $SourceDirectory = Join-Path $env:LOCALAPPDATA ('Mentor-dots\runtime\openmausbot-' + $revision.Substring(0, 8))
}
$SourceDirectory = [IO.Path]::GetFullPath($SourceDirectory)
$pin = Join-Path $SourceDirectory 'mentor-source-revision.txt'
$ready = Join-Path $SourceDirectory 'mentor-runtime-ready.txt'
$package = Join-Path $SourceDirectory 'package.json'
$server = Join-Path $SourceDirectory 'server\index.ts'
$modules = Join-Path $SourceDirectory 'node_modules\.modules.yaml'

$node = Get-Command node.exe -ErrorAction SilentlyContinue
if (-not $node -or ((& $node.Source --version) -notmatch '^v(\d+)\.') -or ([int] $Matches[1] -lt 24)) {
    throw '请先安装 Node.js 24 或更新版本。'
}
if (-not (Test-Path -LiteralPath $pin)) {
    if ((Test-Path -LiteralPath $SourceDirectory) -and
        (Get-ChildItem -LiteralPath $SourceDirectory -Force | Select-Object -First 1)) {
        throw '运行环境目录中已有其他文件，请先移开该目录，再运行安装脚本。'
    }
    New-Item -ItemType Directory -Path $SourceDirectory -Force | Out-Null
    $archive = Join-Path ([IO.Path]::GetTempPath()) ('openmausbot-' + [guid]::NewGuid().ToString('N') + '.tar.gz')
    try {
        Invoke-WebRequest -Uri ('https://codeload.github.com/milind-soni/OpenMausBot/tar.gz/' + $revision) -OutFile $archive -TimeoutSec 300
        & tar.exe -xf $archive -C $SourceDirectory --strip-components 1 --exclude '*/enterprise' --exclude '*/enterprise/*'
        if ($LASTEXITCODE -ne 0) { throw 'OpenMausBot 源码解压失败。' }
        Set-Content -LiteralPath $pin -Value $revision -Encoding utf8
    } finally {
        if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
    }
}
if ((Get-Content -LiteralPath $pin -Raw).Trim() -ne $revision -or
    (Test-Path -LiteralPath (Join-Path $SourceDirectory 'enterprise')) -or
    -not (Test-Path -LiteralPath $server -PathType Leaf)) {
    throw '请安装 Mentor-dots 指定的 OpenMausBot 开源版本。'
}
if ((Test-Path -LiteralPath $ready -PathType Leaf) -and (Test-Path -LiteralPath $modules -PathType Leaf) -and
    (Get-Content -LiteralPath $ready -Raw).Trim() -eq $revision) {
    Write-Output $SourceDirectory
    return
}

$manager = (Get-Content -LiteralPath $package -Raw | ConvertFrom-Json).packageManager
if ($manager -notmatch '^pnpm@\d+\.\d+\.\d+$') { throw 'OpenMausBot 没有声明固定的 pnpm 版本。' }
Push-Location -LiteralPath $SourceDirectory
try {
    $corepack = Get-Command corepack.cmd -ErrorAction SilentlyContinue
    if ($corepack) {
        & $corepack.Source $manager --filter openmausbot install --frozen-lockfile --ignore-scripts | Out-Host
    } else {
        & npx.cmd --yes $manager --filter openmausbot install --frozen-lockfile --ignore-scripts | Out-Host
    }
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $modules -PathType Leaf)) {
        throw 'OpenMausBot 依赖安装失败。重新运行此脚本可继续安装。'
    }
    Set-Content -LiteralPath $ready -Value $revision -Encoding utf8
} finally {
    Pop-Location
}
Write-Output $SourceDirectory
