"""The Settings window: everyday choices first, technical ones last.

The side navigation, the window itself and saving; each page is built by a ``tab_*`` function."""

import os
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import ttk
from typing import Any

from receitas.config.validation import NAME_REQUIRED, SetupError, save_configuration
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback, present, scrolling, window_size
from receitas.ui.redraw import batched
from receitas.ui.settings.form import SettingsPage, form_helpers
from receitas.ui.settings.tabs_about import tab_credits
from receitas.ui.settings.tabs_ai import tab_advanced, tab_ai
from receitas.ui.settings.tabs_connections import tab_drive, tab_keys, tab_updates
from receitas.ui.settings.tabs_everyday import tab_appearance, tab_documents, tab_routine
from receitas.ui.state import AppBase, window
from receitas.ui.steady import on_width
from receitas.ui.theme import safe_grab

TABS = [
    ('routine', 'Rotina'),
    ('documents', 'Documentos'),
    ('appearance', 'Aparência'),
    ('keys', 'Códigos de acesso'),
    ('drive', 'Google Drive'),
    ('updates', 'Atualizações'),
    ('ai', 'Inteligência artificial'),
    ('advanced', 'Avançado'),
    ('credits', 'Créditos'),
]


# The settings that change how the whole window looks (saving others doesn't restyle it).
LOOK_KEYS = ('theme', 'font_size', 'high_contrast', 'seasonal_themes_off')


class SideNav(ttk.Frame):
    """A calm vertical list of sections (instead of crowded tabs).

    Each section is built the first time it is shown, not when the window opens: eight of the nine
    are usually never looked at, and they were most of the wait."""

    def __init__(self, parent: tk.Misc, app: Any) -> None:
        super().__init__(parent)
        self.app = app
        self.buttons: list[ttk.Button] = []
        self.pages: list[ttk.Frame] = []
        self.labels: list[str] = []
        self.builders: dict[int, Callable[[], object]] = {}  # the sections not built yet
        self.current: int | None = None
        self.host = ttk.Frame(parent)

    def add(self, page: ttk.Frame, text: str, build: Callable[[], object] | None = None) -> None:
        """One more section; ``build`` fills its page the first time it is shown."""
        index = len(self.pages)
        b = ttk.Button(self, text=text, style='Nav.TButton', command=lambda: self.select(index))
        b.pack(fill='x', pady=(0, self.app.px(2)))
        self.buttons.append(b)
        self.pages.append(page)
        self.labels.append(text)
        if build is not None:
            self.builders[index] = build

    def select(self, index: int | None = None) -> int:
        """Show a section by index; without arguments, return the current section index."""
        if index is None:
            return self.current or 0
        if index == self.current:
            return index
        with batched(self.host.winfo_toplevel()):  # one repaint on Windows
            return self._select(index)

    def _select(self, index: int) -> int:
        build = self.builders.pop(index, None)
        if build is not None:
            build()
        previous, self.current = self.current, index
        # Only what changes is touched (two buttons, two pages): restyling every button and
        # packing the page again made Windows repaint the whole window on each click.
        if previous is not None:
            self.buttons[previous].configure(style='Nav.TButton')
            self.pages[previous].pack_forget()
        self.buttons[index].configure(style='NavActive.TButton')
        # Shown at once: sliding a whole section moved every control in it on each frame, which
        # Windows repaints one by one (it stuttered there).
        self.pages[index].pack(fill='both', expand=True)
        return index

    def built(self) -> list[int]:
        """The sections built so far (for tests)."""
        return [i for i in range(len(self.pages)) if i not in self.builders]

    def tab(self, index: int, _option: str = 'text') -> str:
        """ttk.Notebook-style access to a tab's label (only the text is kept)."""
        return self.labels[index]


TAB_BUILDERS = {
    'routine': tab_routine,
    'documents': tab_documents,
    'appearance': tab_appearance,
    'keys': tab_keys,
    'drive': tab_drive,
    'updates': tab_updates,
    'ai': tab_ai,
    'advanced': tab_advanced,
    'credits': tab_credits,
}
TAB_KEYS = [key for key, _ in TABS]
assert list(TAB_BUILDERS) == TAB_KEYS


