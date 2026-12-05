# Builds the packaged app: a folder and a zip in %LOCALAPPDATA%\filetoolkit-build, outside OneDrive.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
$ErrorActionPreference = 'Stop'

$python = "$env:USERPROFILE\miniforge3\envs\filetoolkit\python.exe"
$here = $PSScriptRoot
$out = "$env:LOCALAPPDATA\filetoolkit-build"
$app = "$out\dist\File Toolkit"
$version = (Select-String -Path "$here\..\pyproject.toml" -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value

# The OCR languages to include: only these, even if more are installed
$languages = "$env:LOCALAPPDATA\filetoolkit\tessdata"
$staged = "$out\tessdata"
Remove-Item -Recurse -Force $staged -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $staged | Out-Null
foreach ($name in 'eng.traineddata', 'ita.traineddata', 'osd.traineddata', 'pdf.ttf') {
    if (-not (Test-Path "$languages\$name")) { throw "Missing $languages\$name. See OCR in README.md." }
    Copy-Item "$languages\$name" $staged
}
$env:TESSDATA = $staged

& $python -m PyInstaller --noconfirm --clean --log-level WARN `
    --distpath "$out\dist" --workpath "$out\work" "$here\filetoolkit.spec"
if ($LASTEXITCODE) { throw "PyInstaller failed." }

& $python "$here\licenses.py" "$app\licenses"
if ($LASTEXITCODE) { throw "Copying the licences failed." }
Copy-Item "$here\Read me.txt", "$here\Add desktop shortcut.bat" $app

$zip = "$out\FileToolkit-$version.zip"
Remove-Item -Force $zip -ErrorAction SilentlyContinue
Compress-Archive -Path $app -DestinationPath $zip
$size = (Get-ChildItem -Recurse $app | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("Built {0} ({1:N0} MB), zipped as {2} ({3:N0} MB)" -f $app, $size, $zip, ((Get-Item $zip).Length / 1MB))
