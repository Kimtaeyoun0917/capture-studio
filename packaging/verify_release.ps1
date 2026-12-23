param(
    [Parameter(Mandatory = $true)][string]$SetupExe,
    [string]$Version = "1.1.0"
)

$ErrorActionPreference = "Stop"

function Assert-True($condition, [string]$message) {
    if (-not $condition) { throw "VERIFY FAILED: $message" }
}

function Invoke-SilentInstall([string]$exe, [string]$dir) {
    $argList = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/DIR=`"$dir`"")
    $p = Start-Process -FilePath $exe -ArgumentList $argList -PassThru
    if (-not $p.WaitForExit(240000)) {
        try { $p.Kill() } catch { }
        throw "installer timed out after 240 s: $exe"
    }
    return $p.ExitCode
}

function Invoke-SilentUninstall([string]$dir) {
    $uninst = Join-Path $dir "unins000.exe"
    if (Test-Path $uninst) {
        $p = Start-Process -FilePath $uninst -ArgumentList @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART") -PassThru
        if (-not $p.WaitForExit(120000)) {
            try { $p.Kill() } catch { }
            throw "uninstaller timed out after 120 s: $uninst"
        }
        Assert-True ($p.ExitCode -eq 0) "uninstaller exit code $($p.ExitCode)"
        for ($i = 0; $i -lt 30 -and (Test-Path $dir); $i++) { Start-Sleep -Milliseconds 500 }
    }
}

function Get-RunValue() {
    try {
        return (Get-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "CaptureStudio" -ErrorAction Stop).CaptureStudio
    } catch {
        return $null
    }
}

function Get-UninstallEntry() {
    $entries = Get-ChildItem "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall" -ErrorAction SilentlyContinue |
        ForEach-Object { Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue } |
        Where-Object { $_.DisplayName -eq "Capture Studio" }
    return $entries
}

function Show-CrashDiagnostics {
    Start-Sleep -Milliseconds 1500
    try {
        $events = Get-WinEvent -FilterHashtable @{LogName = 'Application'} -MaxEvents 80 -ErrorAction Stop | Where-Object { $_.Message -match 'CaptureStudio' }
        if ($events) {
            $events | Select-Object -First 3 | ForEach-Object { Write-Host ("EVENTLOG[{0}] {1} id={2}: {3}" -f $_.TimeCreated, $_.ProviderName, $_.Id, ($_.Message -replace "`r?`n", " | ")) }
        }
    } catch { }
    try {
        $dumpDir = Join-Path $env:RUNNER_TEMP "cs_dumps"
        $dumps = Get-ChildItem $dumpDir -Filter *.dmp -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending
        if ($dumps) {
            Write-Host ("DUMP: " + $dumps[0].FullName)
            python (Join-Path $PSScriptRoot "parse_minidump.py") $dumps[0].FullName
        }
    } catch { }
}

function Invoke-SelfTest([string]$exePath, [string]$outFile) {
    $lastError = ""
    # Qt 5.15's QApplication constructor intermittently dies with 0xC0000005 in the headless
    # CI session before any app code executes; retry with fresh processes (alternating the two
    # Qt platform plugins we ship). A real app failure fails on every attempt.
    foreach ($attempt in 1..6) {
        $platform = if ($attempt % 2) { "windows" } else { "minimal" }
        if (Test-Path $outFile) { Remove-Item $outFile -Force }
        $env:QT_QPA_PLATFORM = $platform
        try {
            $p = Start-Process -FilePath $exePath -ArgumentList @("--self-test", "--self-test-out=$outFile") -PassThru -NoNewWindow
            if (-not $p.WaitForExit(150000)) {
                try { $p.Kill() } catch { }
                Show-CrashDiagnostics
                Assert-True $false "self-test timed out after 150 s on $platform (attempt $attempt): $exePath"
            }
            $code = $p.ExitCode
        } finally {
            Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
        }
        $detail = ""
        if (Test-Path $outFile) { $detail = (Get-Content $outFile -Raw -Encoding UTF8) }
        if ($code -ne 0) {
            $lastError = "self-test exit code $code on $platform (attempt $attempt) for $exePath :: $detail"
            Write-Host $lastError
            if (Test-Path ($outFile + ".trace")) { Write-Host ("TRACE: " + (Get-Content ($outFile + ".trace") -Raw -Encoding UTF8)) }
            if ($attempt -le 2) { Show-CrashDiagnostics }
            continue
        }
        if (-not (Test-Path $outFile)) {
            $lastError = "self-test result file missing on ${platform} (attempt $attempt): $outFile"
            continue
        }
        $result = Get-Content $outFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($result.ok -ne $true) {
            $lastError = "self-test not ok on ${platform} (attempt $attempt): $($result.error) :: $detail"
            Write-Host $lastError
            if ($attempt -le 2) { Show-CrashDiagnostics }
            continue
        }
        Write-Host ("Self-test OK ({0}, platform={1}, attempt={2})" -f (Split-Path -Leaf $exePath), $platform, $attempt)
        return $result
    }
    Assert-True $false $lastError
}

