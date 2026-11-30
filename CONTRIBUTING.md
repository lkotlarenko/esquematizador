# Contributing

Thank you for helping! This app is used every day by someone who is not technical,
so changes should keep it calm, reliable and easy to understand.

## Reporting a problem

- **Bugs and ideas:** open an [issue](https://github.com/lkotlarenko/esquematizador/issues)
  describing what happened, what you expected, the app version
  (Configurações → Atualizações) and your operating system. Screenshots help.
- **Security problems:** please report privately, as described in [SECURITY.md](SECURITY.md).
- Never include API keys, personal data or real e-mail contents in an issue.

## Running the project locally

Requires Python 3.10+ with Tk (`python3-tk` on Debian/Ubuntu, `tk` on Arch).

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python .                             # run the app from source
```

Use a scratch data folder while developing, so your real settings stay untouched:

```bash
ESQUEMATIZADOR_HOME=/tmp/esq-dev python .
```

## Tests and style

```bash
python -m pytest                     # unit + GUI tests (GUI is skipped without Tk/display)
xvfb-run -a python -m pytest         # headless Linux, GUI tests included
ruff check . && ruff format --check .
```

Every pull request runs lint and the full test suite on Linux and Windows.

## Submitting a pull request

1. Fork the repository and create a branch from `main`.
2. Keep changes focused, with tests for new behavior (GUI changes extend a `tests/gui_*.py` script).
3. Make sure `pytest` and `ruff` pass locally.
4. Open the pull request explaining **what** changed and **why**.

Project rules that reviewers check:

- **Plain Portuguese for users.** Everything shown in the app is warm, everyday
  Brazilian Portuguese, with no technical jargon. Problems go through the
  `receitas/errors.py` catalog (what happened / why / what to try).
  `tests/test_plain_language.py` enforces this.
- **No personal data.** Never commit personal names, specific websites or handles,
  real keys, real e-mails or local paths. Use placeholders (`@seu_perfil`,
  `https://exemplo.com/...`) and synthetic video IDs. `tests/test_privacy.py` enforces this.
- **No work on the UI thread.** Network and file work runs in background workers.
- **Release artifacts are built only in CI.** Do not attach locally built binaries.

By contributing you agree that your contributions are licensed under the
[MIT License](LICENSE), and you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
