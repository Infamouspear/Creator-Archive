param([string]$VlcRuntime)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$bundle = @()
if ((Test-Path tools) -and (Get-ChildItem tools -File)) {
    $bundle += @('--add-data', 'tools;tools')
}
if ($VlcRuntime) {
    foreach ($name in @('libvlc.dll', 'libvlccore.dll', 'plugins', 'COPYING.txt')) {
        $source = (Resolve-Path -LiteralPath (Join-Path $VlcRuntime $name)).Path
        $destination = if ($name -eq 'plugins') { 'vlc-runtime/plugins' } else { 'vlc-runtime' }
        $bundle += @('--add-data', "$source;$destination")
    }
}
python -m PyInstaller --noconfirm --windowed --name CreatorArchive @bundle app.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
$compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
$iscc = if ($compiler) { $compiler.Source } else { Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe' }
& $iscc installer.iss
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup failed.' }
