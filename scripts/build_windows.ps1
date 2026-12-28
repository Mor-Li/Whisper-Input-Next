# Run from a Windows x64 checkout with uv installed.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
uv sync --locked
if ($LASTEXITCODE) { exit $LASTEXITCODE }
uv pip install --python .venv\Scripts\python.exe pyinstaller==6.22.3
if ($LASTEXITCODE) { exit $LASTEXITCODE }

# Build into a fresh directory so a previous user's .env/archive is never bundled.
$out = Join-Path "dist" ("windows-" + [guid]::NewGuid())
.venv\Scripts\python.exe -m PyInstaller --onedir --name Whisper-Input-Next `
    --distpath $out --specpath build --add-data "../assets/icons;assets/icons" `
    --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 `
    --collect-data opencc main.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$app = Join-Path $out "Whisper-Input-Next"
Copy-Item start.cmd,env.example,LICENSE,docs/WINDOWS.md -Destination $app
Compress-Archive -Path $app -DestinationPath "$out\Whisper-Input-Next-win-x64.zip"
Write-Output $out
