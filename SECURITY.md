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

- API keys are stored only on the user's computer, in the user-data folder (on Windows encrypted
  for the user's account with DPAPI), and are never sent anywhere except to the service they
  belong to (YouTube or Groq). The weekly backup never includes them.
- **Copiar detalhes** (on some error windows) only puts text on the user's own clipboard; that
  text leaves out links (they can carry the connection's address), IP addresses, personal folders,
  e-mail addresses and anything shaped like a key (`errors.private_free`).
- Release artifacts are built exclusively by GitHub Actions from the tagged source.
  Each release includes `SHA256SUMS.txt`, and the in-app updater refuses any download
  that does not match it. Since 3.24, each installer also has a signed **build-provenance
  attestation** (made by GitHub's own `attest-build-provenance` action), so anyone can confirm
  it came from this repository's release workflow:
  `gh attestation verify <installer> --repo lkotlarenko/esquematizador`.

## How the repository is protected

- **`main`** can never be force-pushed or deleted (no exceptions). Changes from anyone other
  than the maintainer go through a pull request with one approving review and green CI on
  Linux, Windows and macOS.
- **Release tags (`v*`)** are permanent: they cannot be deleted, moved or overwritten, and only
  the maintainer can create them. Each release is built from its tag by GitHub Actions.
- **GitHub Actions:** the default `GITHUB_TOKEN` is read-only and cannot approve pull requests;
  every workflow declares least-privilege `permissions:` (write access only on the single job
  that publishes the site or the release); only GitHub-owned actions and the SignPath signing
  action may run, each pinned to a full commit SHA; checkouts keep no credentials; there is no
  `pull_request_target`, and no value from a pull request is ever placed inside a script.
  Workflows from outside contributors wait for the maintainer's approval before running, and
  pull requests never receive secrets. `tests/test_workflow_security.py` checks all of this on
  every change.
- **Secrets:** secret scanning with push protection is on; Dependabot alerts and security
  updates are on, and Dependabot proposes weekly updates for the pinned actions and packages.

