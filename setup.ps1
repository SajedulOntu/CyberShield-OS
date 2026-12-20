$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Python virtual environment creation failed." }
}
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
Write-Host "Python dependencies ready. Next, verify GCC and strace in Ubuntu-22.04."
wsl.exe -d Ubuntu-22.04 --exec bash -lc 'command -v gcc; command -v strace'
Write-Host "Run: .\.venv\Scripts\python.exe -m app.main"
