# Compile native x64 IExplorerCommand COM DLL + Signed Sparse MSIX (zero hardcoded paths)
$ErrorActionPreference = "Stop"

$ShellExtDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ShellExtDir
$OutDir      = Join-Path $ShellExtDir "out"
$MsixStage   = Join-Path $ShellExtDir "msix_stage"
$CertCache   = Join-Path (Split-Path -Parent $ProjectRoot) ".build_cache\quickconvert_cert"

New-Item -ItemType Directory -Force $OutDir, $MsixStage, $CertCache | Out-Null

# 1. Locate Visual Studio vcvars64.bat dynamically
$vsWhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vcVars = $null
if (Test-Path $vsWhere) {
    $vsPath = & $vsWhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if ($vsPath) {
        $candidate = Join-Path $vsPath "VC\Auxiliary\Build\vcvars64.bat"
        if (Test-Path $candidate) { $vcVars = $candidate }
    }
}
if (-not $vcVars) {
    $found = Get-ChildItem "${env:ProgramFiles}\Microsoft Visual Studio", "${env:ProgramFiles(x86)}\Microsoft Visual Studio" -Recurse -Filter "vcvars64.bat" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($found) { $vcVars = $found.FullName }
}
if (-not $vcVars) { throw "Cannot locate Visual Studio vcvars64.bat!" }
Write-Host "Using vcvars64: $vcVars"

# 2. Locate Windows SDK makeappx.exe and signtool.exe
$sdkBinRoot = "${env:ProgramFiles(x86)}\Windows Kits\10\bin"
$makeAppx = Get-ChildItem $sdkBinRoot -Recurse -Filter "makeappx.exe" -ErrorAction SilentlyContinue | Where-Object { $_.Directory.Name -eq "x64" } | Sort-Object FullName -Descending | Select-Object -First 1
$signTool = Get-ChildItem $sdkBinRoot -Recurse -Filter "signtool.exe" -ErrorAction SilentlyContinue | Where-Object { $_.Directory.Name -eq "x64" } | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $makeAppx -or -not $signTool) { throw "Cannot locate Windows SDK makeappx.exe / signtool.exe!" }
Write-Host "Using MakeAppx: $($makeAppx.FullName)"
Write-Host "Using SignTool: $($signTool.FullName)"

# 3. Compile QuickConvertShellExt.dll with /MT (static CRT -> works on bare Windows without VC++ Redist!)
$dllOut = Join-Path $OutDir "QuickConvertShellExt.dll"
$objOut = Join-Path $OutDir "dllmain.obj"

$buildBat = Join-Path $OutDir "compile_dll.bat"
@"
@echo off
call "$vcVars" >nul
cl.exe /nologo /O2 /MT /EHsc /DUNICODE /D_UNICODE /LD "dllmain.cpp" /Fo"out\dllmain.obj" /Fe"out\QuickConvertShellExt.dll" /link /DEF:"exports.def" /NOLOGO ole32.lib shlwapi.lib advapi32.lib shell32.lib
"@ | Set-Content -Path $buildBat -Encoding ASCII

Push-Location $ShellExtDir
try {
    & cmd.exe /c "out\compile_dll.bat"
} finally {
    Pop-Location
}
if ($LASTEXITCODE -ne 0 -or !(Test-Path $dllOut)) {
    throw "Failed to compile QuickConvertShellExt.dll"
}
Write-Host "Compiled: $dllOut ($(([math]::Round((Get-Item $dllOut).Length/1KB, 1))) KB)"

# 4. Generate or reuse self-signed code signing certificate (kept in .build_cache; ONLY public .cer is shipped!)
$pfxPath = Join-Path $CertCache "QuickConvertLocalCert.pfx"
$cerOut  = Join-Path $OutDir "QuickConvertCert.cer"
$pwdPlain = "QuickConvertLocalBuild2026!"
$pwdSec   = ConvertTo-SecureString -String $pwdPlain -Force -AsPlainText

if (!(Test-Path $pfxPath)) {
    Write-Host "Creating self-signed code signing certificate..."
    $cert = New-SelfSignedCertificate `
        -Type Custom `
        -Subject "CN=QuickConvertLocalCert" `
        -KeyUsage DigitalSignature `
        -FriendlyName "QuickConvert Local Context Menu Certificate" `
        -CertStoreLocation "Cert:\CurrentUser\My" `
        -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}") `
        -NotAfter (Get-Date).AddYears(10)
    Export-PfxCertificate -Cert $cert -FilePath $pfxPath -Password $pwdSec | Out-Null
    Export-Certificate -Cert $cert -FilePath $cerOut | Out-Null
    # Clean temporary cert from CurrentUser\My store
    Remove-Item "Cert:\CurrentUser\My\$($cert.Thumbprint)" -Force -ErrorAction SilentlyContinue
} else {
    $certObj = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($pfxPath, $pwdPlain)
    [System.IO.File]::WriteAllBytes($cerOut, $certObj.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Cert))
}

# 5. Stage & pack Sparse MSIX
Remove-Item "$MsixStage\*" -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force (Join-Path $MsixStage "Assets") | Out-Null
Copy-Item (Join-Path $ShellExtDir "AppxManifest.xml") (Join-Path $MsixStage "AppxManifest.xml") -Force
Copy-Item (Join-Path $ProjectRoot "assets\msix\*.png") (Join-Path $MsixStage "Assets\") -Force

$msixOut = Join-Path $OutDir "QuickConvertShellExt.msix"
& $makeAppx.FullName pack /d $MsixStage /p $msixOut /nv /o
if ($LASTEXITCODE -ne 0 -or !(Test-Path $msixOut)) {
    throw "makeappx pack failed!"
}

# 6. Sign both DLL and Sparse MSIX
& $signTool.FullName sign /fd SHA256 /f $pfxPath /p $pwdPlain $dllOut
if ($LASTEXITCODE -ne 0) { throw "signtool failed on DLL!" }

& $signTool.FullName sign /fd SHA256 /f $pfxPath /p $pwdPlain $msixOut
if ($LASTEXITCODE -ne 0) { throw "signtool failed on MSIX!" }

# Clean temp compile files
Remove-Item $objOut, $buildBat, (Join-Path $OutDir "*.exp"), (Join-Path $OutDir "*.lib") -Force -ErrorAction SilentlyContinue
Remove-Item $MsixStage -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "SUCCESS! Native Win11 Shell Extension ready:"
Get-ChildItem $OutDir | Select-Object Name, @{N='KB';E={[math]::Round($_.Length/1KB,1)}}
