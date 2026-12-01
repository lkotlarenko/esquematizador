## What changes

<!-- What the person using the app will notice (or "nothing visible"), and why. -->

## How it was checked

<!-- Tests added or changed; anything tried by hand (OS, screen scale, light/dark). -->

## Checklist

- [ ] Tests cover the change (`gui_*.py` for anything in the window) and `python -m pytest` passes
- [ ] `ruff check .`, `ruff format --check .` and `mypy` pass
- [ ] Every user-facing text is warm, everyday Brazilian Portuguese, with no technical jargon; new problems go through `receitas/errors.py` (what happened / why / what to try)
- [ ] No API keys, tokens, personal names, real e-mails, specific websites or local paths anywhere (code, tests, screenshots)
- [ ] No network or file work on the Tk thread; nothing redraws images on every animation frame
- [ ] `CHANGELOG.md` updated in plain Portuguese if the person using the app will notice the change
