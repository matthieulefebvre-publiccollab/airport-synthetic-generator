# run_live.ps1 - replay directly to a Fabric Eventstream custom endpoint.
# Usage:  ./run_live.ps1            (time-compressed replay)
#         ./run_live.ps1 -NoWait    (emit as fast as possible)

param(
    [switch]$NoWait,
    [int]$Flights,
    [int]$Bags,
    [int]$Seed
)

. "$PSScriptRoot/configuration.ps1"
Import-LocalConfiguration
Assert-EnvironmentVariables @(
    "BHS_KAFKA_BOOTSTRAP",
    "BHS_KAFKA_TOPIC",
    "BHS_KAFKA_SASL_PASSWORD"
)

$env:BHS_DRY_RUN                 = "false"   # <-- LIVE: actually send to Eventstream
$env:BHS_ANCHOR_NOW              = "true"    # <-- stamp the bank at 'now' so the dashboard time picker covers it
if ($PSBoundParameters.ContainsKey('Seed')) { $env:BHS_SEED = "$Seed" }
$env:BHS_KAFKA_SECURITY_PROTOCOL = "SASL_SSL"
$env:BHS_KAFKA_SASL_MECHANISM    = "PLAIN"
$env:BHS_KAFKA_SASL_USERNAME     = '$ConnectionString'

Write-Host "Producing LIVE to $($env:BHS_KAFKA_BOOTSTRAP) topic '$($env:BHS_KAFKA_TOPIC)'" -ForegroundColor Green

# Build optional CLI args for volume overrides.
$args = @()
if ($NoWait) { $args += "--no-wait" }
if ($PSBoundParameters.ContainsKey('Flights')) { $args += @("--flights", "$Flights") }
if ($PSBoundParameters.ContainsKey('Bags'))    { $args += @("--bags", "$Bags") }

python -m src.replay @args
