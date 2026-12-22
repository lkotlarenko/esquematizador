# Architecture

How the Esquematizador is put together, for people changing the code. The app is a Tk desktop
program for one non-technical person. Two rules shape most decisions below:

1. Every screen, message and error is in warm, plain Brazilian Portuguese.
2. The window never stutters, on Windows above all.

- [Folders](#folders)
- [From pasted e-mail to finished document](#from-pasted-e-mail-to-finished-document)
- [Threads and the event pump](#threads-and-the-event-pump)
- [The main window](#the-main-window)
- [Templates and Minhas variáveis](#templates-and-minhas-variáveis)
- [Files in the user-data folder](#files-in-the-user-data-folder)
- [Keys and the weekly backup](#keys-and-the-weekly-backup)
- [Updates](#updates)
- [Errors in plain Portuguese](#errors-in-plain-portuguese)
- [Looks: theme, motion and how Windows paints](#looks-theme-motion-and-how-windows-paints)
- [Types, docstrings and lazy imports](#types-docstrings-and-lazy-imports)
- [How to…](#how-to)

## Folders

```
__main__.py            startup wrapper: friendly message + startup.log if Python itself fails; --check
receitas/
  errors.py            every problem kind → title / what happened / why / what to try / buttons
  texts.py             shared user-facing sentences (the credit line, the AI notice)
  config/              defaults, validation + migration, the one config.json store
  domain/              pure logic, no I/O (easy to test)
    parsing.py         YouTube links + names in pasted e-mail text → one row per video
    extraction.py      the model's answer checked against the description, quote by quote
    sanitize.py        hidden characters out (zero-width, direction marks, odd spaces, NFC accents)
    names.py           {ingredientes_linha}: names without measures, the checks and the cache
    prompts.py         every instruction sent to a model (exempt from the plain-language test)
    review.py          card states (Pronta / Dê uma olhadinha / Precisa de você) and export rules
    audit.py language.py models.py spoken.py arrange.py stats.py seasons.py text.py clipboard.py
  documents/           Word output
    templates/         schema, built-ins (Modelo Padrão + starters), legacy migration, library
    template.py        a template + one recipe → paragraphs (fills the {words})
    variables.py       Minhas variáveis: options, rotation modes, nesting limit
    writer.py updater.py lists.py casing.py formatting.py pdf.py
  services/            the outside world (worker threads only)
    pipeline.py        one recipe from metadata to a checked list: no Tk, fully unit-tested
    http.py            retries, per-model pacing and cooldowns, pause, error kinds
    youtube.py groq.py drive.py transcript.py keys.py
    listen.py          no written list: Portuguese captions, then (only if they have none) audio → Whisper
    pace.py            one polite queue for YouTube's pages (captions, yt-dlp): spaced, stops on a pause
    components.py      yt-dlp/Deno: downloaded on first use, SHA-256 verified, self-repairing
  storage/             atomic files, history that survives damage, search, backup, single-instance lock
  system/              open files and pages, printing, Word, DPAPI keys, lazy imports
  update/              release lookup, version parsing, per-install-type updates
  ui/                  the Tk interface (next sections)
installer/             PyInstaller spec, Windows manifest, Inno Setup script, AppImage files, SignPath
docs/                  the website (GitHub Pages) and the manual release checklist (TESTING.md)
scripts/               release.py (tag/changelog checks, release notes), eval_models.py
tests/                 unit tests and end-to-end GUI scripts (see tests/README.md)
```

Dependencies point inwards: `ui` → `services`/`documents`/`storage` → `domain`. Nothing outside
`ui` imports Tk, so everything below the window can be tested without a display.

## From pasted e-mail to finished document

```
paste ─▶ parse ─▶ search (YouTube) ─▶ read each recipe (Groq) ─▶ names for {ingredientes_linha}
                                                                  │
         Word .docx ◀─ approve ◀─ review in the panel ◀───────────┘
            ├─▶ Google Drive (sync folder or Drive API)
            ├─▶ Imprimir (Word's print window / the app's own window)
            └─▶ PDF (Word on Windows, LibreOffice elsewhere)
```

1. **Paste.** `domain.parsing.parse_email` finds the links; each video becomes a row (a plain dict
   with `id`, `name`, `status`, `ingredients`, `evidence`…). Rows are saved at once to
   `days/<date>.json`. Links that lead to a playlist, channel or clip stay in the box with a note
   (`domain.parsing.left_out`).
2. **Search** (`ui/workers/search.py`). One background thread asks YouTube for titles,
   descriptions and lengths in batches of 50, then a small pool reads the recipes in parallel.
   Text from YouTube (and captions, and Whisper) is cleaned on arrival by `domain.sanitize`, so
   every later step sees the same characters the person sees.
3. **Read one recipe** (`services/pipeline.read_recipe`). The model picks ingredient lines and must
   quote them; `domain.extraction.validate_selection` accepts only quotes that really are in the
   description. The model reads `extraction.model_lines` (the numbered lines without link-only and
   hashtag lines, about a third fewer tokens); quotes are still checked against every line. A second model can check the first.
   **Four stages, strictly in order; the first that yields a list wins** (`pipeline.SOURCES`, saved
   on the row as `list_source` and shown in the review panel as *Descrição do vídeo*, *Descrição e
   comentário do canal*, *Legendas do vídeo* or *O que foi falado no vídeo*, `domain.review.source_title`):
   1. **Description** — the quoted selection above.
   2. **The channel's own comment** (`pipeline._from_comment`, switch `author_comment`): one
      read-only `commentThreads.list` request with her YouTube key (1 unit of quota,
      `services.youtube.author_comments`), keeping only top-level comments whose
      `authorChannelId` is the video's channel. Only the comment text goes to Groq (no second copy
      of the description); the quotes are then shifted by `with_comment`'s line offset so the
      evidence points at the comment under `COMMENT_HEADING`. Turned-off comments or any error just
      mean "no comment" (the reason is kept in `listen_detail`).
   3. **Captions** (`listen.fallback`): only genuine Portuguese tracks (`transcript.pick_track`:
      `pt-BR` or `pt`, written before auto-generated, never a `tlang=` translation and never another
      language); none means a clean skip to stage 4.
   4. **Audio** (only if the captions had no list, and listening is on): the serialized `AUDIO_LANE`
      downloads the audio, Groq's Whisper writes it down, and the file is deleted.
   Stages 3 and 4 share `listen._read_spoken` (budget → `spoken_select` → optional
   `spoken_audit`). Whatever won, `pipeline._finish` runs the same downstream for every source:
   `audit.finish_list` (sub-lists such as *Massa:*), then `sanitize.clean_recipe`, and step 4's
   names. The result gets a status (`grounded`, `review`, `error`), a plain note and time-saved
   metrics (the AI likes to write a narrow no-break space between a number and its unit, which the
   cleanup removes).
4. **Names for `{ingredientes_linha}`** (only when the active template uses it and the switch
   *Tirar medidas da lista de ingredientes em linha* is on, `domain.names.wants_names`). Right after a
   successful read, `services.groq.fill_inline_names` sends the ingredient lines alone to a fast
   model (`NAMES_MODELS`, with a fallback and a short polite wait). `domain.names.check_names` keeps
   only answers that match their line, then a rule-based cleanup removes any measure that slipped
   through. The names are saved on the row (`inline_names`, tied to a fingerprint of the list, so an
   edited list gets new names). This step is optional: if it fails, the reading is kept as it is,
   and the document uses the same rules locally. `{ingredientes}` itself is never changed.
5. **Review.** Each finished row goes back to the window as an event (next section). Its card
   updates, and she checks or edits the list in the review panel and approves it.
6. **Documents** (`ui/workers/documents.py`). Approved rows are written with the active template
   (`documents.template.render` → `documents.writer`), never overwriting a file. Every paragraph
   goes through `sanitize.scrub` on the way in (spacing and emoji in her template are kept), and the
   recipe is cleaned first, so a list saved by an older version still makes a clean file. List items
   always state their list, level and indentation (`documents/lists.py`), because Google Docs moves
   the later parts of a list when any of it is only implied. The ingredient list
   carries a bookmark so **Atualizar documento** can later replace just that part
   (`documents/updater.py`, keeping the previous version in `document-backups/`).
7. **Afterwards.**
   - **Google Drive** (`services/drive.py`): either the local *Google Drive para computador* folder
     (`sync_local`, retried while Drive holds a file) or the Drive API. A wave of API uploads is a
     `drive.DirectWave`: it finds (or makes) the day folder once, lists that folder once
     (`appProperties` included) and then sends up to `PARALLEL_UPLOADS` (3) documents at a time from
     a small pool in `ui/workers/uploads.upload_direct`, each thread with its own connection (the
     Google client isn't thread-safe) but all of them sharing one `drive.Permission`: Google's
     permission lasts an hour, so it is renewed before the wave when it is about to run out, and only
     once when several threads notice at the same time. Every request goes through
     `drive.patiently`: up to `TRIES` (4), doubling waits with some randomness (`Retry-After` wins),
     only for what passes by itself (`PASSING`: no answer, 429, 5xx, a hiccup while renewing the
     permission). When an answer is lost after the request arrived, the document or folder is looked
     for before anything is sent again, so nothing is made twice; a folder made a moment ago may
     still be "not found" for a second, and that is waited for too. `read_document` waits for an
     antivirus or Word to let go of a file that was just written. One document's failure never stops
     the others. A document carries `receitaExport` (same content → reused, never
     "(2)") and `receitaVideo` (a new version of the same video replaces the old one, which goes to
     Drive's trash); a file with the same name that isn't this video's raises the *drive_conflict*
     error instead of being touched. Only the coordinating thread emits progress events
     (*"Enviando para o Google Drive (3 de 8)…"*), and failed documents stay for **Tentar enviar
     novamente**.
   - **Imprimir** (`system/printing.py`): Word's own print window on Windows; the app's small
     printer window on macOS and Linux.
   - **PDF** (`documents/pdf.py`): Word on Windows, LibreOffice elsewhere, saved next to the
     document.

## Threads and the event pump

- **Only the Tk thread touches widgets.** Workers never call Tk. They put `(kind, value)` events on
  `App.events` (`emit()`, `notice()`, progress `step`s); `ui/workers/events.py` reads the queue
  every 80 ms on the Tk thread.
- **Gathered redraws.** Card updates are collected and drawn at most every 150 ms while work runs
  (`CARD_REFRESH`), so a flood of progress lines (yt-dlp prints dozens per second) costs a handful
  of redraws. `tests/gui_responsive.py` counts them.
- **One-off background jobs** (PDF, Drive test, key test, pieces download, statistics, search in
  history) use `ui/background.run_in_background(app, job, done)`: `job` runs on a thread, and
  `done(result, error)` runs later on the Tk thread, never after the app closed.
- **Pause** sets a `threading.Event` that every network wait checks (`services.http.check_cancel`);
  a paused recipe goes back exactly as it was.
- **Pacing the AI** (`services/http.py`). Groq's free plan gives each model about 8,000 tokens a
  minute, and one reading uses about 2,000. Every chat request first waits its turn
  (`_take_turn`): the model's allowance is learned from each reply (`x-ratelimit-remaining-tokens`
  minus our requests still on their way), refills evenly, and turns are first come first served.
  The first request for a model goes alone until its reply tells us the allowance. A 429 still
  works as before (Retry-After, else the `x-ratelimit-reset-tokens` duration such as `"1m12s"`),
  per model: one model's cooldown never holds up another, Whisper or YouTube. The card says
  *Esperando a vez* for a turn or a short wait, and *O serviço pediu uma pausa* only for a long one
  (`CALM_PAUSE`). Each model also has a daily allowance (200,000 tokens on the free plan): a 429
  that says "per day" is never waited for; that model is set aside until Groq's Retry-After and
  the reading goes to the other GPT-OSS model (`domain.models.DAILY_FALLBACK`, via
  `services.groq._chat`). The names for `{ingredientes_linha}` go to whichever GPT-OSS model has
  more room (`by_room`), since the 20B one also does the second readings. Another key starts with
  fresh allowances. `tests/test_pacing.py` runs a batch against a fake Groq and expects no 429.
- **YouTube's pages** (captions and yt-dlp, not the official API) go through one polite queue,
  `services/pace.YOUTUBE`: one visit at a time, 1.5 s apart, cancel-aware, whatever the number of
  workers; yt-dlp also gets `--sleep-requests 0.5` and skips the streaming playlists
  (`youtube:skip=hls`). Only a robot check or "too many requests" is a pause for the whole
  connection (`listen.ytdlp_problem`, `transcript.explain`, tested with real messages): the lane
  then stays blocked for the rest of the search, so later recipes don't insist, and the next
  search starts fresh. Age limits, private videos and a 403 are about one video: a 403 gets one
  more try after 4 s; an outdated yt-dlp looks for a newer release at once (`components.refresh`,
  at most every 6 h). `youtube_blocked` is reported only when no list came out at all, and the
  batch shows it as one line in the summary card (**O que aconteceu?**) and on each card, never
  as a window popping up. Every step's reason is kept in the row's `listen_detail`.
- **Locks:** the listening pieces are installed or repaired by one thread at a time
  (`components.PIECES_LOCK`); a second copy of the app is refused by `storage.recovery.InstanceLock`.
- **Closing** (`App.shutdown`) cancels every pending Tk timer before destroying the window, so no
  callback runs on a dead widget. Worker threads are daemons and check `stop` between steps.

## The main window

`ui/app.py` defines `App`, built from mixins. Each mixin owns one area, and all of them share the
window's state (`self.root`, `self.rows`, `self.settings`, `self.colors`…), written down in
`ui/state.AppState` (see [Types](#types-docstrings-and-lazy-imports)):

| Mixin | Area |
|---|---|
| `theme/` `ThemeMixin` | `palette.py` (colours, fonts), `styles.py` (every ttk style), `elements.py` (Pillow-drawn rounded elements), `widgets.py` (`px()`/`space()`, the app icon, the title bar's light/dark), `helpers.py` (shortcuts, safe modal windows) |
| `layout/` | header, paste card (`compose.py`), progress and summary cards, list + review panel, compact layout (one module per area) |
| `history.py` | days: load/save, drafts, **Limpar lista** and undo, following the date past midnight |
| `earlier.py` | "Você já fez esta receita": the background lookup, **Abrir a de antes** / **Fazer de novo hoje**, one choice for all repeats, **Trazer para hoje** |
| `approvals.py` | **Aprovar todas as prontas** and undoing approvals |
| `ready_folder.py` | opening the recipes folder once a wave of new documents is ready (asked once; Drive in the browser when online) |
| `backup.py` | the weekly backup, its status line in Rotina, and **Trazer minhas coisas de volta** |
| `review.py` | the review panel: edit, approve, previews, the video, printing (`print_window.py`) and PDF |
| `workers/` | batch start/pause, search, documents, uploads, the event pump |
| `summary.py` | after a batch: summary card, retry, daily-limit offer, **O que aconteceu?** for YouTube's pause |
| `drive_retry.py` | **Tentar enviar novamente**: only the documents that didn't reach Google Drive (**Reconectar Google Drive agora** when they failed because Drive disconnected) |
| `fixes.py` | the one-click fixes the error window offers: reconnecting Google Drive (a fresh sign-in, then only the failed documents again), choosing another folder, fixing an access code |
| `stats_window.py` | **Estatísticas** (charts in `charts.py`) |
| `settings/` | **Configurações** (`window.py`; tabs in `tabs_everyday.py`, `tabs_ai.py`, `tabs_connections.py`, `tabs_about.py`; `form.py` builders) |
| `wizard/` | the welcome guide (`window.py` + one module per step in `steps/`) |
| `templates/` | the template editor (`editor.py` = layout + state + actions, sharing `base.EditorBase`), its tour (`ui/tutorial.py`) and **Minhas variáveis** (`variables.py`) |
| `listening.py` `clipboard.py` `updates.py` `dialogs.py` | listening consent and pieces, copied links, updates, smaller windows (calendar, search, Como usar, Sobre) |

**Como usar and the "?" tips.** The guide's text lives in `ui/guide.py`: `GUIDE` is a list of
`Topic(title, icon, summary, parts)`, each part a short heading with up to four bullets. `dialogs.help`
draws it (topic list on the left, quoted button names in bold). `ui/helptip.HelpTip` is the small "?"
beside a title: one click opens a short card next to it (built out of sight like every window) with
**Ver no Como usar**, which opens the guide at `guide.topic(title)`. Tips recolour with the theme
(`recolor_tips`).

Shared building blocks are plain modules with typed interfaces: `feedback.py` (toasts, questions,
the three-part error window), `modal.py`, `motion.py`, `present.py`, `redraw.py`, `scrolling.py`,
`rowlist.py`, `cards.py`, `charts.py`, `seasonal.py`, `doc_preview.py`, `steady.py`, `assets.py`,
`credit.py`, `background.py`, `menu_panel.py` (the program's own menu: **⋯ Mais opções** and the menus of
Modelos de documento, with the arrow keys and Enter), `textfit.py` (a line
ending in "…" instead of cut mid-letter), `system_theme.py` (the computer's light/dark setting),
`access_code.py` (`AccessCodeBox`: the access-code field with **Colar**, **Mostrar** and **Testar**,
used by the welcome guide, Configurações and **Corrigir código agora**; it keeps only the code from
what was pasted, gives a gentle hint for a code of the other service, and checks it by itself).

## Templates and Minhas variáveis

- **A template** is JSON (`documents/templates/schema.py`): a name, options and a list of sections,
  each with a kind (`title`, `text`, `ingredients`…), its text and its style. `clean_template`
  validates everything that is loaded or saved. The built-in **Modelo Padrão** lives in code
  (`builtins.py`); her templates are files in `templates/` (`library.py`).
- **Built-in words** (`{titulo}`, `{receita}`, `{canal}`, `{link}`, `{ingredientes}`,
  `{ingredientes_linha}`, `{autor}`, `{perfil}`…) are filled by `documents/template.py`. A line
  whose optional word is empty (no profile, say) is left out, so no half sentences. 3.23 added
  `{dia_semana}`, `{mes}`, `{ano}` and `{total_ingredientes}` (`template.newer_values`); they are
  `NEW_WORDS`, so a variable she made earlier with one of those names keeps winning
  (`variables.NEWER_WORDS`), and new variables can't take them.
- **Colors and the thin line.** `COLORS` is a curated list of Portuguese-named colors, each at
  least 5.6:1 on white paper; any other 6-digit color is kept too (`HEX_COLOR`, shown as *Sua cor*,
  with a gentle warning below 4.5:1, `contrast_on_white`). The editor shows them as squares
  (`ui/templates/swatches.ColorSwatches`, with **Outra cor…** using the system color picker). A
  section's `divider: true` adds a `divider` paragraph after it: a paragraph bottom border in Word
  (`writer.add_divider`, which Word and Google Docs both draw) and a thin line in the preview. Off,
  the key is not saved, so older templates and the Modelo Padrão stay byte-for-byte the same.
- **Minhas variáveis** (`documents/variables.py`): her own `{words}`, each with one or more options
  and a mode: `bag` (every option once before any repeats, never the same twice in a row), `random`
  or `order`. Which option comes next lives in `variaveis-estado.json`; previews never move it
  forward, only real documents do. An optional `fallback` (*Se ficar em branco, escrever*) is used
  when the chosen option comes out empty, instead of leaving the line out; **Testar** shows the
  next three without moving anything (`VariableLibrary.upcoming`), and **Duplicar** makes
  `name_copia` (`copy_name`).
- **Nesting.** An option may use other variables and built-in words (`"Hoje tem {receita}!"`), up
  to `MAX_NESTING` levels. A variable that comes back to itself is left blank there. `{ingredientes}`
  and `{preparo}` stand on their own lines, so inside an option they stay as typed.
- **Bundling** (`TemplateLibrary.bundle` / `adopt`). Every saved template carries the definitions of
  the variables it uses, nested ones included, under `variaveis`. A template sent to someone else,
  or brought back from a backup, works as it did. Opening one adds the variables she doesn't have
  yet. Hers always win, and one she deleted on purpose never comes back. The Modelo Padrão ships
  with its own starter variables this way.

## Files in the user-data folder

`config.store.app_home()`: `%APPDATA%\EsquematizadorReceitas` on Windows,
`~/.config/EsquematizadorReceitas` elsewhere. `ESQUEMATIZADOR_HOME` points it somewhere else for
development. Installs, updates and uninstalls never touch it.

| Path | What |
|---|---|
| `config.json` | settings and keys (versioned, `CONFIG_VERSION`; older files are migrated, damaged ones kept aside) |
| `days/<YYYY-MM-DD>.json` | the recipes of each day; a damaged entry is set aside, the rest loads |
| `indice/<YYYY-MM-DD>.json` | a small summary of each day (rebuilt whenever the day file changes) for search, statistics and "Você já fez esta receita" (`storage/index.py`) |
| `templates/` | her document templates (the built-in one lives in code) |
| `variables.json`, `variaveis-estado.json` | Minhas variáveis and which option comes next |
| `copia.json` | when the weekly backup last ran, where it went and whether the last try failed |
| `Cópias de segurança/` | the weekly copies when there is no Google Drive folder and she chose none |
| `drafts/`, `cleared/`, `cleared-archive/` | the paste box draft and the **Limpar lista** undo copies |
| `thumbs/` | video thumbnails (old ones pruned) |
| `componentes/` | yt-dlp and Deno for listening to videos (on Windows in `%LOCALAPPDATA%`) |
| `audio-temp/` | audio being transcribed (removed afterwards and at start-up) |
| `document-backups/` | the previous version of every document **Atualizar documento** changed |
| `area-de-transferencia.json` | a fingerprint of the last clipboard text seen (never the text) and the links she turned down |
| `onboarding.json`, `update-state.json`, `limite-diario.json`, `lembrete.json` | small remembered states |
| `drive-token.json` | Google Drive sign-in (API mode only) |
| `runtime.log`, `startup.log` | technical details for someone helping her (never shown raw; `runtime.log` is rotated at 500 KB) |
| `app.lock` | the single-instance lock |
| (update cache) | downloaded updates and the installer log, in the per-user *cache* folder (`%LOCALAPPDATA%\EsquematizadorReceitas\Atualizacao`, `~/Library/Caches/…`, `~/.cache/…`), removed at the next start |

Every write is atomic (`storage.files.atomic_json` / `atomic_text`: temporary file, flush, replace,
with a few retries when an antivirus or sync tool holds the file for a moment).
`atomic_json_if_changed` skips the write when the file already holds exactly that text.

## Keys and the weekly backup

- **Keys** (`system/secrets.py`; on screen they are *códigos de acesso*). On Windows the YouTube and Groq keys are encrypted with Windows'
  own DPAPI (`CryptProtectData`, with an app-specific entropy) before they reach `config.json`. Only
  the same Windows user on the same computer can read them back. Keys saved by older versions are
  protected on the next start. On macOS and Linux the file is readable only by her user.
  `YOUTUBE_API_KEY` / `GROQ_API_KEY` environment variables override saved keys for development
  and are never written.
- **Backup** (`storage/backup.py`, `ui/backup.py`). Once a week, a `.zip` with what exists only
  inside the app: settings without the keys or the Drive sign-in, templates, Minhas variáveis and a
  light summary of every day. The documents themselves are not copied. It goes to the folder she
  chose; else, when the Google Drive folder is set up, to its separate `_Backup Esquematizador`
  subfolder (never loose among her recipes); else to `Cópias de segurança/` here. The zip is built
  in the app's folder first and then moved into place, so Drive never syncs half a file; the newest
  copies are kept. **Trazer minhas coisas de volta** checks the whole copy first and then only
  *adds*: nothing already on this computer is replaced.

## Updates

`ui/updates.py` checks GitHub quietly at start-up (at most every 20 hours) and shows
**Atualização encontrada** with the changelog notes. `update/installer.py` downloads the file for
how this copy was installed (`install_kind()`) into the per-user cache. Nothing changes until the
download has the published size, starts like the right kind of file, matches `SHA256SUMS.txt` and,
on Windows, carries no broken signature.

- **Windows: the visible Inno Setup flow.** The installer is opened the normal Windows way (a
  visible window, `os.startfile`) with `/SP- /UPDATE=1 /NORESTART /RELAUNCH=1 /LOG=…`. The script
  (`installer/windows/esquematizador.iss`) skips the first-install pages, so she sees *Pronto para
  atualizar* and clicks **Instalar** herself. Setup closes the app, upgrades in place (fixed
  `AppId`) and reopens it. If it fails, Setup rolls back and reopens the old version with
  `--update-failed`; if she cancels, with `--update-cancelled`. Either way the app explains it
  calmly. No silent switches, no scripts, no hidden shells: those are what antivirus programs flag
  (`tests/test_native_updates.py`).
- **AppImage and macOS.** The file or `.app` is swapped in Python with a rollback copy; the
  launcher starts the new version after this one has closed.
- Copies run from source don't update themselves; the app points to the download page.

## Errors in plain Portuguese

Code raises `AppError(kind)` or `ServiceError(kind)`. `errors.describe(kind)` returns the
**O que aconteceu / Por que isso costuma acontecer / O que tentar agora** text and the buttons that
make sense (`RETRY`, `OPEN_SETTINGS`…). The actions in `errors.FIXES` (`RECONNECT_DRIVE`,
`FIX_YOUTUBE`/`FIX_GROQ`, `CHOOSE_FOLDER`, `CHOOSE_DRIVE_FOLDER`) repair the problem right there:
the window closes, the fix runs (`ui/fixes.py`) and, once it worked, the step that failed runs again
(the `RETRY` callback is handed to the fix). `ui/feedback.show_error` shows it; technical details stay
behind a "Mostrar detalhes técnicos" link and in `runtime.log`. **Copiar detalhes** (always on the
listening problems) copies `errors.support_report`: the version, the system, the yt-dlp version
and the reason, passed through `errors.private_free`, which removes links (they carry the IP),
user folders, e-mail addresses and anything shaped like a key. `tests/test_plain_language.py`
fails on jargon in user-facing strings (*chave*, *token*, *backup*, *upload*, *cache*…). The exact
English name of a button on another site is allowed when wrapped in `texts.on_site('Create API Key')`
(or the wizard's `clicks([...])`), so the guide can say exactly what to click.

## Looks: theme, motion and how Windows paints

- **Theme.** `ui/theme/palette.py` has the light, dark and high-contrast palettes; `tests/test_contrast.py` computes the WCAG ratio of every text/background pair in every
  palette (4.5:1, 7:1 for text in high contrast). Text, backgrounds and
  status colours never depend on the accent. Buttons come from one helper (`_button_style`): `Primary`, `Danger` (a
  destructive choice in a question), `Ghost`, `Chip`, `Link`, `Tip` (the small "?"), each also in a
  `Card` version for card surfaces. `style()` rebuilds every ttk style when the theme or text size
  changes. Rounded cards, fields, buttons and switches are Pillow images used as 9-slice ttk
  elements, drawn once per theme (`_box` caches them, and the drawings are reused when switching
  back). Saving Configurações without a change to the look doesn't restyle anything.
- **Title bar.** On Windows 10/11 the dark theme also darkens the title bar Windows draws
  (`compositor.dark_frame`: `DWMWA_USE_IMMERSIVE_DARK_MODE`, 20, or 19 on 1809–1909). It is set
  on `<Map>` while a window is still cloaked, and for every open window after `style()`, with a
  `SetWindowPos(SWP_FRAMECHANGED)` so a visible bar is redrawn at once.
- **Spacing.** One scale, `SPACE` in `ui/theme/widgets.py` (4 / 8 / 12 / 16 / 24 / 32), used
  through `app.space('md')`.
- **Large text and small screens.** Text in cards wraps to the card (`textfit.wrap_with`), the
  header's buttons drop their words for just the icon when the window is too narrow for them
  (`HeaderMixin.fit_header`), and the template tour's **Fechar** moves to its own line instead of
  being cut. **Buttons before words** (3.24): in a row where a text sits beside buttons, the
  buttons are packed first and the text last with `fill='x', expand=True` and `wrap_with`, because
  Tk's packer shrinks the last-packed widgets when room runs out: the words wrap, the buttons stay
  whole (the paste card's hint, the summary, the access-code row, the listening pieces' status,
  the recipe's note). Grids of word buttons measure their widest button before choosing how many
  columns fit (`templates/layout.lay_chips`). `tests/gui_nothing_cut.py` walks every screen at the
  largest text size (1024×708 at 100 %, 1366×728 at 150 %) and fails if any button, switch or
  one-line label is narrower or shorter than its own words. Rounded canvas shapes (wizard diagram, tour highlight) use `charts.rounded_points`
  and arcs.
- **One arrow.** Every arrow is `assets._chevron`, one drawing turned four ways, 16 px at 100 %, never
  a typed character. Buttons get it from their style, so it follows the theme, fades when disabled
  and keeps its spacing by itself: `Down.*` opens something right below (**Mais opções**, the date,
  **+ Adicionar**), `Next.*` goes to another place in the program, `Out.*` opens the browser
  (`ElementsMixin._pointing_style`). Selectors and the number box use the same one.
  `tests/test_one_arrow.py` fails if an arrow is typed on a control or a system menu comes back.
- **Resting cards.** Cards have a soft edge under them, part of the same picture (so it costs nothing
  to paint), a little deeper under the pointer; high contrast has none. A scrollbar's thumb is
  invisible while everything fits, and its place stays, so nothing moves.
- **Motion** (`ui/motion.py`). One shared timer runs only while something moves. What may move:
  canvas items and the small toast (windows appear at once). Most tweens last 120–240 ms.
  With **Menos animação** everything happens at once.
- **How Windows paints Tk.** Every widget is a native window that Windows paints on its own, so
  anything that moves or resizes a container full of controls repaints all of them, one by one.
  The rules that follow from it:
  - **No height or slide animations** of cards, pages or panels: they appear at once.
  - **Every window opens the same way** (`ui/present.py`, `system/compositor.py`), so that nothing
    is ever seen moving into place. Measured on Windows before 3.19, a window was shown while it was
    still being arranged, and Windows then built its frame *again* when its owner changed.
    1. `present.prepare(app, w)` right after creating the `Toplevel`: out of sight, and nothing can
       put it on the screen.
    2. Everything that shapes its frame: title, `transient`, `resizable`, `minsize`, and its size and
       place (`window_size.centre`, or `window_size.apply` for a remembered one, maximised or not).
       **None of these may change later**: `transient()`, `resizable()` and `-toolwindow` make
       Windows destroy and rebuild the frame, which blinks. `modal.belong_to` only sets an owner
       that really is another one.
    3. `present.stage(w)` (optional, for big windows): the window opens for real, at its final size,
       maximised if it should be, but *cloaked* (`DwmSetWindowAttribute(DWMWA_CLOAK)`): laid out and
       painted like any other, just not shown. What is built from here on wraps to the real width.
       macOS and Linux use `-alpha 0` (or a plain withdrawn window) instead. Windows doesn't: a
       window that was ever see-through stays "layered", which slows every later repaint.
    4. `present.present(app, w)`: lays everything out until it stops changing, runs every re-wrap
       still waiting (`steady.flush`), and uncloaks: one frame, finished, with nothing left to do.

    Modal grabs come after `present`. A safety timer shows any window that was prepared but never
    presented, so an error while building it can't leave it invisible. Windows that belong to a
    cloaked window are cloaked with it, so `present` shows the owner first.
  - **Build only what is looked at.** Configurações builds a section the first time it is chosen
    (`SideNav.add(..., build=)`), and saving leaves the settings of unbuilt sections alone. Modelos
    builds **Aparência** when it is chosen or 0.7 s after opening, out of sight (`ensure_look`).
  - **Text never decides the width it wraps to.** A label wrapped to its column, in a column as wide
    as its labels, chases itself: Modelos took some fifteen full layouts to open maximised. Columns
    that share a window have a fixed share (`steady.fixed_width`, then grid weights), and
    `steady.on_width` runs once per new width: at once the first time, else before the next paint.
  - **Nothing is measured on the screen.** The tour's card is built and measured unplaced, then
    placed once, in its spot (it used to be painted in the corner first). A toast is first placed
    where its slide begins.
  - **Letters Windows must look for.** Tk searches every installed font for a character Segoe UI
    doesn't have: up to a second, frozen. The credit line's heart is drawn (`ui/credit.py`), and ✓
    and the emojis of video titles are made ready in a quiet moment after start-up
    (`system/fonts.py`, `launcher.ready_symbols`).
  - **Batched repaints** (`ui/redraw.py`). `with batched(widget):` around a burst of changes sends
    `WM_SETREDRAW` off, lets Tk apply and lay out everything, then turns painting back on and calls
    `RedrawWindow` once. It is used for switching parts in Modelos, opening a template, switching
    Configurações pages and variables, opening or closing the review panel, restyling, and
    maximising or restoring a window (`calm_resize`). Nested blocks pause once, and a window still
    out of sight isn't held at all (it is painted once anyway). Painting always comes back, even after an error or if the window closed inside the block. Everywhere but
    Windows it simply runs the block.
  - **Change in place, don't rebuild.** Lists reuse their rows (`RowList.set_items` / `set_item`,
    `RecipeList.sync`) and only repaint rows whose colours changed; labels are reconfigured only
    when their text differs (`layout/content._text`); a panel is gridded again only if its place
    changed (`_grid`).
  - **Cheap boxes.** Rounded boxes use a 200 px middle tile, because ttk fills a box by copying that
    tile over and over (a 48 px tile made every scroll step about a third slower). Things one line
    tall (buttons, fields, badges) use a tile as wide but only `LINE_MIDDLE` tall: in 3.25 that,
    and keeping only the small drawings between themes, took the program from 162 to 95 MB.
  - **Fonts stay open** (`StylesMixin._keep_fonts_open`). Tk drops a font with the last widget that
    uses it, and every plain label starts with the standard font before it is given ours: without a
    widget holding it, each row of a menu or a list opened the font again (1.4 ms instead of 0.01).
  - **Scrolling.** The mouse wheel moves three lines per notch and adds quick bursts up into one
    scroll; the recipe list follows a window resize once it settles.
  - **The program's icon** is one drawing, `ui/app_icon.py`: a recipe card with a heart, on a 16 × 16
    board, with a simpler version up to 24 px and sides that always fall on whole pixels. Its two
    colours are the main button's (`accent`, `accent_ink`). `scripts/make_icon.py` writes the files
    from it in the light theme's colours (`.ico`, `.icns`, PNGs, the installer's pictures) and the
    site's (`favicon.svg` and the `i-mark` symbol, in the site's own `--plum` and `--accent-ink`).
    Change the drawing and run the script; never edit the files by hand.
  - **Icons on windows** (`WidgetsMixin.install_icon`, `recolor_icon`). While the program runs, the
    icon has the colours of the theme in use. The pictures are small (64 px at most, 128 on sharp
    screens) and repainted in place, so logos inside the windows follow by themselves; the same
    colours draw nothing again. On Windows, `system.desktop.set_windows_icon` makes each window's two
    icons at exactly the sizes the screen uses (20 and 40 px at 125 %, 24 and 48 at 150 %), so nothing
    is stretched; each look is made once and shared. The shortcut, and a pinned button while the
    program is closed, show the installed file's colours: Windows reads those from the program itself.
  - `tests/gui_window_opening.py` opens every window and fails if anything changes after it is
    visible, if the tour or a toast is placed twice, or if Configurações goes over its budget;
    `gui_render_budget.py`, `gui_atomic_windows.py` and `gui_view_switches.py` count the rest.
- **The budget: never redraw images per frame.** Anything that animates is a canvas shape moved
  with `move`/`coords`/`itemconfigure` (progress bar, spinner): a fixed set of shapes, one timer, no images made while
  it runs, and nothing left running when it is hidden or on close (`tests/gui_elevation.py` checks
  the count, that it never grows and the time per frame).
  `tests/gui_responsive.py` runs a heavy batch and fails if the window's heartbeat gets late or the
  cards are redrawn too often; `tests/gui_layout_settles.py` fails if a window keeps resizing itself
  (wrap length ↔ size feedback loops; `steady.py` breaks them).
- **A short window for the text size** (scaled with the screen and the text size): below
  `layout/content.TIGHT_ROOM` the review panel's spacing tightens and **Abrir vídeo** moves beside
  the recipe's name (the channel's row steps aside); below `FULL_WIDTH_ROOM` the recipe being
  reviewed also takes the whole width (the compact layout, with **‹ Lista**). When both hold and a
  recipe is open (3.24), the search summary steps aside until **‹ Lista** and the progress card
  keeps one slim line with **Pausar** (`ContentMixin.slim_progress`). The ingredients box
  keeps at least five lines, measured in its own letters, at 1024×768 and 1366×768 at any text size
  (`tests/gui_review_room.py`).

## Types, docstrings and lazy imports

- **The whole package is checked by mypy** in CI with `disallow_untyped_defs` (`[tool.mypy]` in
  `pyproject.toml`). Window parts are typed through `ui/state.py`. A mixin inherits from `AppBase`,
  which is the `AppState` class while type checking and a plain `object` at run time, so it never
  replaces the real methods. `AppState` declares the window's shared attributes and the methods
  mixins call on each other. A helper that takes the whole window gets `window(self)`. The template
  editor does the same with `templates/base.EditorBase`. When a mixin needs something new from
  another one, declare it in `AppState`. Prefer real types for data; widgets that are only packed
  or configured may be `Any`.
- **Python** 3.11 is the oldest supported; CI also runs 3.12 (shipped) and 3.14.
- **Docstrings.** Public modules, classes and functions have them (ruff `D1` rules; the mixins'
  event handlers are exempt). Comments say *why*, not what.
- **Lazy imports.** Heavy libraries load when first needed, not at start-up: python-docx when a Word
  file is made or read, requests at the first network call. Modules that tests reach as
  `module.requests` set `__getattr__ = requests_attribute` (`system/lazy.py`).

## How to…

**Add a setting.** Add its default to `config/defaults.py` (the type of the default is the type it
must have), bounds or choices to `config/schema.py` if any, a control in the right tab under
`ui/settings/` with the `form.py` builders, and a test in `tests/test_config.py`. Unknown or invalid
saved values fall back to the default with a calm notice. If changing it should restyle the
window, add it to `LOOK_KEYS` in `ui/settings/window.py`.

**Add a screen or dialog.** Follow *Every window opens the same way* above: create the
`tk.Toplevel`, call `present.prepare(app, window)` on the next line, set its title, owner and size,
build it, and finish with `present.present(app, window)` (`tests/test_window_opening.py` fails
otherwise). Small questions start from `feedback._dialog` / `_show_centered`. Build it with
`app.card()`, the named fonts and `app.space()`, and make it modal with `modal.run_modal` or
`theme.safe_grab`. Long work goes through `run_in_background`. Wrap bursts of changes in
`redraw.batched`. Extend a `tests/gui_*.py` script (or add one) that opens it at a small window
size.

**Add a problem kind.** Add an entry to `errors.py` with the three parts and the actions, raise
`AppError('your_kind')`, and add a case to `tests/test_plain_language.py` if it has new wording.

**Add a built-in word.** Add it to `WILDCARDS` in `documents/templates/schema.py` (with the help
text the editor shows), fill it in `documents/template.values_for`, and add it to
`SAMPLE_RECIPE` so the editor's preview shows it.

**Release.** See *Releasing a new version* in the [README](README.md#releasing-a-new-version) and
the manual checklist in [`docs/TESTING.md`](docs/TESTING.md).

**Add a test.** See [`tests/README.md`](tests/README.md).
