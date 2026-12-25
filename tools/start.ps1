# One-click start used by DentaVerse.bat.
# Installs everything on the first run, rebuilds the interface when its source changed,
# clears workers left behind by a closed window, opens the browser once the server answers,
# then runs the server in this window until it is closed or Ctrl+C is pressed.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$url = 'http://127.0.0.1:8000'

if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host 'DentaVerse is already running. Opening it in the browser...'
    Start-Process $url
    exit 0
}

$python = Join-Path $root '.venv\Scripts\python.exe'
$models = @('pose_landmarker_lite.task', 'hand_landmarker.task', 'blaze_face_short_range.tflite',
    'face_detection_yunet_2023mar.onnx', 'face_recognition_sface_2021dec.onnx', 'face_landmarker.task', 'yolov8n.pt') |
    ForEach-Object { Join-Path $root "models\$_" }
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath (Join-Path $root '.venv\dentaverse-ready')) -or ($models | Where-Object { -not (Test-Path -LiteralPath $_) })) {
    Write-Host 'First run: installing DentaVerse and its camera models. This takes a few minutes...'
    & (Join-Path $PSScriptRoot 'setup.ps1') -WithVision
}

$dist = Join-Path $root 'frontend\dist\index.html'
$stale = -not (Test-Path -LiteralPath $dist)
if (-not $stale) {
    $built = (Get-Item -LiteralPath $dist).LastWriteTime
    $sources = @('frontend\src', 'frontend\public', 'frontend\index.html', 'frontend\package.json', 'frontend\vite.config.js')
    $stale = [bool](Get-ChildItem -Path $sources -Recurse -File -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -gt $built } | Select-Object -First 1)
}
if ($stale) {
    Write-Host 'Building the interface...'
    $previousSystemCa = $env:NODE_USE_SYSTEM_CA
    $env:NODE_USE_SYSTEM_CA = '1'
    try {
        if (-not (Test-Path -LiteralPath 'frontend\node_modules')) {
            npm.cmd --prefix frontend ci --no-audit --no-fund
            if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
        }
        npm.cmd --prefix frontend run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
    } finally { $env:NODE_USE_SYSTEM_CA = $previousSystemCa }
}

# A window closed with the X button leaves the camera and Bluetooth workers running; stop them.
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -match '-m backend\.workers\.(vision|bluetooth)' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

$opener = "for (`$i = 0; `$i -lt 120; `$i++) { try { Invoke-WebRequest '$url/' -UseBasicParsing -TimeoutSec 2 | Out-Null; Start-Process '$url'; break } catch { Start-Sleep -Seconds 1 } }"
Start-Process powershell -WindowStyle Hidden -ArgumentList @('-NoProfile', '-Command', $opener)

if ($env:DENTAVERSE_PHONE_GATE -eq '0') { Write-Host 'Phone sign-in is OFF for this run.' }
$envFile = Join-Path $root '.env'
if (-not (Test-Path -LiteralPath $envFile)) { Copy-Item -LiteralPath (Join-Path $root '.env.example') -Destination $envFile }
if (-not $env:GEMINI_API_KEY -and -not (Select-String -LiteralPath $envFile -Pattern '^\s*GEMINI_API_KEY\s*=\s*\S' -Quiet)) {
    Write-Host 'Voice assistant is OFF: put your free Google AI Studio key in the .env file to turn it on.'
}
Write-Host 'The browser opens by itself. Keep this window open; close it or press Ctrl+C to stop DentaVerse.'
& (Join-Path $PSScriptRoot 'run.ps1')