class SettingsMixin(AppBase):
    """Configurações; mixed into ``App``."""

    settings_tabs: SideNav  # exists once the window has been opened

    def settings_window(self, tab: str | None = None) -> None:
        if self.busy:
            return
        if getattr(self, 'intro_dialog', None) and self.intro_dialog.winfo_exists():
            self.intro_dialog.lift()
            return
        if getattr(self, 'settings_dialog', None) and self.settings_dialog.winfo_exists():
            self.settings_dialog.lift()
            if tab is not None:
                self.settings_tabs.select(TAB_KEYS.index(tab))
            return
        px = self.px
        c = self.colors
        w = tk.Toplevel(self.root)
        self.settings_dialog = w
        present.prepare(self, w)  # out of sight until it is complete
        w.title('Configurações')
        w.configure(bg=c['bg'])
        width = min(px(980), self.root.winfo_screenwidth() - 60)
        height = min(px(780), self.root.winfo_screenheight() - 80)
        w.transient(self.root)
        window_size.centre(w, self.root, width, height)
        w.minsize(min(px(720), width), min(px(520), height))
        present.stage(w)  # at its real size already: everything below is laid out once
        outer = ttk.Frame(w, padding=self.space('xl'))
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='Configurações', style='Title.TLabel').pack(anchor='w', pady=(0, px(12)))
        buttons = ttk.Frame(outer)
        buttons.pack(side='bottom', fill='x', pady=(px(14), 0))
        middle = ttk.Frame(outer)
        middle.pack(fill='both', expand=True)
        tabs = SideNav(middle, self)
        tabs.pack(side='left', fill='y', padx=(0, px(18)))
        tabs.host.pack(side='left', fill='both', expand=True)
        self.settings_tabs = tabs
        vals: dict[str, Any] = {}
        self.settings_form_vals = vals  # the fields of the sections built so far (tests read them)
        form = form_helpers(self, w, px(560), vals)
        extras: dict[str, Any] = {}

        def build_section(key: str, shell: ttk.Frame) -> None:
            canvas = tk.Canvas(shell, bg=c['surface'], highlightthickness=0, width=1, height=1)
            bar = ttk.Scrollbar(
                shell, orient='vertical', command=canvas.yview, style='Surface.Vertical.TScrollbar'
            )
            bar.pack(side='right', fill='y')
            canvas.pack(side='left', fill='both', expand=True)
            canvas.configure(yscrollcommand=bar.set)
            # The texts inside wrap to this page's width (form.rewrap), known before it is shown.
            width = tabs.host.winfo_width() - 2 * px(4) - bar.winfo_reqwidth()
            if width > 1:
                form.wrap = width - px(60)
            content = SettingsPage(canvas, style='Surface.TFrame', padding=(px(22), px(18), px(22), px(20)))
            item = canvas.create_window((0, 0), window=content, anchor='nw', width=max(0, width))
            content.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))

            def fit(width: int) -> None:
                canvas.itemconfigure(item, width=width)
                form.rewrap(content, width)

            scrolling.register(canvas, px(24))  # the wheel works anywhere on the page, even on new rows
            extras.update(TAB_BUILDERS[key](self, form, content) or {})
            on_width(canvas, fit)  # only a new width re-wraps the texts, once per drawing pass

        for key, label in TABS:
            shell = self.card(tabs.host, 'Card.TFrame', padding=px(4))
            tabs.add(shell, label, build=partial(build_section, key, shell))
        w.update_idletasks()  # how wide a section is, before the first one is built
        tabs.select(TAB_KEYS.index(tab) if tab in TAB_KEYS else 0)

        def save() -> None:
            settings = dict(self.settings)
            settings.update({k: v.get() for k, v in vals.items() if k in settings})
            # A section she never opened was never built: its settings stay as they are.
            if 'prompt' in extras:
                settings['prompt'] = extras['prompt'].get('1.0', 'end-1c')
            if 'modevar' in extras:
                reading = extras['modevar'].get()
                settings.update(cleanup_pass=reading == 'audit', double_check=reading == 'double')
            if not settings['output'].strip():
                feedback.choose(
                    window(self),
                    'Falta a pasta',
                    'Escolha a pasta onde os documentos vão ficar (aba Rotina).',
                    [('Entendi', True, 'primary')],
                )
                return
            if not settings['author'].strip():
                tabs.select(TAB_KEYS.index('appearance'))
                feedback.choose(
                    window(self), 'Falta o seu nome', NAME_REQUIRED, [('Entendi', True, 'primary')]
                )
                return
            if not settings['prompt'].strip():
                feedback.choose(
                    window(self),
                    'Confira a aba Avançado',
                    'As instruções da leitura não podem ficar vazias. '
                    'Se tiver dúvida, clique em "Voltar instruções ao padrão".',
                    [('Entendi', True, 'primary')],
                )
                return
            if settings['open_folder_when_ready'] != self.settings.get('open_folder_when_ready'):
                settings['open_folder_asked'] = True  # changing it here is her answer: no question later
            keys = {
                k: (vals[k].get() if k in vals else self.keys.get(k) or '').strip()
                for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY')
            }
            looks_before = {k: self.settings.get(k) for k in LOOK_KEYS}
            listen_mode = vals.get('_listen_mode')
            if listen_mode is not None and listen_mode.get() != getattr(listen_mode, 'initial', None):
                # Choosing the option here is her answer: no question later.
                settings['auto_transcribe_audio'] = listen_mode.get() == 'listen'
                settings['audio_consent_asked'] = True
            try:
                save_configuration(self, settings, keys)
            except SetupError as exc:
                feedback.choose(
                    window(self), 'Confira os dados', str(exc), [('Entendi', True, 'primary')], icon='alert'
                )
                return
            except OSError as exc:
                diagnostic(self.home, exc, 'configurações')
                feedback.show_error(window(self), 'disk')
                return
            w.destroy()
            self.thumbs.enabled = settings['show_thumbnails'] and not os.environ.get('ESQUEMATIZADOR_OFFLINE')
            if self.thumbs.enabled:
                self.thumbs.failed.clear()
            if any(self.settings.get(k) != looks_before[k] for k in LOOK_KEYS):
                self.style()  # colours or letter size changed: the whole window is restyled
                self.refit_layout()  # a larger text may need the roomier review layout
                self.show_season()
            else:
                self.refresh()  # same look: only what other settings show (name, thumbnails)
                self.update_view()
            self.update_mode()
            self.adjust_access_size()
            self.toast('Configurações salvas ✓')

        ttk.Button(buttons, text='Salvar configurações', style='Primary.TButton', command=save).pack(
            side='right'
        )
        ttk.Button(buttons, text='Cancelar', style='Ghost.TButton', command=w.destroy).pack(
            side='right', padx=(0, px(8))
        )
        w.bind('<Escape>', lambda e: w.destroy())
        present.present(self, w)  # appears complete, in one frame
        safe_grab(w)
