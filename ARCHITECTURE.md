# Architecture

How the Esquematizador is put together, for people changing the code. The app is a Tk desktop
program for one non-technical person: every screen, message and error is in warm, plain Brazilian
Portuguese, and the window must never stutter. Those two rules shape most decisions below.

- [Folders](#folders)
- [From pasted e-mail to Word document](#from-pasted-e-mail-to-word-document)
- [Threads and the event pump](#threads-and-the-event-pump)
- [The main window](#the-main-window)
- [Files in the user-data folder](#files-in-the-user-data-folder)
- [Errors in plain Portuguese](#errors-in-plain-portuguese)
- [Looks: theme, motion and the redraw budget](#looks-theme-motion-and-the-redraw-budget)
- [Types and docstrings](#types-and-docstrings)
- [How to…](#how-to)

## Folders

```
__main__.py            startup wrapper: friendly message + startup.log if Python itself fails; --check
receitas/
  errors.py            every problem kind → title / what happened / why / what to try / buttons
  texts.py             shared user-facing sentences
  config/              defaults, validation + migration, the one config.json store
  domain/              pure logic, no I/O (easy to test)
    parsing.py         YouTube links + names in pasted e-mail text → one row per video
    extraction.py      the model's answer checked against the description, quote by quote
    audit.py language.py models.py prompts.py spoken.py arrange.py
    review.py          card states (Pronta / Dê uma olhadinha / Precisa de você) and export rules
    stats.py seasons.py text.py clipboard.py
  documents/           Word output: templates/ (schema, builtins, legacy, library), template.py
                       (fill → paragraphs), writer.py, updater.py, casing.py, formatting.py, pdf.py
  services/            the outside world (worker threads only)
    pipeline.py        one recipe from metadata to a checked list — no Tk, fully unit-tested
    http.py            retries, cooldowns, pause, error kinds
    youtube.py groq.py drive.py transcript.py keys.py
    listen.py          no written list: captions + audio → Whisper → dual-source reading
    components.py      yt-dlp/Deno: downloaded on first use, SHA-256 verified, self-repairing
  storage/             atomic files, history that survives damage, search, single-instance lock
  system/              open files/pages, Windows DPI awareness
  update/              release lookup, version parsing, per-install-type updates
  ui/                  the Tk interface (next sections)
installer/             PyInstaller spec, Windows manifest, Inno Setup script, AppImage files
docs/                  the website (GitHub Pages) and the manual release checklist
tests/                 unit tests and end-to-end GUI scripts — see tests/README.md
```

Dependencies point inwards: `ui` → `services`/`documents`/`storage` → `domain`. Nothing outside
`ui` imports Tk, so everything below the window can be tested without a display.

## From pasted e-mail to Word document

1. **Paste.** `domain.parsing.parse_email` finds the links; each video becomes a row (a plain dict
   with `id`, `name`, `status`, `ingredients`, `evidence`…). Rows are saved at once to
   `days/<date>.json`.
2. **Search** (`ui/workers/search.py`). One background thread asks YouTube for titles,
   descriptions and lengths in batches of 50, then a small pool reads the recipes in parallel.
3. **Read one recipe** (`services/pipeline.read_recipe`). The model picks ingredient lines and must
   quote them; `domain.extraction.validate_selection` accepts only quotes that really are in the
   description. A second model can check the first. With no written list, `services/listen.py` uses
   captions and the audio. The result gets a status (`grounded`, `review`, `error`), a plain note and
   time-saved metrics.
4. **Review.** Each finished row goes back to the window as an event (next section), its card
   updates, and she checks or edits the list in the review panel and approves it.
5. **Documents** (`ui/workers/documents.py`). Approved rows are written with the active template
   (`documents.template.render` → `documents.writer`), never overwriting a file; the ingredient list
   carries a bookmark so **Atualizar documento** can replace just that part later
   (`documents/updater.py`). Optionally the file goes to Google Drive (`services/drive.py`).

## Threads and the event pump

- **Only the Tk thread touches widgets.** Workers never call Tk. They put `(kind, value)` events on
  `App.events` (`emit()`, `notice()`, progress `step`s); `ui/workers/events.py` reads the queue
  every 80 ms on the Tk thread.
- **Gathered redraws.** Card updates are collected and drawn at most every 150 ms while work runs
  (`CARD_REFRESH`), so a flood of progress lines (yt-dlp prints dozens per second) costs a handful
  of redraws. `tests/gui_responsive.py` counts them.
- **One-off background jobs** (PDF, Drive test, key test, pieces download, statistics) use
  `ui/background.run_in_background(app, job, done)`: `job` runs on a thread, `done(result, error)`
  runs later on the Tk thread, and never after the app closed.
- **Pause** sets a `threading.Event` that every network wait checks (`services.http.check_cancel`);
  a paused recipe goes back exactly as it was.
- **Locks:** the listening pieces are installed or repaired by one thread at a time
  (`components.PIECES_LOCK`); a second copy of the app is refused by `storage.recovery.InstanceLock`.

## The main window

`ui/app.py` defines `App`, built from mixins that each own one area and share the window's state
(`self.root`, `self.rows`, `self.settings`, `self.colors`…):

| Mixin | Area |
|---|---|
| `theme/` `ThemeMixin` | palette, fonts, every ttk style, Pillow-drawn rounded elements, `px()`/`space()` |
| `layout/` | header, paste card, progress and summary cards, list + review panel, compact layout (one module per area) |
| `history.py` | days: load/save, drafts, **Limpar lista** and undo, following the date past midnight |
| `earlier.py` | "Você já fez esta receita": the background lookup, **Abrir a de antes** / **Fazer de novo hoje**, one choice for all repeats, and **Trazer para hoje** for a recipe still waiting on another day |
| `approvals.py` | **Aprovar todas as prontas** and undoing approvals |
| `ready_folder.py` | opening the recipes folder once a wave of new documents is ready (asked once; Drive in the browser when online) |
| `backup.py` | the weekly backup (light: templates, variables, settings, day summaries), its status line in Rotina, and **Trazer minhas coisas de volta** |
| `review.py` | the review panel: edit, approve, previews (with the words the document got), the video, printing (`print_window.py`, `system/printing.py`) |
| `workers/` | batch start/pause, search, documents, uploads, the event pump |
| `summary.py` | after a batch: summary card, retry, daily-limit offer |
| `stats_window.py` | **Estatísticas** (charts in `charts.py`) |
| `settings/` | **Configurações** (`window.py`, one module per group of tabs, `form.py` builders) |
| `wizard/` | the welcome guide (`window.py` + one module per step in `steps/`) |
| `templates/` | the template editor (`editor.py` = layout + state + actions, sharing `base.EditorBase`), its tour and **Minhas variáveis** (`variables.py`) |
| `listening.py` `clipboard.py` `updates.py` `dialogs.py` `guide.py` | listening consent and pieces, copied links, updates, smaller windows, the text of Como usar |

Shared building blocks are plain modules with typed interfaces: `feedback.py` (toasts, questions,
the three-part error window), `modal.py`, `motion.py`, `scrolling.py`, `rowlist.py`, `cards.py`,
`charts.py`, `seasonal.py`, `doc_preview.py`, `assets.py`, `background.py`.

## Files in the user-data folder

`config.store.app_home()` — `%APPDATA%\EsquematizadorReceitas` on Windows,
`~/.config/EsquematizadorReceitas` elsewhere; `ESQUEMATIZADOR_HOME` points it somewhere else for
development. Installs, updates and uninstalls never touch it.

| Path | What |
|---|---|
| `config.json` | settings and keys (versioned; older files are migrated, damaged ones kept aside; on Windows the keys are encrypted for her account with DPAPI, `system/secrets.py`) |
| `days/<YYYY-MM-DD>.json` | the recipes of each day; a damaged entry is set aside, the rest loads |
| `indice/<YYYY-MM-DD>.json` | a small summary of each day (rebuilt whenever the day file changes) for search, statistics and "Você já fez esta receita" (`storage/index.py`) |
| `variables.json`, `variaveis-estado.json` | Minhas variáveis and which option comes next (`documents/variables.py`) |
| `copia.json` | when the weekly backup last ran, where it went and whether the last try failed (`storage/backup.py`) |
| `Cópias de segurança/` | the weekly copies when there is no Google Drive folder (with one, they go to its `_Backup Esquematizador` subfolder; never loose in her recipes folder) |
| `drafts/`, `cleared/`, `cleared-archive/` | the paste box draft and the **Limpar lista** undo copies |
| `templates/` | the user's document templates (the built-in one lives in code) |
| `thumbs/` | video thumbnails |
| `componentes/` | yt-dlp and Deno for listening to videos |
| `audio-temp/` | audio being transcribed (removed afterwards and at start-up) |
| `document-backups/` | the previous version of every document **Atualizar documento** changed |
| (update cache) | downloaded updates and the installer log live in the per-user *cache* folder instead (`%LOCALAPPDATA%\EsquematizadorReceitas\Atualizacao`, `~/Library/Caches/…`, `~/.cache/…`), removed at the next start |
| `onboarding.json`, `update-state.json`, `limite-diario.json`, `lembrete.json` | small remembered states |
| `drive-token.json` | Google Drive sign-in (API mode only) |
| `runtime.log`, `startup.log` | technical details for someone helping her (never shown raw) |
| `app.lock` | the single-instance lock |

Every write is atomic (`storage.files.atomic_json` / `atomic_text`: temporary file, flush, replace,
with a few retries when an antivirus or sync tool holds the file for a moment).

## Errors in plain Portuguese

Code raises `AppError(kind)` or `ServiceError(kind)`; `errors.describe(kind)` returns the
**O que aconteceu / Por que isso costuma acontecer / O que tentar agora** text and the buttons that
make sense (`RETRY`, `OPEN_SETTINGS`…). `ui/feedback.show_error` shows it; technical details stay
behind a "Mostrar detalhes técnicos" link and in `runtime.log`. `tests/test_plain_language.py` fails
on jargon in user-facing strings.

## Looks: theme, motion and the redraw budget

- **Theme.** `ui/theme/palette.py` has the light, dark and high-contrast palettes and the seasonal
  accents (all contrast-checked). `style()` rebuilds every ttk style when the theme, text size or
  season changes. Rounded cards, fields, buttons and switches are Pillow images used as 9-slice ttk
  elements, drawn once per theme (`_box` caches them).
- **Spacing.** One scale — `SPACE` in `ui/theme/widgets.py`: 4 / 8 / 12 / 16 / 24 / 32 — used
  through `app.space('md')` for card padding, dialog margins and section gaps.
- **Motion** (`ui/motion.py`). One shared timer runs only while something moves. What may move:
  canvas items, a window's opacity (fade-in), and the small toast. Most tweens last 120–240 ms (the
  statistics bars grow in a little slower). With **Menos animação** everything happens at once.
- **How Windows paints Tk** (measured on a real Windows desktop in 3.10). Every widget is a native
  window that Windows paints separately, so anything that moves or resizes a container full of
  controls repaints all of them on every frame — it looks like the screen drawing itself. Hence:
  no height/slide animations of cards, pages or panels (they appear at once); rounded boxes use a
  200 px middle tile, because ttk fills a box by copying that tile over and over (a 48 px tile made
  every scroll step about a third slower); the mouse wheel moves three lines per notch and adds
  quick bursts up into one scroll; the recipe list follows a window resize once it settles; the
  welcome guide builds each step once. `tests/gui_render_budget.py` counts this work.
- **The budget — never redraw images per frame.** The 3.7 lag came from a ttk progress bar redrawn
  from stretched pictures on every step. Anything that animates is a canvas shape moved with
  `move`/`coords`/`itemconfigure` (progress bar, spinner, seasonal band) or window opacity.
  `tests/gui_responsive.py` runs a heavy batch with the seasonal band on and fails if the window's
  heartbeat gets late or the cards are redrawn too often; `tests/gui_layout_settles.py` fails if a
  window keeps resizing itself (wrap length ↔ size feedback loops).
- **Seasons** use the computer's real date only (`domain.seasons.today()`), never the day being
  viewed; **Desativar temas especiais** turns them off.

## Types and docstrings

Everything outside `ui/`, and the shared UI building blocks listed in `pyproject.toml`
(`[tool.mypy]`), is fully typed and checked by mypy in CI. The window mixins are typed gradually:
a typed mixin inherits from `ui/state.AppBase`, which is the `AppState` class (the window's shared
attributes and methods, written down) while type checking and a plain `object` at run time, and
passes `window(self)` to helpers that take the whole window. `cards`, `review`, `history`,
`summary`, `earlier`, `approvals`, `backup`, `ready_folder`, the settings tabs, the welcome-guide steps
and every background worker (`workers/`) are checked this way. The template editor does the same with its own `templates/base.EditorBase`. Python
3.11 is the oldest supported; CI also runs 3.12 (shipped) and 3.14.

Heavy libraries load when first needed, not at start-up: python-docx when a Word file is made or
read (`documents/writer.py`, `documents/updater.py`), requests at the first network call (modules
that tests reach as `module.requests` expose it through a module-level `__getattr__`).
Public modules, classes and functions have docstrings (ruff `D1` rules; the mixins' event-handler
methods are exempt).

## How to…

**Add a setting.** Add its default to `config/defaults.py` (the type of the default is the type it
must have), bounds or choices to `config/schema.py` if any, a control in the right tab under
`ui/settings/` with the `form.py` builders, and a test in `tests/test_config.py`. Unknown or invalid
saved values fall back to the default with a calm notice.

**Add a screen or dialog.** Create the `tk.Toplevel`, call `motion.fade_in(app, window)` right after,
build it with `app.card()`, the named fonts and `app.space()`, and make it modal with
`modal.run_modal` or `theme.safe_grab`. Long work goes through `run_in_background`. Extend a
`tests/gui_*.py` script (or add one) that opens it at a small window size.

**Add a problem kind.** Add an entry to `errors.py` with the three parts and the actions, raise
`AppError('your_kind')`, and add a case to `tests/test_plain_language.py` if it has new wording.

**Add a test.** See [`tests/README.md`](tests/README.md).
