# Full Release Build Script for QuickConvert (Isolated D-drive venv + Native Win11 DLL + Inno Setup 6)
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Workspace   = Split-Path -Parent $ProjectRoot
$VenvPy      = Join-Path $Workspace ".build_venvs\QuickConvert\Scripts\python.exe"
$PyInstaller = Join-Path $Workspace ".build_venvs\QuickConvert\Scripts\pyinstaller.exe"
$FfmpegExe   = Join-Path $Workspace ".build_cache\ffmpeg\ffmpeg.exe"
$IsccExe     = Join-Path $Workspace ".build_cache\InnoSetup6\ISCC.exe"

if (!(Test-Path $VenvPy))      { throw "Isolated venv not found: $VenvPy" }
if (!(Test-Path $FfmpegExe))   { throw "Static ffmpeg.exe not found: $FfmpegExe" }
if (!(Test-Path $IsccExe))     { throw "Inno Setup ISCC.exe not found: $IsccExe" }

Write-Host "=== [1/5] Generating icons & building native Win11 Shell Extension ==="
& $VenvPy (Join-Path $ProjectRoot "scripts\generate_icons.py")
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed!" }

& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $ProjectRoot "shell_ext\build_shell_ext.ps1")
if ($LASTEXITCODE -ne 0) { throw "Shell extension build failed!" }

Write-Host "=== [2/5] Running PyInstaller (isolated minimal venv, zero console window) ==="
$BuildWork = Join-Path $ProjectRoot "build_tmp"
$DistDir   = Join-Path $ProjectRoot "dist_tmp"
$StageApp  = Join-Path $ProjectRoot "staging\app"
Remove-Item $BuildWork, $DistDir, (Join-Path $ProjectRoot "staging") -Recurse -Force -ErrorAction SilentlyContinue

$Excludes = @(
    "tkinter", "_tkinter", "unittest", "test", "pytest", "pydoc",
    "matplotlib", "scipy", "pandas", "IPython", "jupyter",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
    "PySide6.QtMultimedia", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtSql",
    "PySide6.QtCharts", "PySide6.QtPdf", "PySide6.QtOpenGL", "PySide6.QtPositioning",
    "PySide6.QtSensors", "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtWebSockets",
    "PySide6.QtWebChannel", "PySide6.QtPrintSupport", "PySide6.QtDesigner", "PySide6.QtTest"
)
$ExcludeArgs = @()
foreach ($ex in $Excludes) {
    $ExcludeArgs += @("--exclude-module", $ex)
}

Push-Location $ProjectRoot
try {
    & $PyInstaller `
        --noconfirm `
        --clean `
        --onedir `
        --windowed `
        --name "QuickConvert" `
        --icon "$(Join-Path $ProjectRoot 'assets\app_icon.ico')" `
        --distpath $DistDir `
        --workpath $BuildWork `
        --specpath $BuildWork `
        --add-data "$(Join-Path $ProjectRoot 'assets\icons');assets\icons" `
        --add-data "$(Join-Path $ProjectRoot 'assets\app_icon.ico');assets" `
        --hidden-import "win32com.client" `
        --hidden-import "pythoncom" `
        --hidden-import "pywintypes" `
        --hidden-import "pillow_heif" `
        @ExcludeArgs `
        "run_app.py"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed!" }
} finally {
    Pop-Location
}

Write-Host "=== [3/5] Slimming unused Qt plugins & staging clean app directory ==="
$BuiltApp = Join-Path $DistDir "QuickConvert"
# Remove unused heavy Qt binaries/plugins that PySide6-Essentials may pull in
$UnusedQtFiles = @(
    "Qt6Quick*.dll", "Qt6Qml*.dll", "Qt6Pdf*.dll", "Qt6OpenGL*.dll",
    "Qt6Sql*.dll", "Qt6Test*.dll", "Qt6VirtualKeyboard*.dll", "opengl32sw.dll", "d3dcompiler_47.dll"
)
foreach ($pat in $UnusedQtFiles) {
    Get-ChildItem (Join-Path $BuiltApp "_internal") -Recurse -Filter $pat -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
}

New-Item -ItemType Directory -Force $StageApp | Out-Null
Copy-Item "$BuiltApp\*" $StageApp -Recurse -Force

# Copy assets\app_icon.ico to top-level assets/ for installer & shell extension icon lookup
New-Item -ItemType Directory -Force (Join-Path $StageApp "assets") | Out-Null
Copy-Item (Join-Path $ProjectRoot "assets\app_icon.ico") (Join-Path $StageApp "assets\app_icon.ico") -Force

# Copy standalone static ffmpeg.exe
New-Item -ItemType Directory -Force (Join-Path $StageApp "bin") | Out-Null
Copy-Item $FfmpegExe (Join-Path $StageApp "bin\ffmpeg.exe") -Force

# Copy signed native Win11 Shell Extension DLL + MSIX + Public Cert (NEVER .pfx!)
New-Item -ItemType Directory -Force (Join-Path $StageApp "shell_ext") | Out-Null
Copy-Item (Join-Path $ProjectRoot "shell_ext\out\QuickConvertShellExt.dll") (Join-Path $StageApp "shell_ext\") -Force
Copy-Item (Join-Path $ProjectRoot "shell_ext\out\QuickConvertShellExt.msix") (Join-Path $StageApp "shell_ext\") -Force
Copy-Item (Join-Path $ProjectRoot "shell_ext\out\QuickConvertCert.cer") (Join-Path $StageApp "shell_ext\") -Force

Write-Host "=== [4/5] Auditing staged bundle size & top 10 largest items ==="
$TotalMB = [math]::Round(((Get-ChildItem $StageApp -Recurse -File | Measure-Object -Property Length -Sum).Sum / 1MB), 2)
Write-Host "Total staged uncompressed size: $TotalMB MB"
Get-ChildItem $StageApp | ForEach-Object {
    $sz = if ($_.PSIsContainer) {
        (Get-ChildItem $_.FullName -Recurse -File | Measure-Object -Property Length -Sum).Sum
    } else { $_.Length }
    [PSCustomObject]@{ Name = $_.Name; MB = [math]::Round($sz / 1MB, 2) }
} | Sort-Object MB -Descending | Format-Table -AutoSize

Write-Host "Top 10 largest folders inside _internal:"
Get-ChildItem (Join-Path $StageApp "_internal") -Directory | ForEach-Object {
    $sz = (Get-ChildItem $_.FullName -Recurse -File | Measure-Object -Property Length -Sum).Sum
    [PSCustomObject]@{ Folder = $_.Name; MB = [math]::Round($sz / 1MB, 2) }
} | Sort-Object MB -Descending | Select-Object -First 10 | Format-Table -AutoSize

Write-Host "=== [5/5] Compiling Inno Setup 6 Traditional Chinese Setup.exe ==="
$IssPath = Join-Path $ProjectRoot "installer\QuickConvert.iss"
& $IsccExe $IssPath
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed!" }

# Cleanup temp PyInstaller work dirs (keep Release\QuickConvert_Setup_v1.0.0.exe)
Remove-Item $BuildWork, $DistDir -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "=== BUILD COMPLETE ==="
Get-ChildItem (Join-Path $ProjectRoot "Release") | Select-Object Name, @{N='MB';E={[math]::Round($_.Length/1MB,2)}}
