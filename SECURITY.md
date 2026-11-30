# Security Policy

## Supported versions

Only the latest release receives security fixes. The app updates itself (or you can
download the newest installer from the
[latest release](https://github.com/lkotlarenko/esquematizador/releases/latest)).

| Version | Supported |
|---|---|
| Latest release | ✅ |
| Older releases | ❌ (please update) |

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

Report privately through GitHub's private vulnerability reporting:
<https://github.com/lkotlarenko/esquematizador/security/advisories/new>

Include, if you can:

- what you found and why it matters;
- steps to reproduce (a minimal example helps a lot);
- the app version (Configurações → Atualizações) and your operating system.

You can expect an acknowledgement within 7 days. Once a fix is ready, a new release
is published and the report is credited (unless you prefer to stay anonymous).

## Scope notes

- API keys are stored only on the user's computer, in the user-data folder, and are
  never sent anywhere except to the service they belong to (YouTube or Groq).
- Release artifacts are built exclusively by GitHub Actions from the tagged source.
  Each release includes `SHA256SUMS.txt`, and the in-app updater refuses any download
  that does not match it.
