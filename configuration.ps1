function Import-LocalConfiguration {
    $localConfig = Join-Path $PSScriptRoot "config.local.ps1"
    if (Test-Path $localConfig) {
        . $localConfig
    }
}

function Assert-EnvironmentVariables {
    param(
        [Parameter(Mandatory)]
        [string[]]$Names
    )

    $missing = @(
        foreach ($name in $Names) {
            $value = [Environment]::GetEnvironmentVariable($name, "Process")
            if ([string]::IsNullOrWhiteSpace($value) -or $value -match '^<.+>$') {
                $name
            }
        }
    )

    if ($missing.Count -gt 0) {
        throw "Missing required configuration: $($missing -join ', '). Copy config.example.ps1 to config.local.ps1 and provide your own values."
    }
}