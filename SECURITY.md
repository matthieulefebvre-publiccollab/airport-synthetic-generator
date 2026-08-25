# Security Policy

## Credentials

Never commit service passwords, access keys, connection strings, tokens, or a
populated `config.local.ps1`. Use `config.example.ps1` as the template and keep
real values only in the ignored local file or a process-level secret store.

If a credential is exposed, revoke or rotate it at the provider immediately.
Deleting the value from the current source is not sufficient once it has been
committed, copied, logged, or shared.

For this project, rotate credentials in the corresponding service consoles:

- Solace PubSub+ Cloud: replace the MQTT client password.
- Microsoft Fabric Eventstream: regenerate the custom endpoint access key and
  replace its connection string locally.

## Reporting

Report suspected vulnerabilities privately to the repository owner. Do not
open a public issue containing credentials, customer data, or exploit details.