# Jarvis Windows Demo launcher
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $root

if (-not (Test-Path "$root\.venv311\Scripts\python.exe")) {
    Write-Host "Δεν βρέθηκε venv στο .venv311\" -ForegroundColor Red
    Write-Host "Τρέξε πρώτα:" -ForegroundColor Yellow
    Write-Host "  python -m venv .venv311"
    Write-Host "  .\.venv311\Scripts\Activate.ps1"
    Write-Host "  pip install -r requirements_windows_demo.txt"
    Write-Host "  pip install llama-cpp-python==0.3.22 --force-reinstall --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu"
    exit 1
}

# Fast parallel downloads via hf_transfer (Rust-based, ~10x faster than default)
$env:HF_HUB_ENABLE_HF_TRANSFER = "1"
$env:HF_HUB_DOWNLOAD_TIMEOUT = "120"

# HuggingFace token: read from .hf_token file (gitignored) or prompt once.
# Note: PowerShell 5.1's `Set-Content -Encoding utf8` writes a UTF-8 BOM, which
# silently corrupts the token. We use [System.IO.File] APIs for raw UTF-8.
$tokenFile = Join-Path $root ".hf_token"
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)

if (Test-Path $tokenFile) {
    $raw = [System.IO.File]::ReadAllText($tokenFile, $utf8NoBom)
    # Strip leading BOM character (U+FEFF) if a previous run wrote one
    $env:HF_TOKEN = $raw.TrimStart([char]0xFEFF).Trim()
    Write-Host "HF token loaded from .hf_token" -ForegroundColor DarkGray
} else {
    Write-Host ""
    Write-Host "Δεν βρέθηκε HF token. Δημιούργησε ένα read token εδώ:" -ForegroundColor Yellow
    Write-Host "  https://huggingface.co/settings/tokens" -ForegroundColor Cyan
    Write-Host "(πάτα Enter για να συνεχίσεις χωρίς token — slower downloads)" -ForegroundColor Yellow
    $tok = (Read-Host "Paste token (ή Enter για skip)").Trim()
    if ($tok) {
        [System.IO.File]::WriteAllText($tokenFile, $tok, $utf8NoBom)
        $env:HF_TOKEN = $tok
        Write-Host "Token αποθηκεύτηκε στο .hf_token (gitignored)" -ForegroundColor Green
    }
}

& "$root\.venv311\Scripts\Activate.ps1"
python "$root\chatbot_windows_demo.py"
