# Windows x64 only. Downloads build tools when missing; does not change global PATH.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'Use 64-bit PowerShell on Windows x64.' }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$tools = Join-Path $PSScriptRoot '.build-tools'
New-Item -ItemType Directory -Force -Path $tools | Out-Null
function Fetch($url, $file, $sha = '') {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        Write-Host "Downloading $url"
        $temp = "$file.part"
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $temp
        Move-Item -LiteralPath $temp -Destination $file -Force
    }
    if ($sha -and (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $sha) {
        Remove-Item -LiteralPath $file -Force
        throw "SHA256 mismatch: $file. Download deleted; retry the build."
    }
}
function Run($exe, $argv) {
    & $exe @argv
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $exe" }
}
# Node portable distribution. Use a compatible installed Node if already available.
$node = Get-Command node.exe -ErrorAction SilentlyContinue
$npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
$nodeOkay = $false
if ($node -and $npm) {
    $version = & $node.Source -p 'process.versions.node'
    $nodeOkay = $LASTEXITCODE -eq 0 -and $version -match '^(22|24)\.'
}
if (-not $nodeOkay) {
    $nv = '22.23.0'
    $nodeName = "node-v$nv-win-x64"
    $nodeZip = Join-Path $tools "$nodeName.zip"
    $nodeDir = Join-Path $tools $nodeName
    if (-not (Test-Path -LiteralPath (Join-Path $nodeDir 'node.exe'))) {
        Fetch "https://nodejs.org/dist/v$nv/$nodeName.zip" $nodeZip '425a5bd68cc95e8eb16bcccd0a75081b48983fc6a26f67126bd4d6c7198231e8'
        Expand-Archive -LiteralPath $nodeZip -DestinationPath $tools -Force
    }
    $env:Path = "$nodeDir;$env:Path"
}
$nodeExe = (Get-Command node.exe).Source
$npmExe = (Get-Command npm.cmd).Source
Run $nodeExe @('--version')
Run $npmExe @('--version')
# Prefer Python 3.12 x64 already available, including GitHub setup-python.
$python = $null
$launcher = Get-Command py.exe -ErrorAction SilentlyContinue
if ($launcher) {
    try {
        $p = & $launcher.Source -3.12 -c 'import sys,struct; assert struct.calcsize(chr(80))==8; print(sys.executable)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $p) { $python = [string]($p | Select-Object -Last 1) }
    } catch { Write-Host 'Python 3.12 launcher entry not available.' }
}
if (-not $python) {
    $existing = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($existing -and $existing.Source -notlike '*WindowsApps*') {
        try {
            $p = & $existing.Source -c 'import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize(chr(80))==8; print(sys.executable)' 2>$null
            if ($LASTEXITCODE -eq 0 -and $p) { $python = [string]($p | Select-Object -Last 1) }
        } catch { Write-Host 'Installed Python is not compatible.' }
    }
}
if (-not $python) {
    $pyDir = Join-Path $tools 'python312'
    $python = Join-Path $pyDir 'python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        $installer = Join-Path $tools 'python-3.12.10-amd64.exe'
        Fetch 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' $installer
        $sig = Get-AuthenticodeSignature -LiteralPath $installer
        if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Python Software Foundation') { throw 'Python installer signature verification failed.' }
        $argsLine = '/quiet InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_test=0 Include_doc=0 Include_pip=1 Shortcuts=0 AssociateFiles=0 TargetDir="' + $pyDir + '"'
        $proc = Start-Process -FilePath $installer -ArgumentList $argsLine -Wait -PassThru
        if ($proc.ExitCode -notin @(0,3010)) { throw "Python installer failed: $($proc.ExitCode)" }
    }
}
Run $python @('-c','import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize(chr(80))==8; print(sys.version)')
# OCR staging: reuse known installation or prepare an official, hash-checked copy.
& (Join-Path $PSScriptRoot 'prepare_ocr.ps1')
$venv = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venv)) { Run $python @('-m','venv','.venv') }
Run $venv @('-c','import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize(chr(80))==8')
Run $venv @('-m','pip','install','-r','backend\requirements.txt','pyinstaller>=6.11,<7')
Run $venv @('-m','PyInstaller','--noconfirm','--clean','--onedir','--console','--name','ClubAdminService','--distpath','backend\dist','--workpath','backend\build','--specpath','backend','backend\service.py')
if (Test-Path -LiteralPath 'package-lock.json') { Run $npmExe @('ci','--no-audit','--no-fund') } else { Run $npmExe @('install','--no-audit','--no-fund') }
$version = (Get-Content -LiteralPath 'package.json' -Raw | ConvertFrom-Json).version
$setup = "dist\ClubAdmin-Setup-$version-x64.exe"
$portable = 'dist\ClubAdmin-Electron.exe'
foreach ($f in @($setup,$portable,'dist\SHA256SUMS.txt')) { if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f -Force } }
Run $npmExe @('run','dist')
foreach ($f in @($setup,$portable)) { if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { throw "Build output missing: $f" } }
Get-FileHash -Algorithm SHA256 -LiteralPath @($setup,$portable) | ForEach-Object { $_.Hash + '  ' + (Split-Path -Leaf $_.Path) } | Set-Content -Encoding ASCII 'dist\SHA256SUMS.txt'
Write-Host 'Build complete. Test on a clean Windows PC before publication.'
