# run_bridge_nas.ps1 - forward Solace (raw FIXM XML) -> Fabric Eventstream.
# Wraps each nas/flights XML message in a JSON envelope so Eventstream can
# deserialize it (Eventstream has NO raw-XML format). Keep this running in its
# OWN terminal for the whole demo. Configure endpoints in config.local.ps1.

. "$PSScriptRoot/configuration.ps1"
Import-LocalConfiguration
Assert-EnvironmentVariables @(
	"NAS_SOLACE_HOST",
	"NAS_SOLACE_USERNAME",
	"NAS_SOLACE_PASSWORD",
	"NAS_KAFKA_BOOTSTRAP",
	"NAS_KAFKA_TOPIC",
	"NAS_KAFKA_SASL_PASSWORD"
)

# --- Solace source (must match run_solace_nas.ps1) ------------------------ #
if (-not $env:NAS_SOLACE_PORT)       { $env:NAS_SOLACE_PORT = "8883" }
if (-not $env:NAS_SOLACE_TLS)        { $env:NAS_SOLACE_TLS = "true" }
if (-not $env:NAS_SOLACE_TOPIC_ROOT) { $env:NAS_SOLACE_TOPIC_ROOT = "nas/flights" }
if (-not $env:NAS_SOLACE_CLIENT_ID)  { $env:NAS_SOLACE_CLIENT_ID = "nas-bridge" }

# --- Eventstream sink (paste the NAS Eventstream custom-endpoint values) --- #
# Fabric: your NAS Eventstream > Add source > "Custom endpoint" > Keys > Kafka tab.
# IMPORTANT: in that Eventstream source, set the data format to JSON.
$env:NAS_DRY_RUN                 = "false"
$env:NAS_KAFKA_SECURITY_PROTOCOL = "SASL_SSL"
$env:NAS_KAFKA_SASL_MECHANISM    = "PLAIN"
$env:NAS_KAFKA_SASL_USERNAME     = '$ConnectionString'

Write-Host "Bridging Solace '$($env:NAS_SOLACE_TOPIC_ROOT)/#' (XML) -> Eventstream topic '$($env:NAS_KAFKA_TOPIC)' (JSON)" -ForegroundColor Green
python .\solace_bridge_nas.py
