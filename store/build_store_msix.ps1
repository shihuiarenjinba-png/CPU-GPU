param(
    [Parameter(Mandatory = $true)][string]$Version,
    [string]$Python = "python",
    [string]$CertificateThumbprint = "",
    [string]$OutputDirectory = ""
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Out = if ($OutputDirectory) { [System.IO.Path]::GetFullPath($OutputDirectory) } else { Join-Path $PSScriptRoot "release_out" }
$Assets = Join-Path $Out "assets"
$Layout = Join-Path $Out "layout"
$Unpacked = Join-Path $Out "unpacked"
$Dist = Join-Path $Out "dist"
$Temp = Join-Path $Out "temp"
$Config = Join-Path $PSScriptRoot "store_identity.json"
$Builder = Join-Path $PSScriptRoot "build_store_package.py"
$Exe = Join-Path $Dist "CPU_GPU_Monitor.exe"
$Msix = Join-Path $Out "CPU-GPU_$($Version)_x64.msix"

foreach ($Path in @($Assets, $Layout, $Unpacked, $Dist, $Temp)) {
    if (Test-Path $Path) { throw "Refusing to overwrite existing output: $Path" }
    New-Item -ItemType Directory -Path $Path | Out-Null
}

& $Python $Builder assets --config $Config --out $Assets
& $Python -c "import os,sys,tempfile,unittest; os.chdir(r'$Repo'); sys.path.insert(0,r'$Repo'); tempfile.tempdir=r'$Temp'; r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover(r'$Repo\tests')); raise SystemExit(not r.wasSuccessful())"
if ($LASTEXITCODE -ne 0) { throw "Unit tests failed" }

& $Python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --distpath $Dist --workpath (Join-Path $Out "pyinstaller") `
    --specpath $Out --icon (Join-Path $Assets "AppIcon.ico") `
    --hidden-import winotify `
    --name "CPU_GPU_Monitor" (Join-Path $Repo "app.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

& $Python $Builder stage --config $Config --version $Version --exe $Exe `
    --layout $Layout --provenance (Join-Path $Out "provenance.json")

$MakeAppx = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin" -Filter MakeAppx.exe -Recurse |
    Where-Object FullName -Match "\\x64\\" | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $MakeAppx) { throw "x64 MakeAppx.exe is unavailable" }
& $MakeAppx.FullName pack /o /d $Layout /p $Msix
if ($LASTEXITCODE -ne 0) { throw "MakeAppx pack failed" }

if ($CertificateThumbprint) {
    $Certificate = Get-ChildItem "Cert:\CurrentUser\My\$CertificateThumbprint" -ErrorAction Stop
    $Identity = Get-Content $Config -Raw | ConvertFrom-Json
    if ($Certificate.Subject -ne $Identity.publisher) { throw "Certificate subject does not match manifest Publisher" }
    if (-not $Certificate.HasPrivateKey) { throw "Selected certificate has no private key" }
    $SignTool = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin" -Filter SignTool.exe -Recurse |
        Where-Object FullName -Match "\\x64\\" | Sort-Object FullName -Descending | Select-Object -First 1
    & $SignTool.FullName sign /fd SHA256 /sha1 $CertificateThumbprint $Msix
    if ($LASTEXITCODE -ne 0) { throw "SignTool failed" }
}

& $MakeAppx.FullName unpack /o /p $Msix /d $Unpacked
if ($LASTEXITCODE -ne 0) { throw "MakeAppx unpack failed" }
& $Python $Builder verify --config $Config --version $Version --source-exe $Exe `
    --unpacked $Unpacked --package $Msix --report (Join-Path $Out "verification.json")
if ($LASTEXITCODE -ne 0) { throw "Store package verification failed" }

$SignTool = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin" -Filter SignTool.exe -Recurse |
    Where-Object FullName -Match "\\x64\\" | Sort-Object FullName -Descending | Select-Object -First 1
if ($CertificateThumbprint) {
    & $SignTool.FullName verify /pa /v $Msix 2>&1 | Set-Content (Join-Path $Out "signature_status.txt")
} else {
    "UNSIGNED_STORE_UPLOAD_CANDIDATE - Microsoft Store signs after certification." |
        Set-Content (Join-Path $Out "signature_status.txt")
}
Write-Host "Built and verified: $Msix"
