# Tests

Everything here runs offline: network calls are mocked, thumbnails are disabled, and the
"Automático" theme is pinned to light (`tests/__init__.py`). Questions the app would ask in a
dialog get the "close/cancel" answer unless a test patches `feedback.choose`/`ask` itself, so a
forgotten question can never leave a test waiting for a click.

```bash
python -m pytest                     # everything (GUI scripts are skipped without Tk or a display)
xvfb-run -a python -m pytest         # headless Linux, GUI scripts included
python -m pytest -m "not gui"        # unit tests only (a few seconds)
python -m tests.gui_elevation        # one GUI script on its own, in a real window
mypy && ruff check . && ruff format --check .
```

## Two kinds of tests

**Unit tests — `test_*.py`.** Plain `unittest` classes run by pytest. They cover everything that
doesn't need a window: parsing, evidence checks, the per-recipe pipeline (`test_pipeline.py`),
templates and Word output, storage and recovery, updates, the plain-language and privacy guards.
Most of `receitas/` outside `ui/` can be tested this way; prefer it when you can.

**GUI scripts — `gui_*.py`.** Each one opens the real Tk window with mocked services and drives it
end to end (clicks, typing, events), asserting on widget state. `test_gui.py` runs every script in
its own process with a 150 s limit, so a failure never leaves a window or an input grab behind for
the next one, and a hang prints where it stopped (`faulthandler`). A script that fails is run once
more, alone; if it then passes, the warning quotes what the first try printed, so an occasional
failure on a busy CI machine still says why. Each script ends by printing one
summary line. They need Tk and a display: CI runs them under Xvfb on Linux and natively on Windows
and macOS.

**No internet in unit tests** (3.24). `conftest.py` blocks every connection that leaves the
computer and fails the test that tried, naming where it wanted to go (the app turns a failed visit
into a calm message, so without this the test could still pass, slowly, and fail at random on CI).
Fake the service instead (`patch.object(listen, 'caption_lines', …)`, `tests/fake_drive.py`).

Shared helpers live in `helpers.py`: `descendants()`, `labels()`, `button()`, `check_button()` to
find widgets by text, and `patch_ui_writes()` to intercept history writes.

## Guards worth knowing

