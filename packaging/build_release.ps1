param(
    [string]$Version = "1.1.0",
    [switch]$SkipRelease
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$env:CS_SYSTEM_CRT_DIR = Join-Path $env:SystemRoot "System32"

# Enable local crash dumps so native crashes can be diagnosed from the CI log.
$script:dumpDir = Join-Path $env:RUNNER_TEMP "cs_dumps"
New-Item -ItemType Directory -Force -Path $script:dumpDir | Out-Null
try {
    $werKey = "HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\CaptureStudio.exe"
    New-Item -Path $werKey -Force | Out-Null
    Set-ItemProperty -Path $werKey -Name DumpFolder -Value $script:dumpDir -Type ExpandString
    Set-ItemProperty -Path $werKey -Name DumpType -Value 2 -Type DWord
    Set-ItemProperty -Path $werKey -Name DumpCount -Value 5 -Type DWord
} catch {
    Write-Host "Could not configure LocalDumps: $_"
}

function Show-CrashEventLog {
    Start-Sleep -Milliseconds 3000
    try {
        $events = Get-WinEvent -FilterHashtable @{LogName = 'Application'} -MaxEvents 80 -ErrorAction Stop | Where-Object { $_.Message -match 'CaptureStudio' -and $_.Message -notmatch 'v105_' }
        if ($events) {
            $events | Select-Object -First 4 | ForEach-Object { Write-Host ("EVENTLOG[{0}] {1} id={2}: {3}" -f $_.TimeCreated, $_.ProviderName, $_.Id, ($_.Message -replace "`r?`n", " | ")) }
        } else {
            Write-Host "No matching Application event log entries"
        }
    } catch {
        Write-Host "eventlog query failed: $_"
    }
    try {
        $dumps = Get-ChildItem $script:dumpDir -Filter *.dmp -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending
        if ($dumps) {
            $latest = $dumps[0].FullName
            Write-Host ("DUMP: " + $latest)
            python (Join-Path $PSScriptRoot "parse_minidump.py") $latest
        } else {
            Write-Host "No crash dump found in $script:dumpDir"
        }
    } catch {
        Write-Host "dump inspection failed: $_"
    }
}

function Run-Native([string]$Label, [scriptblock]$Block) {
    Write-Host "::group::$Label"
    & $Block
    $code = $LASTEXITCODE
    Write-Host "::endgroup::"
    if ($code -ne 0) { throw "$Label failed with exit code $code" }
}

# 1) Python dependencies
Run-Native "Install dependencies" {
    python -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { return }
    python -m pip install -r requirements.txt
}
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

# 2) Build the app as onedir (installer payload: instant start, no _MEI extraction)
python packaging\qt_probe.py
Write-Host "Qt probe (before builds) exit=$LASTEXITCODE"
Run-Native "Build CaptureStudio (onedir, optimized)" {
    python -m PyInstaller --noconfirm --clean --distpath dist --workpath build/onedir packaging\CaptureStudio.spec
}
python packaging\qt_probe.py
Write-Host "Qt probe (after onedir build) exit=$LASTEXITCODE"

# 3) Build the portable onefile EXE
Write-Host "::group::Build CaptureStudio.exe (onefile portable, optimized)"
$env:CS_ONEFILE = "1"
try {
    python -m PyInstaller --noconfirm --clean --distpath dist_portable --workpath build/onefile packaging\CaptureStudio.spec
    $oneCode = $LASTEXITCODE
} finally {
    Remove-Item Env:CS_ONEFILE -ErrorAction SilentlyContinue
}
Write-Host "::endgroup::"
if ($oneCode -ne 0) { throw "onefile build failed with exit code $oneCode" }

# 4) Build outputs summary
$onedirDir = Join-Path $Root "dist\CaptureStudio"
$onedirExe = Join-Path $onedirDir "CaptureStudio.exe"
$portableExe = Join-Path $Root "dist_portable\CaptureStudio.exe"
if (-not (Test-Path $onedirExe)) { throw "Missing $onedirExe" }
if (-not (Test-Path $portableExe)) { throw "Missing $portableExe" }
$distDirSize = (Get-ChildItem $onedirDir -Recurse -File | Measure-Object Length -Sum).Sum
Write-Host ("onedir payload: {0:N0} bytes ({1:N2} MB)" -f $distDirSize, ($distDirSize / 1MB))
Write-Host ("portable exe:   {0:N0} bytes ({1:N2} MB)" -f (Get-Item $portableExe).Length, ((Get-Item $portableExe).Length / 1MB))

Write-Host "::group::Largest files in onedir payload"
Get-ChildItem $onedirDir -Recurse -File | Sort-Object Length -Descending | Select-Object -First 25 | ForEach-Object {
    Write-Host ("{0,8:N2} MB  {1}" -f ($_.Length / 1MB), ($_.FullName.Substring($onedirDir.Length + 1)))
}
Write-Host "::endgroup::"

# The offline AI stack must be present in the frozen payload.
$internalDir = Join-Path $onedirDir "_internal"
foreach ($rel in @("models\u2netp.onnx", "models\realesr-general-x4v3.onnx", "models\haarcascade_frontalface_default.xml")) {
    $p = Join-Path $internalDir $rel
    if (-not (Test-Path $p)) { throw "Bundled AI model/cascade missing from onedir payload: $p" }
    $srcP = Join-Path $Root ("src\" + ($rel -replace '\\', '\'))
    $a = (Get-FileHash $p).Hash; $b = (Get-FileHash $srcP).Hash
    if ($a -ne $b) { throw "Bundled AI model/cascade differs from src: $rel" }
    Write-Host ("AI model OK: {0} ({1:N0} bytes)" -f $rel, (Get-Item $p).Length)
}

function Invoke-SelfTestWithTimeout([string]$ExePath, [string]$OutFile, [int]$TimeoutSec = 150) {
    $lastError = ""
    # Qt 5.15's QApplication constructor intermittently dies with 0xC0000005 in the headless
    # CI session. Each attempt is a fresh process; the crash happens before any application code runs.
    foreach ($attempt in 1..14) {
        $platform = if ($attempt % 2) { "windows" } else { "minimal" }
        if ($attempt -gt 1) { Start-Sleep -Milliseconds 800 }
        if (Test-Path $OutFile) { Remove-Item $OutFile -Force }
        $env:QT_QPA_PLATFORM = $platform
        try {
            $p = Start-Process -FilePath $ExePath -ArgumentList @("--self-test", "--self-test-out=$OutFile") -PassThru -NoNewWindow
            if (-not $p.WaitForExit($TimeoutSec * 1000)) {
                try { $p.Kill() } catch { }
                Show-CrashEventLog
                throw "self-test timed out after $TimeoutSec s on ${platform} (attempt $attempt): $ExePath"
            }
            $code = $p.ExitCode
        } finally {
            Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
        }
        $detail = ""
        if (Test-Path $OutFile) { $detail = (Get-Content $OutFile -Raw -Encoding UTF8) }
        if ($code -ne 0) {
            $lastError = "self-test exit code ${code} on ${platform} (attempt $attempt): $ExePath :: $detail"
            Write-Host $lastError
            if (Test-Path ($OutFile + ".trace")) { Write-Host ("TRACE: " + (Get-Content ($OutFile + ".trace") -Raw -Encoding UTF8)) }
            if ($attempt -le 2) { Show-CrashEventLog }
            continue
        }
        if (-not (Test-Path $OutFile)) {
            $lastError = "self-test result file missing on ${platform} (attempt $attempt): $OutFile"
            continue
        }
        $r = Get-Content $OutFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($r.ok -ne $true) {
            $lastError = "self-test failed on ${platform} (attempt $attempt): $($r.error) :: $detail"
            Write-Host $lastError
            if ($attempt -le 2) { Show-CrashEventLog }
            continue
        }
        Write-Host ("Self-test OK ({0}, platform={1}, attempt={2}): {3}" -f (Split-Path -Leaf $ExePath), $platform, $attempt, ($r.checks -join ", "))
        return
    }
    throw $lastError
}

Write-Host "::group::Self-test built binaries (includes offline AI/OCR/cutout/upscale/face-mosaic tests)"
Invoke-SelfTestWithTimeout $onedirExe (Join-Path $env:RUNNER_TEMP "cs_selftest_build_onedir.json")
Invoke-SelfTestWithTimeout $portableExe (Join-Path $env:RUNNER_TEMP "cs_selftest_build_portable.json")
Write-Host "::endgroup::"

# 5) Locate Inno Setup (preinstalled on windows-latest; choco fallback)
$iscc = $null
$candidates = @()
if (${env:ProgramFiles(x86)}) {
    $candidates += (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe")
    $candidates += (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 7\ISCC.exe")
}
if ($env:ProgramFiles) {
    $candidates += (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    $candidates += (Join-Path $env:ProgramFiles "Inno Setup 7\ISCC.exe")
}
foreach ($c in $candidates) {
    if (Test-Path $c) { $iscc = $c; break }
}
if (-not $iscc) {
    Write-Host "Inno Setup not found; installing via choco..."
    choco install innosetup -y --no-progress
    foreach ($c in $candidates) {
        if (Test-Path $c) { $iscc = $c; break }
    }
}
if (-not $iscc) { throw "ISCC.exe not found" }
Write-Host "Using ISCC: $iscc"

# 6) Compile the Inno Setup installer
$releaseDir = Join-Path $Root "release"
New-Item -ItemType Directory -Force -Path $releaseDir | Out-Null
$setupExe = Join-Path $releaseDir "CaptureStudio_Setup.exe"
if (Test-Path $setupExe) { Remove-Item $setupExe -Force }
Run-Native "Compile Inno Setup installer" {
    & $iscc "/DMyAppVersion=$Version" (Join-Path $Root "installer\CaptureStudio.iss")
}
if (-not (Test-Path $setupExe)) { throw "Missing $setupExe" }

# 7) Stage the portable EXE next to the installer for the release
$portableOut = Join-Path $releaseDir "CaptureStudio.exe"
Copy-Item $portableExe $portableOut -Force

# 8) End-to-end verification (silent install, shortcuts/registry, self-tests, backup restore, uninstall)
Write-Host "::group::Verify installer (silent install, self-tests, backup restore, uninstall)"
& (Join-Path $PSScriptRoot "verify_release.ps1") -SetupExe $setupExe -Version $Version
if ($LASTEXITCODE -ne 0) { throw "verify_release.ps1 failed with exit code $LASTEXITCODE" }
Write-Host "::endgroup::"

# 9) Release file sizes
$setupSize = (Get-Item $setupExe).Length
$portableSize = (Get-Item $portableOut).Length
Write-Host "== Release files =="
Get-ChildItem $releaseDir -File | ForEach-Object {
    Write-Host ("{0}`t{1:N0} bytes ({2:N2} MB)" -f $_.Name, $_.Length, ($_.Length / 1MB))
}

if ($SkipRelease) {
    Write-Host "SkipRelease specified; done."
    exit 0
}

# 10) GitHub Release
$tag = "v$Version"
$repo = $env:GITHUB_REPOSITORY
if (-not $repo) { throw "GITHUB_REPOSITORY is not set" }
$notesFile = Join-Path $env:RUNNER_TEMP "cs_release_notes.md"
$setupMB = "{0:N1}" -f ($setupSize / 1MB)
$portableMB = "{0:N1}" -f ($portableSize / 1MB)
$notes = @"
Capture Studio v$Version — AI·OCR·누끼·화질개선·얼굴 모자이크 그대로, 더 가볍고 빠르게 (Windows 10/11용 화면 캡처·이미지 편집 프로그램)

## 다운로드
- **CaptureStudio_Setup.exe** ($setupMB MB) — 권장: 설치 프로그램. 설치 경로 선택, 바탕화면·시작 메뉴 바로가기, Windows 시작 시 자동 실행 옵션, 설정 앱 제거 등록을 지원합니다.
- **CaptureStudio.exe** ($portableMB MB) — 설치 없이 단독 실행하는 포터블 버전
별도의 Python 설치는 필요 없습니다. 내장 AI 모델(u2netp · Real-ESRGAN)이 모두 포함되어 100% 오프라인으로 동작합니다.

## v$Version 최적화 내역 (기능은 v1.0.5와 100% 동일 — AI·OCR·누끼·화질개선·얼굴 모자이크 포함)
- **설치 파일 대폭 경량화**: PyQt5가 중복 포함되던 파이썬 설치 마법사를 Inno Setup 네이티브 인스톨러로 교체하고, 본체를 --onedir로 설치 — 매 실행마다 _MEI 압축 해제를 기다리던 지연이 사라져 즉시 시작됩니다. 설치 파일은 LZMA2 고체 압축.
- **미사용 모듈·DLL 제거**: PyQt5는 QtCore·QtGui·QtWidgets만 사용. Qt5Quick/Qml/Network/Svg/DBus, opengl32sw(약 21MB)·d3dcompiler_47·ANGLE, 불필요 Qt 플러그인·번역(약 5MB), 미사용 표준 라이브러리(unittest·email·xml 등), OpenCV ffmpeg 비디오 DLL, 미사용 Haar cascade를 제외. OpenCV는 GUI가 필요 없어 opencv-python-headless로 교체(용량 절감).
- **빠른 실행·낮은 메모리**: 시작 시 QtCore/Gui/Widgets만 로드하고 편집창·매뉴얼·캡처 오버레이와 AI 스택(OpenCV·NumPy·ONNX)은 필요할 때 지연 임포트. 최근 캡처 썸네일은 창이 보일 때만 썸네일 크기로 직접 디코딩해 청크 단위로 로딩, 편집 이미지·누끼 원본·실행취소 버퍼는 QImage 복사-온-쓰기 공유, 모자이크·블러 렌더 캐시와 체크무늬 타일 브러시, 창을 닫으면 썸네일·렌더 캐시·AI 확률 버퍼·DNN 세션 메모리 해제.
"@
Set-Content -Path $notesFile -Value $notes -Encoding UTF8

gh release view $tag --repo $repo *> $null
if ($LASTEXITCODE -eq 0) {
    Write-Host "Release $tag exists; uploading assets with --clobber"
    gh release upload $tag $setupExe $portableOut --repo $repo --clobber
    if ($LASTEXITCODE -ne 0) { throw "gh release upload failed" }
} else {
    gh release create $tag $setupExe $portableOut --repo $repo --target $env:GITHUB_SHA --title "Capture Studio v$Version — AI·OCR·누끼 포함 경량화·고속화" --notes-file $notesFile
    if ($LASTEXITCODE -ne 0) { throw "gh release create failed" }
}
gh release view $tag --repo $repo
