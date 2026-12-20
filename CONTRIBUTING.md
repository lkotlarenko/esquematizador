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

Requires Python 3.11+ with Tk (`python3-tk` on Debian/Ubuntu, `tk` on Arch).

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

## How the code is organised

Read [ARCHITECTURE.md](ARCHITECTURE.md) first: the folders, how a pasted e-mail becomes a Word
document, the threading rules, templates and Minhas variáveis, the files in the user-data folder,
and how Windows paints the window (atomic opening, batched repaints, nothing redrawn per frame). [tests/README.md](tests/README.md) explains the two kinds of
tests and how to write new ones.

## Tests and style

```bash
python -m pytest                     # unit + GUI tests (GUI is skipped without Tk/display)
xvfb-run -a python -m pytest         # headless Linux, GUI tests included
mypy                                 # types (the whole package is strictly typed)
mypy --platform win32                # the same for code that only runs on Windows (and darwin)
ruff check . && ruff format --check .
```

Every pull request runs ruff, mypy and the full test suite on Linux, Windows and macOS.

## Submitting a pull request

1. Fork the repository and create a branch from `main`.
2. Keep changes focused, with tests for new behavior (GUI changes extend a `tests/gui_*.py` script).
3. Make sure `pytest`, `mypy` and `ruff` pass locally.
4. Open the pull request explaining **what** changed and **why**; the template has a short checklist.

Project rules that reviewers check:

- **Plain Portuguese for users.** Everything shown in the app is warm, everyday
  Brazilian Portuguese, with no technical jargon. Problems go through the
  `receitas/errors.py` catalog (what happened / why / what to try).
  `tests/test_plain_language.py` enforces this. On screen the YouTube and Groq keys
  are *códigos de acesso*. When a step must name a button on another site exactly as
  it appears there (often in English, like **Create API Key**), wrap it in
  `texts.on_site(...)` so the guard knows it is quoted on purpose.
- **No personal data.** Never commit personal names, specific websites or handles,
  real keys, real e-mails or local paths. Use placeholders (`@seu_perfil`,
  `https://exemplo.com/...`) and synthetic video IDs. `tests/test_privacy.py` enforces this.
- **No work on the UI thread.** Network and file work runs in background workers
  (`ui/background.run_in_background` for one-off jobs).
- **Smooth on every computer.** Animations move canvas shapes or change one container; they never
  redraw images per frame, and **Menos animação** turns them off. Big windows open with
  `ui/present.py` and bursts of changes go through `ui/redraw.batched`. `tests/gui_responsive.py`
  and `tests/gui_atomic_windows.py` guard this.
- **Typed and documented.** All code has type hints and public docstrings (mypy and ruff check
  both). A window part declares what it needs from other parts in `receitas/ui/state.py`
  (`AppState`) instead of using `# type: ignore`.
- **The surprise stays a surprise.** User-facing docs, the site, everything in `docs/` and release
  notes never describe the special-week looks (`tests/test_no_spoilers.py`).
- **Be gentle with YouTube.** Captions and audio come from YouTube's ordinary pages: every visit
  goes through `services/pace.YOUTUBE` (one at a time, spaced), and a robot check stops the rest
  of the search instead of insisting.
- **Release artifacts are built only in CI.** Do not attach locally built binaries.

By contributing you agree that your contributions are licensed under the
[MIT License](LICENSE), and you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