| Test | Fails when |
|---|---|
| `test_plain_language.py` | user-facing text contains jargon (HTTP, JSON, API, chave, token, backup, upload, cache…), except a button name on another site wrapped in `on_site()` |
| `test_usability.py` | an explanation loses the button that fixes it right there (**Reconectar Google Drive agora**, **Corrigir código agora**, **Escolher pasta agora**), the access-code box stops keeping only the code or hinting at the other service's code, or **Como usar** stops being short or stops covering a feature |
| `gui_fixes.py` | the one-click fixes stop working through the real window (a fresh Google sign-in, then only the failed documents sent again; a fixed code saved and the search resumed; another folder chosen), the welcome guide's code page jumps when the answer changes, or a "?" tip opens away from its button |
| `test_privacy.py` | personal names, specific sites or local paths appear in the repository (stored only as hashes) |
| `gui_responsive.py` | a heavy batch makes the window late or redraws the cards too often |
| `gui_layout_settles.py` | a window keeps resizing itself (wrap length ↔ size feedback loops) |
| `gui_elevation.py` | an animation misbehaves, redraws the cards, keeps a timer running when idle, or ignores **Menos animação**; or one has too many shapes or takes too long per frame |
| `test_release_script.py` | the code version has no changelog section, or its notes wouldn't read well in the update window |
| `test_no_spoilers.py` | the README, changelog, this version's release notes, recent commit titles, anything in `docs/` or the in-app guides give away a surprise |
| `test_contrast.py` | any text, button, pill or toast colour in any palette (light, dark, high contrast and every accent) falls below WCAG AA (AAA for text in high contrast) |
| `test_docs_consistency.py` | guides, README and site disagree on where things are |
| `test_site.py` | the website is broken HTML, links to a missing anchor or file, loads anything from outside, or loses the credit, the AI note or the antivirus explanation |
| `test_workflow_security.py` | a GitHub workflow gets broad permissions, unpinned actions, stored credentials or `pull_request_target`, or a release stops signing its installers' build provenance before publishing |
| `gui_atomic_windows.py` | Modelos, Minhas variáveis or Configurações changes after it appears, or switching parts rebuilds the list |
| `gui_window_opening.py` | a window moves, re-wraps or blinks after it appears (Modelos maximised included), the tour or a toast flashes elsewhere first, or Configurações builds more than the section being looked at |
| `test_pacing.py` | requests to the AI stop waiting their turn per model (a batch against a fake Groq gets a 429), turns stop being first come first served, one model's cooldown holds up another, or Groq's wait headers are misread |
| `test_sanitize.py` | a hidden character (zero-width, direction mark, odd space, tag, control byte, split accent) survives cleaning, or real text, fractions, line breaks or emoji are changed |
| `test_clean_documents.py` | the Word XML of a document made from an old, messy saved list contains a hidden character, or a template's own text and emoji change |
| `test_youtube_fallback.py` | one video's problem (age limit, private, a 403, warnings after a good download) is taken for YouTube's pause, captions and audio stop waiting their turn, a search insists after a pause, someone else's comment is read, or "Copiar detalhes" carries a link, an address, a folder, an e-mail or a key |
| `gui_youtube_pause.py` | YouTube's pause pops up a window during a search, the recipe loses its three ways forward, or a typed list can't become a document |
| `test_four_stages.py` | the list is looked for out of order (description → channel's comment → Portuguese captions → audio), English or auto-translated captions are read, the audio is heard although the captions had a list, a comment's quotes point at the wrong lines, or the review panel names the wrong source |
| `test_drive_wave.py` | a wave of Drive uploads lists or creates the day folder more than once, sends more than 3 at a time (or one at a time), creates a "(2)", touches a file that isn't the same video's, loses the failed ones for **Tentar enviar novamente**, or leaves a connection open |
| `test_drive_first_try.py` | (Google's real client against a pretend network) a document just made fails to go on the first try because of a hiccup while renewing the permission, a new folder Google can't see yet, a lost answer (or is made twice because of it), 429/5xx, or an antivirus holding the file; or one document's failure stops the others |
| `test_icon_files.py` | the icon loses a size, the Windows, Mac, Linux, installer and site files stop matching the drawing in `ui/app_icon.py`, its colours stop being the theme's (or the site's), or its sides are not on whole pixels at the sizes Windows uses |
| `gui_window_icon.py` | a window lacks the icon, Windows is given a size it has to stretch, or the icon does not follow a change of theme everywhere at once |
| `test_one_arrow.py` | an arrow is typed on a button or label instead of drawn, a system menu (with its own arrows) comes back, or the four directions stop being the same drawing |
| `gui_arrows_and_menus.py` | a button that opens something loses its arrow, the number box's arrows overlap or don't count, the menus of Modelos don't open, close, follow the keyboard or run their action, or a color square of **Aparência** is left blank |
| `test_template_power.py` | the Modelo Padrão's data, filled text or Word XML differ from 3.22 by one byte, a curated color reads badly on white, an exact color or the thin line doesn't reach Word, a new word is wrong, or a variable's "Se ficar em branco" text, **Testar** or **Duplicar** misbehave |
| `gui_template_power.py` | the color squares don't fit, pick, save or show in the preview, **Outra cor…** doesn't keep the color (or a pale one isn't pointed out), the thin line or **Duplicar parte** misbehave, the new words or a variable's new controls are missing, in light, dark and high contrast |
| `gui_review_room.py` | at 1024×768 or 1366×768 with any text size, the ingredients box of a recipe without a list gets less than five lines, or its ways forward or main button are cut off |
| `gui_nothing_cut.py` | at the largest text size (1024×708 at 100 %, 1366×728 at 150 % scale), any button, switch or one-line label on the main window, the recipe being reviewed, every Configurações page, Modelos or Minhas variáveis (also at its smallest size, with the longest names) is narrower or shorter than its own words, or the options of a variable are squeezed out of sight |
| `conftest.py` (`_no_internet`) | a unit test tries to reach the internet (or look up a name) instead of using a fake |
| `test_listening.py` | (among others) trimming a long spoken transcript stops being quick (3,000 lines in under a second) |
| `test_list_alignment.py` | the Word XML of a bulleted or numbered list in parts leaves the level or the indentation of any item unsaid, or the style and the numbering definition disagree with it (Google Docs then moves the later parts to the right); or an unchanged list is reported as changed in Word |

## Writing a new test

- Behaviour without a window → a `test_*.py` unit test. Use synthetic video ids
  (`Abc123xyz_0`), placeholder names and `https://exemplo.com/...`; never real keys or e-mails.
- Behaviour in the window → extend the closest `gui_*.py` script, or add a new one with a
  `main()` and the `if __name__ == '__main__': main()` guard; `test_gui.py` finds it by name.
  Open the window at a small size too (compact layout), and pump events with `root.update()`
  rather than sleeping.
- Timing: never assert on a state that a background job may already have changed — check it
  before running the event loop, or wait for the end state with a deadline.
- Patch services where they are looked up, e.g. `receitas.services.pipeline.extract` or
  `receitas.ui.workers.search.youtube`.
