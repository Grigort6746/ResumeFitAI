$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Install Python 3.11+: https://python.org/downloads/' }
python scripts/manage.py install
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
