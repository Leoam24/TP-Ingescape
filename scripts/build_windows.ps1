param(
    [string]$IngescapeDir = "C:\Program Files\Ingescape\library",
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrEmpty($OutDir)) {
    $OutDir = Join-Path $Root "LexiSiege-win64"
}

$Csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$FxDir = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319"
$NetStandard = Join-Path $FxDir "netstandard.dll"
$SysSpeech = Get-ChildItem "C:\Windows\Microsoft.NET\assembly\GAC_MSIL\System.Speech" -Recurse -Filter "System.Speech.dll" |
    Select-Object -First 1 -ExpandProperty FullName

$IgsCSharp = Join-Path $IngescapeDir "lib\IngescapeCSharp.dll"
$IgsDll = Join-Path $IngescapeDir "lib\ingescape.dll"
$BinDir = Join-Path $IngescapeDir "bin"

foreach ($req in @($Csc, $NetStandard, $SysSpeech, $IgsCSharp, $IgsDll)) {
    if (-not (Test-Path $req)) {
        throw "Fichier requis introuvable : $req"
    }
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$SrcFiles = Get-ChildItem (Join-Path $Root "windows\src") -Filter "*.cs" | ForEach-Object { $_.FullName }
$ExePath = Join-Path $OutDir "LexiSiege.exe"

Write-Host "[Build] Compilation de LexiSiege.exe..." -ForegroundColor Cyan
& $Csc /nologo /optimize+ /platform:x64 /target:winexe `
    "/reference:$NetStandard" `
    "/reference:$IgsCSharp" `
    "/reference:$SysSpeech" `
    "/reference:System.Windows.Forms.dll" `
    "/reference:System.Drawing.dll" `
    "/reference:System.Web.Extensions.dll" `
    "/out:$ExePath" `
    $SrcFiles

if ($LASTEXITCODE -ne 0) {
    throw "Échec de compilation csc.exe (code $LASTEXITCODE)"
}

Copy-Item $IgsCSharp $OutDir -Force
Copy-Item $IgsDll $OutDir -Force
Get-ChildItem $BinDir -Filter "*.dll" | ForEach-Object {
    Copy-Item $_.FullName $OutDir -Force
}

$SizeMb = [Math]::Round(((Get-ChildItem $OutDir -File | Measure-Object -Property Length -Sum).Sum / 1MB), 2)
Write-Host "[Build] Succès : $ExePath (bundle total : $SizeMb Mo)" -ForegroundColor Green
