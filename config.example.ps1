# Copy this file to config.local.ps1 and replace the placeholders.
# config.local.ps1 is ignored by Git. Never commit connection strings or passwords.

# Shared Solace connection used by the BHS publisher and bridge.
$env:BHS_SOLACE_HOST = "<solace-mqtt-host>"
$env:BHS_SOLACE_PORT = "8883"
$env:BHS_SOLACE_TLS = "true"
$env:BHS_SOLACE_USERNAME = "<solace-client-username>"
$env:BHS_SOLACE_PASSWORD = "<solace-client-password>"

# BHS Fabric Eventstream custom endpoint.
$env:BHS_KAFKA_BOOTSTRAP = "<eventstream-namespace>.servicebus.windows.net:9093"
$env:BHS_KAFKA_TOPIC = "<eventstream-eventhub-name>"
$env:BHS_KAFKA_SASL_PASSWORD = "<eventstream-connection-string>"

# NAS can use a separate Solace service and Eventstream endpoint.
$env:NAS_SOLACE_HOST = "<solace-mqtt-host>"
$env:NAS_SOLACE_PORT = "8883"
$env:NAS_SOLACE_TLS = "true"
$env:NAS_SOLACE_USERNAME = "<solace-client-username>"
$env:NAS_SOLACE_PASSWORD = "<solace-client-password>"

$env:NAS_KAFKA_BOOTSTRAP = "<nas-eventstream-namespace>.servicebus.windows.net:9093"
$env:NAS_KAFKA_TOPIC = "<nas-eventstream-eventhub-name>"
$env:NAS_KAFKA_SASL_PASSWORD = "<nas-eventstream-connection-string>"