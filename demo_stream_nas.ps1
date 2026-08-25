# demo_stream_nas.ps1 - stream synthetic NAS/FIXM flight messages to Solace
# PubSub+ continuously for a demo. Parallel to demo_stream_solace.ps1, but each
# batch is a fresh set of flight messages published to 'nas/flights/...'.
# Stop early with Ctrl+C.
#
# Examples:
#   ./demo_stream_nas.ps1                          # 60 min, 25 flights / batch
#   ./demo_stream_nas.ps1 -Minutes 30
#   ./demo_stream_nas.ps1 -Flights 40 -TimeCompression 8 -PauseSeconds 10
param(
    [int]$Minutes = 60,
    [int]$Flights = 25,
    [int]$SeedStart = 2000,
    [double]$TimeCompression = 15,   # sim-seconds per wall-second; lower = each batch flows longer
    [double]$PauseSeconds = 0        # gap between batches (0 = continuous)
)

$deadline = (Get-Date).AddMinutes($Minutes)
$seed = $SeedStart
$batch = 0

Write-Host "Streaming NAS flight batches to SOLACE until $deadline  (compression=$TimeCompression, flights=$Flights)" -ForegroundColor Cyan

while ((Get-Date) -lt $deadline) {
    $batch++
    Write-Host "`n=== Batch #$batch  seed=$seed  ($(Get-Date -Format HH:mm:ss)) ===" -ForegroundColor Yellow
    ./run_solace_nas.ps1 -Flights $Flights -Seed $seed -TimeCompression $TimeCompression
    $seed++
    if ($PauseSeconds -gt 0 -and (Get-Date) -lt $deadline) {
        Start-Sleep -Seconds $PauseSeconds
    }
}

Write-Host "`nDemo window complete: published $batch NAS batches to Solace over $Minutes min." -ForegroundColor Green
