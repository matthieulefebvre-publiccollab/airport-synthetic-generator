# demo_stream.ps1 - stream banks to Eventstream continuously for a demo window.
# Loops run_live.ps1 back-to-back until -Minutes elapses. Each bank is a fresh
# seed anchored to 'now', so the dashboard keeps moving and the Chute 13 incident
# recurs. Stop early with Ctrl+C.
#
# Examples:
#   ./demo_stream.ps1                       # 60 min, 10 flights / 600 bags
#   ./demo_stream.ps1 -Minutes 30
#   ./demo_stream.ps1 -TimeCompression 8 -PauseSeconds 10   # slower banks, spaced out
param(
    [int]$Minutes = 60,
    [int]$Flights = 10,
    [int]$Bags = 600,
    [int]$SeedStart = 1000,
    [double]$TimeCompression = 15,   # sim-seconds per wall-second; lower = each bank flows longer
    [double]$PauseSeconds = 0        # gap between banks (0 = continuous)
)

# Let each bank pace itself in wall-clock (run_live does not set this).
$env:BHS_TIME_COMPRESSION = "$TimeCompression"

$deadline = (Get-Date).AddMinutes($Minutes)
$seed = $SeedStart
$bank = 0

Write-Host "Streaming banks until $deadline  (compression=$TimeCompression, flights=$Flights, bags=$Bags)" -ForegroundColor Cyan

while ((Get-Date) -lt $deadline) {
    $bank++
    Write-Host "`n=== Bank #$bank  seed=$seed  ($(Get-Date -Format HH:mm:ss)) ===" -ForegroundColor Yellow
    ./run_live.ps1 -Flights $Flights -Bags $Bags -Seed $seed
    $seed++
    if ($PauseSeconds -gt 0 -and (Get-Date) -lt $deadline) {
        Start-Sleep -Seconds $PauseSeconds
    }
}

Write-Host "`nDemo window complete: streamed $bank banks over $Minutes min." -ForegroundColor Green
