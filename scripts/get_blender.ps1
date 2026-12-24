# Finds the newest patch of a Blender series and downloads the Windows x64 zip.
#   -ResolveOnly : only report the version (used as the cache key)
param(
    [string]$Series = "5.3",
    [string]$CacheDir = ".cache/blender",
    [string]$Version = "",
    [switch]$ResolveOnly
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$base = "https://download.blender.org/release/Blender$Series"

function Write-Output-Var($name, $value) {
    Write-Host "$name=$value"
    if ($env:GITHUB_OUTPUT) { "$name=$value" | Out-File -FilePath $env:GITHUB_OUTPUT -Append -Encoding utf8 }
}

if (-not $Version) {
    $index = (Invoke-WebRequest -Uri "$base/" -UseBasicParsing).Content
    $pattern = "blender-($([regex]::Escape($Series))\.\d+)-windows-x64\.zip"
    $found = [regex]::Matches($index, $pattern) | ForEach-Object { [version]$_.Groups[1].Value }
    if (-not $found) { throw "No Windows x64 zip found at $base/" }
    $Version = ($found | Sort-Object -Descending | Select-Object -First 1).ToString()
}
Write-Output-Var "version" $Version
if ($ResolveOnly) { exit 0 }

$name = "blender-$Version-windows-x64"
$exe = Join-Path $CacheDir "$name/blender.exe"
if (-not (Test-Path $exe)) {
    New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null
    $zip = Join-Path $CacheDir "$name.zip"
    & curl.exe -fL --retry 3 -o $zip "$base/$name.zip"
    if ($LASTEXITCODE -ne 0) { throw "Download failed" }

    $sumsFile = Join-Path $CacheDir "blender-$Version.sha256"
    & curl.exe -fsSL --retry 3 -o $sumsFile "$base/blender-$Version.sha256"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "::warning::No checksum published for Blender $Version"
    } else {
        $line = Get-Content $sumsFile | Where-Object { $_ -match "\s$([regex]::Escape("$name.zip"))$" }
        if (-not $line) { throw "Checksum file has no entry for $name.zip" }
        $expected = ($line -split "\s+")[0]
        $actual = (Get-FileHash $zip -Algorithm SHA256).Hash
        if ($actual -ne $expected) { throw "SHA256 mismatch for $name.zip" }
        Write-Host "SHA256 verified"
    }
    & tar.exe -xf $zip -C $CacheDir
    if ($LASTEXITCODE -ne 0) { throw "Extraction failed" }
    Remove-Item $zip
}
Write-Output-Var "exe" (Resolve-Path $exe).Path