$setupFull = (Resolve-Path $SetupExe).Path
$setupLen = (Get-Item $setupFull).Length
Write-Host "Verifying installer: $setupFull ($setupLen bytes)"

# ---------- Test A: clean silent install -> shortcuts / startup / uninstall entry / self-test / uninstall ----------
$dirA = Join-Path $env:RUNNER_TEMP "cs_verify_clean"
if (Test-Path $dirA) { Remove-Item -Recurse -Force $dirA }
Remove-Item "$env:LOCALAPPDATA\CaptureStudio" -Recurse -Force -ErrorAction SilentlyContinue

$code = Invoke-SilentInstall $setupFull $dirA
Assert-True ($code -eq 0) "clean install exit code $code"
Assert-True (Test-Path (Join-Path $dirA "CaptureStudio.exe")) "CaptureStudio.exe missing"
Assert-True (Test-Path (Join-Path $dirA "_internal")) "_internal folder missing (should be a --onedir install)"
Assert-True (Test-Path (Join-Path $dirA "capture_studio.ico")) "capture_studio.ico missing"
$tpl = Join-Path $dirA "SetupTemplate.exe"
Assert-True (Test-Path $tpl) "SetupTemplate.exe (export template) missing"
Assert-True ((Get-FileHash $tpl).Hash -eq (Get-FileHash $setupFull).Hash) "SetupTemplate.exe differs from Setup exe"

