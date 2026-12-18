# Build dist\PromptDecorators\PromptDecorators.exe and zip it as dist\PromptDecorators-Windows-x64.zip
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

uv sync --locked --group dev
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
uv run pyinstaller --noconfirm --clean --distpath dist --workpath build packaging/PromptDecorators-windows.spec
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$zip = "dist\PromptDecorators-Windows-x64.zip"
Compress-Archive -Path dist\PromptDecorators\* -DestinationPath $zip -Force
Write-Output "Built $zip"
