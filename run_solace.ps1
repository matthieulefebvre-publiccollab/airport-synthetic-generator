# run_solace.ps1 - publish ONE departure bank to Solace PubSub+ (MQTT).
# Mirrors run_live.ps1 but the sink is Solace instead of Eventstream.
# Usage:  ./run_solace.ps1            (time-compressed replay)
#         ./run_solace.ps1 -NoWait    (emit as fast as possible)

param(
    [switch]$NoWait,
    [int]$Flights,
    [int]$Bags,
    [int]$Seed
)

. "$PSScriptRoot/configuration.ps1"
Import-LocalConfiguration
Assert-EnvironmentVariables @(
    "BHS_SOLACE_HOST",
    "BHS_SOLACE_USERNAME",
    "BHS_SOLACE_PASSWORD"
)

# --- Solace PubSub+ Cloud connection -------------------------------------- #
# Get these from: Solace Cloud > your service > "Connect" tab > MQTT section.
if (-not $env:BHS_SOLACE_PORT)       { $env:BHS_SOLACE_PORT = "8883" }
if (-not $env:BHS_SOLACE_TLS)        { $env:BHS_SOLACE_TLS = "true" }
if (-not $env:BHS_SOLACE_TOPIC_ROOT) { $env:BHS_SOLACE_TOPIC_ROOT = "bhs/events" }
if (-not $env:BHS_SOLACE_CLIENT_ID)  { $env:BHS_SOLACE_CLIENT_ID = "bhs-publisher" }

# --- replay knobs (same semantics as run_live) ---------------------------- #
$env:BHS_ANCHOR_NOW = "true"
if ($NoWait) { $env:BHS_NO_WAIT = "true" } else { $env:BHS_NO_WAIT = "false" }
if ($PSBoundParameters.ContainsKey('Seed'))    { $env:BHS_SEED        = "$Seed" }
if ($PSBoundParameters.ContainsKey('Bags'))    { $env:BHS_APPROX_BAGS = "$Bags" }
if ($PSBoundParameters.ContainsKey('Flights')) { $env:BHS_NUM_FLIGHTS = "$Flights" }

Write-Host "Publishing bank to Solace $($env:BHS_SOLACE_HOST) root '$($env:BHS_SOLACE_TOPIC_ROOT)'" -ForegroundColor Green
python .\solace_publish.py