# Offline AI stack present in the installed payload
foreach ($rel in @("models\u2netp.onnx", "models\realesr-general-x4v3.onnx")) {
    $p = Join-Path $dirA ("_internal\" + $rel)
    Assert-True (Test-Path $p) "installed AI model missing: $p"
}
$cascade = Join-Path $dirA "_internal\cv2\data\haarcascade_frontalface_default.xml"
Assert-True (Test-Path $cascade) "installed face cascade missing: $cascade"
Write-Host "Installed AI model + face cascade files: OK"

$runVal = Get-RunValue
Assert-True ($runVal -eq "`"$(Join-Path $dirA 'CaptureStudio.exe')`"") "HKCU Run value unexpected: '$runVal'"

$desktopLnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "Capture Studio.lnk"
Assert-True (Test-Path $desktopLnk) "desktop shortcut missing: $desktopLnk"
$startMenuLnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Capture Studio\Capture Studio.lnk"
Assert-True (Test-Path $startMenuLnk) "Start Menu shortcut missing: $startMenuLnk"

$uninstallEntries = Get-UninstallEntry
Assert-True ($uninstallEntries) "uninstall entry (Settings > Apps) missing"
Assert-True (($uninstallEntries | Where-Object { $_.DisplayVersion -eq $Version })) "DisplayVersion is not $Version"

$resultA = Invoke-SelfTest (Join-Path $dirA "CaptureStudio.exe") (Join-Path $env:RUNNER_TEMP "cs_selftest_installed_clean.json")
Write-Host ("Self-test checks: " + ($resultA.checks -join ", "))

Invoke-SilentUninstall $dirA
Assert-True (-not (Test-Path $dirA)) "install dir still exists after uninstall: $dirA"
Assert-True (-not (Test-Path $desktopLnk)) "desktop shortcut still exists after uninstall"
Assert-True (-not (Test-Path $startMenuLnk)) "Start Menu shortcut still exists after uninstall"
Assert-True ($null -eq (Get-RunValue)) "HKCU Run value still exists after uninstall"
Assert-True (-not (Get-UninstallEntry)) "uninstall registry entry still exists after uninstall"
Write-Host "Test A (clean install / shortcuts / startup / uninstall entry / self-test / uninstall): PASS"

# ---------- Test B: embedded backup payload appended to the Setup EXE ----------
$backupSetup = Join-Path $env:RUNNER_TEMP "CaptureStudio_Setup_verify_backup.exe"
$payload = @{
    version = 2
    settings = @{
        auto_save = $false
        auto_save_dir = "C:\Users\nonexistent_other_pc\Documents\CaptureStudio\Captures"
        editor_prefs = @{ pen_width = 7; blur_strength = 14; ai_upscale_preset = "QHD"; ai_upscale_strength = "high" }
        global_hotkeys = @{ fixed_capture = "Ctrl+Alt+1"; freeform_capture = "Ctrl+Alt+2"; open_history = "Ctrl+Alt+3" }
        tool_hotkeys = @{ snuggi = "K"; ocr = "X" }
    }
    presets = @( @{ name = "VerifyPreset"; width = 777; height = 555 } )
}
$json = $payload | ConvertTo-Json -Depth 6 -Compress
$startTag = "`n###CAPTURESTUDIO_BACKUP_START###"
$endTag = "###CAPTURESTUDIO_BACKUP_END###"
$allBytes = [System.IO.File]::ReadAllBytes($setupFull)
$fs = [System.IO.File]::Open($backupSetup, [System.IO.FileMode]::Create, [System.IO.FileAccess]::Write)
try {
    $fs.Write($allBytes, 0, $allBytes.Length)
    $tagBytes = [System.Text.Encoding]::ASCII.GetBytes($startTag)
    $fs.Write($tagBytes, 0, $tagBytes.Length)
    $jsonBytes = [System.Text.Encoding]::UTF8.GetBytes($json)
    $fs.Write($jsonBytes, 0, $jsonBytes.Length)
    $endBytes = [System.Text.Encoding]::ASCII.GetBytes($endTag)
    $fs.Write($endBytes, 0, $endBytes.Length)
} finally {
    $fs.Close()
}

$dirB = Join-Path $env:RUNNER_TEMP "cs_verify_backup"
if (Test-Path $dirB) { Remove-Item -Recurse -Force $dirB }
Remove-Item "$env:LOCALAPPDATA\CaptureStudio" -Recurse -Force -ErrorAction SilentlyContinue

$code = Invoke-SilentInstall $backupSetup $dirB
Assert-True ($code -eq 0) "backup-payload install exit code $code (appending backup bytes must not break the Inno installer)"

$settingsPath = Join-Path $env:LOCALAPPDATA "CaptureStudio\settings.json"
Assert-True (Test-Path $settingsPath) "settings.json was not restored: $settingsPath"
$settings = Get-Content $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
Assert-True ($settings.auto_save -eq $false) "restored auto_save expected false, got $($settings.auto_save)"
Assert-True ($settings.editor_prefs.pen_width -eq 7) "restored editor_prefs.pen_width expected 7, got $($settings.editor_prefs.pen_width)"
Assert-True ($settings.editor_prefs.blur_strength -eq 14) "restored editor_prefs.blur_strength expected 14"
Assert-True ($settings.editor_prefs.ai_upscale_preset -eq "QHD") "restored ai_upscale_preset expected QHD, got $($settings.editor_prefs.ai_upscale_preset)"
Assert-True ($settings.editor_prefs.ai_upscale_strength -eq "high") "restored ai_upscale_strength expected high"
Assert-True ($settings.global_hotkeys.fixed_capture -eq "Ctrl+Alt+1") "restored global hotkey expected Ctrl+Alt+1, got $($settings.global_hotkeys.fixed_capture)"
Assert-True ($settings.tool_hotkeys.snuggi -eq "K") "restored tool hotkey snuggi expected K"
$expectedDir = Join-Path $env:USERPROFILE "Documents\CaptureStudio\Captures"
Assert-True ($settings.auto_save_dir -eq $expectedDir) "foreign auto_save_dir was not reset to $expectedDir (got $($settings.auto_save_dir))"

$dbPath = Join-Path $env:LOCALAPPDATA "CaptureStudio\capture_studio.db"
$presetCount = & python -c "import sqlite3, sys; con = sqlite3.connect(sys.argv[1]); print(con.execute('select count(*) from Presets where width=777 and height=555').fetchone()[0])" $dbPath
Assert-True ([int]$presetCount -eq 1) "backup preset (777x555) not restored into SQLite DB (count=$presetCount)"

$resultB = Invoke-SelfTest (Join-Path $dirB "CaptureStudio.exe") (Join-Path $env:RUNNER_TEMP "cs_selftest_installed_backup.json")
Write-Host ("Self-test checks (after backup restore): " + ($resultB.checks -join ", "))

Invoke-SilentUninstall $dirB
Remove-Item "$env:LOCALAPPDATA\CaptureStudio" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $backupSetup -Force -ErrorAction SilentlyContinue
Write-Host "Test B (embedded backup restore via appended payload): PASS"

# ---------- Test C: portable onefile EXE ----------
$portable = Join-Path (Split-Path -Parent $PSScriptRoot) "release\CaptureStudio.exe"
if (Test-Path $portable) {
    $resultC = Invoke-SelfTest $portable (Join-Path $env:RUNNER_TEMP "cs_selftest_portable.json")
    Write-Host ("Self-test checks (portable onefile): " + ($resultC.checks -join ", "))
    Write-Host "Test C (portable onefile self-test): PASS"
}

Write-Host "ALL INSTALLER VERIFICATIONS PASSED"
exit 0
