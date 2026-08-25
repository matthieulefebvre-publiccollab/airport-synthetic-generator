# run_bridge.ps1 - forward Solace PubSub+ -> Fabric Eventstream (custom endpoint).
# Keep this running in its OWN terminal for the whole demo. It subscribes to
# Solace 'bhs/events/#' and produces every record to the Eventstream below.
# Configure the endpoints in config.local.ps1.

. "$PSScriptRoot/configuration.ps1"
Import-LocalConfiguration
Assert-EnvironmentVariables @(
	"BHS_SOLACE_HOST",
	"BHS_SOLACE_USERNAME",
	"BHS_SOLACE_PASSWORD",
	"BHS_KAFKA_BOOTSTRAP",
	"BHS_KAFKA_TOPIC",
	"BHS_KAFKA_SASL_PASSWORD"
)

# --- Solace source (must match run_solace.ps1) ---------------------------- #
if (-not $env:BHS_SOLACE_PORT)       { $env:BHS_SOLACE_PORT = "8883" }
if (-not $env:BHS_SOLACE_TLS)        { $env:BHS_SOLACE_TLS = "true" }
if (-not $env:BHS_SOLACE_TOPIC_ROOT) { $env:BHS_SOLACE_TOPIC_ROOT = "bhs/events" }
if (-not $env:BHS_SOLACE_CLIENT_ID)  { $env:BHS_SOLACE_CLIENT_ID = "bhs-bridge" }

# --- Eventstream sink ------------------------------------------------------ #
# Fabric: new Eventstream > Add source > "Custom endpoint" > Keys > Kafka tab.
$env:BHS_DRY_RUN                 = "false"
$env:BHS_KAFKA_SECURITY_PROTOCOL = "SASL_SSL"
$env:BHS_KAFKA_SASL_MECHANISM    = "PLAIN"
$env:BHS_KAFKA_SASL_USERNAME     = '$ConnectionString'

Write-Host "Bridging Solace '$($env:BHS_SOLACE_TOPIC_ROOT)/#' -> Eventstream topic '$($env:BHS_KAFKA_TOPIC)'" -ForegroundColor Green
python .\solace_bridge.py
