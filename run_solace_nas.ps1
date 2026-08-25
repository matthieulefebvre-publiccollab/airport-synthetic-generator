# run_solace_nas.ps1 - publish ONE batch of synthetic NAS/FIXM flight messages
# to Solace PubSub+ (MQTT), on a SEPARATE topic root from the BHS baggage feed.
# Parallel to run_solace.ps1.
# Usage:  ./run_solace_nas.ps1                 (time-compressed replay)
#         ./run_solace_nas.ps1 -NoWait         (emit as fast as possible)
#         ./run_solace_nas.ps1 -Flights 50 -Seed 42

param(
    [switch]$NoWait,
    [int]$Flights,
    [int]$Seed,
    [double]$TimeCompression
)

. "$PSScriptRoot/configuration.ps1"
Import-LocalConfiguration
Assert-EnvironmentVariables @(
    "NAS_SOLACE_HOST",
    "NAS_SOLACE_USERNAME",
    "NAS_SOLACE_PASSWORD"
)

# --- Solace PubSub+ Cloud connection -------------------------------------- #
# Same service as run_solace.ps1 (reuse your MQTT "Connect" tab values), but a
# DIFFERENT topic root so a queue can subscribe to 'nas/flights/>' only.
if (-not $env:NAS_SOLACE_PORT)       { $env:NAS_SOLACE_PORT = "8883" }
if (-not $env:NAS_SOLACE_TLS)        { $env:NAS_SOLACE_TLS = "true" }
if (-not $env:NAS_SOLACE_TOPIC_ROOT) { $env:NAS_SOLACE_TOPIC_ROOT = "nas/flights" }
if (-not $env:NAS_SOLACE_CLIENT_ID)  { $env:NAS_SOLACE_CLIENT_ID = "nas-publisher" }

# --- generation / replay knobs -------------------------------------------- #
if ($NoWait) { $env:NAS_NO_WAIT = "true" } else { $env:NAS_NO_WAIT = "false" }
if ($PSBoundParameters.ContainsKey('Seed'))            { $env:NAS_SEED             = "$Seed" }
if ($PSBoundParameters.ContainsKey('Flights'))         { $env:NAS_NUM_FLIGHTS      = "$Flights" }
if ($PSBoundParameters.ContainsKey('TimeCompression')) { $env:NAS_TIME_COMPRESSION = "$TimeCompression" }

Write-Host "Publishing NAS flight messages to Solace $($env:NAS_SOLACE_HOST) root '$($env:NAS_SOLACE_TOPIC_ROOT)'" -ForegroundColor Green
python .\solace_publish_nas.py
