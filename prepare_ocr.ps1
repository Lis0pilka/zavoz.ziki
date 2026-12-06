# Stages only executable, DLLs, model data and notices; no settings or credentials.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$tools = Join-Path $PSScriptRoot '.build-tools'
New-Item -ItemType Directory -Force -Path $tools | Out-Null
$preferred = Join-Path $tools 'tesseract-5.5.0'
function Find-OcrSource {
    $paths = @($env:CLUBADMIN_TESSERACT_DIR, $preferred, 'E:\hyinya')
    foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:ProgramW6432)) {
        if ($base) { $paths += [IO.Path]::Combine($base, 'Tesseract-OCR') }
    }
    if ($env:LOCALAPPDATA) {
        $paths += [IO.Path]::Combine($env:LOCALAPPDATA, 'Programs\Tesseract-OCR')
        $paths += [IO.Path]::Combine($env:LOCALAPPDATA, 'Tesseract-OCR')
    }
    $cmd = Get-Command tesseract.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { $paths += (Split-Path -Parent $cmd.Source) }
    foreach ($hive in @('HKLM:', 'HKCU:')) {
        foreach ($key in @('Software\Tesseract-OCR', 'Software\WOW6432Node\Tesseract-OCR', 'Software\Microsoft\Windows\CurrentVersion\Uninstall\Tesseract-OCR', 'Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Tesseract-OCR')) {
            $entry = Get-ItemProperty -LiteralPath "$hive\$key" -ErrorAction SilentlyContinue
            if ($entry) { $paths += @($entry.InstallDir, $entry.InstallLocation, $entry.Path) }
        }
    }
    foreach ($p in ($paths | Where-Object { $_ -is [string] -and $_.Trim() } | Select-Object -Unique)) {
        if (-not (Test-Path -LiteralPath $p -PathType Container -ErrorAction SilentlyContinue)) { continue }
        $exePath = [IO.Path]::Combine($p, 'tesseract.exe')
        if (Test-Path -LiteralPath $exePath -PathType Leaf) { return (Resolve-Path -LiteralPath $p).Path }
    }
    return $null
}
$source = Find-OcrSource
if (-not $source) {
    $installer = Join-Path $tools 'tesseract-ocr-w64-setup-5.5.0.20241111.exe'
    if (-not (Test-Path -LiteralPath $installer)) {
        Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/tesseract-ocr/tesseract/releases/download/5.5.0/tesseract-ocr-w64-setup-5.5.0.20241111.exe' -OutFile "$installer.part"
        Move-Item -LiteralPath "$installer.part" -Destination $installer -Force
    }
    if ((Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash -ne 'F3FC4236425B690C8BE756F35793F77394EE004BE0A6460A440C754D892F68BC') {
        Remove-Item -LiteralPath $installer -Force
        throw 'Tesseract installer SHA256 mismatch.'
    }
    # This NSIS release can ignore /D. Use the default destination on CI,
    # and rediscover the actual installation directory after it exits.
    if ($env:GITHUB_ACTIONS -eq 'true') { $installArgs = '/S' }
    else {
        if (Test-Path -LiteralPath $preferred) { throw "Incomplete OCR folder: $preferred. Inspect it before retrying." }
        $installArgs = '/S /D=' + $preferred
    }
    Write-Host "Preparing Tesseract with arguments: $installArgs"
    $proc = Start-Process -FilePath $installer -ArgumentList $installArgs -Wait -PassThru
    Write-Host "Tesseract installer exit code: $($proc.ExitCode)"
    if ($proc.ExitCode -notin @(0,3010)) { throw "Tesseract installer failed: $($proc.ExitCode)" }
    for ($i = 0; $i -lt 12; $i++) {
        $source = Find-OcrSource
        if ($source) { break }
        Start-Sleep -Seconds 2
    }
    if (-not $source) { throw 'Tesseract executable missing after installation. Checked Program Files, LocalAppData, registry, PATH and requested folder.' }
}
Write-Host "OCR source: $source"
$dest = Join-Path $PSScriptRoot 'vendor\tesseract'
if ((Resolve-Path -LiteralPath $source).Path.TrimEnd('\') -eq $dest.TrimEnd('\')) { throw 'Choose the original OCR installation, not vendor.' }
if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
New-Item -ItemType Directory -Path (Join-Path $dest 'tessdata') -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $source 'tesseract.exe') -Destination $dest
Get-ChildItem -LiteralPath $source -File -Filter '*.dll' | Copy-Item -Destination $dest
foreach ($lang in @('eng','rus')) {
    $model = Join-Path $source "tessdata\$lang.traineddata"
    if (-not (Test-Path -LiteralPath $model -PathType Leaf)) {
        $model = Join-Path $tools "$lang.traineddata"
        if (-not (Test-Path -LiteralPath $model -PathType Leaf)) {
            Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/$lang.traineddata" -OutFile "$model.part"
            Move-Item -LiteralPath "$model.part" -Destination $model -Force
        }
    }
    Copy-Item -LiteralPath $model -Destination (Join-Path $dest 'tessdata')
}
# The staged OCR needs the TSV config for coordinate-based recognition.
$configs = Join-Path $dest 'tessdata\configs'
New-Item -ItemType Directory -Path $configs -Force | Out-Null
[IO.File]::WriteAllText((Join-Path $configs 'tsv'), "tessedit_create_tsv 1`n", [Text.Encoding]::ASCII)
Get-ChildItem -LiteralPath $source -Force | Where-Object { $_.Name -match '^(licen[cs]e|copying|copyright|notice|authors|readme|third.party)' } | Copy-Item -Destination $dest -Recurse -Force
if (Test-Path -LiteralPath (Join-Path $source 'tessdata')) {
    Get-ChildItem -LiteralPath (Join-Path $source 'tessdata') -File | Where-Object { $_.Name -match '^(licen[cs]e|copying|copyright|notice|authors|readme)' } | Copy-Item -Destination (Join-Path $dest 'tessdata')
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'OCR-NOTICES.txt') -Destination $dest
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'OCR-APACHE-2.0.txt') -Destination $dest
$exe = Join-Path $dest 'tesseract.exe'
$data = Join-Path $dest 'tessdata'
& $exe --version
if ($LASTEXITCODE -ne 0) { throw 'Bundled tesseract --version failed.' }
$langs = @(& $exe --tessdata-dir $data --list-langs)
if ($LASTEXITCODE -ne 0 -or $langs -notcontains 'eng' -or $langs -notcontains 'rus') { throw 'Bundled OCR language check failed.' }
# Test model loading and actual recognition with a synthetic image, without user data.
$sample = Join-Path $tools 'ocr-smoke.png'
[IO.File]::WriteAllBytes($sample, [Convert]::FromBase64String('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'))
& $exe $sample stdout --tessdata-dir $data -l eng+rus --psm 6
if ($LASTEXITCODE -ne 0) { throw 'OCR model loading test failed.' }
# Verify the exact TSV output used by the application, not just plain text.
$tsv = @(& $exe $sample stdout --tessdata-dir $data -l eng+rus --psm 6 tsv)
if ($LASTEXITCODE -ne 0) { throw 'OCR TSV smoke test failed.' }
$expectedHeader = "level`tpage_num`tblock_num`tpar_num`tline_num`tword_num`tleft`ttop`twidth`theight`tconf`ttext"
if ($tsv.Count -lt 2 -or $tsv[0].TrimEnd() -ne $expectedHeader) { throw 'OCR TSV header missing or invalid.' }
$rows = @($tsv | ConvertFrom-Csv -Delimiter "`t")
$words = @($rows | Where-Object { $_.level -eq '5' -and $_.text -and [int]$_.width -gt 0 -and [int]$_.height -gt 0 })
if (($words.text -join ' ') -notmatch 'OCR\s+TEST\s+123') { throw 'OCR TSV recognition test failed.' }
Write-Host 'OCR TSV smoke test passed.'
Remove-Item -LiteralPath $sample -Force
Write-Host 'OCR staging completed. Review third-party license notices before public redistribution.'
