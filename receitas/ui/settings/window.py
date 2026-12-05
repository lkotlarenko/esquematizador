"""The Settings window: everyday choices first, technical ones last.

The side navigation, the window itself and saving; each page is built by a ``tab_*`` function."""

import os
import tkinter as tk
from tkinter import ttk
from typing import Any

from receitas.config.validation import NAME_REQUIRED, SetupError, save_configuration
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback, present, scrolling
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
    ('keys', 'Chaves'),
    ('drive', 'Google Drive'),
    ('updates', 'Atualizações'),
    ('ai', 'Inteligência artificial'),
    ('advanced', 'Avançado'),
    ('credits', 'Créditos'),
]


# The settings that change how the whole window looks (saving others doesn't restyle it).
LOOK_KEYS = ('theme', 'font_size', 'high_contrast', 'seasonal_themes_off')


class SideNav(ttk.Frame):
    """A calm vertical list of sections (instead of crowded tabs)."""

    def __init__(self, parent: tk.Misc, app: Any) -> None:
        super().__init__(parent)
        self.app = app
        self.buttons: list[ttk.Button] = []
        self.pages: list[ttk.Frame] = []
        self.labels: list[str] = []
        self.current = 0
        self.host = ttk.Frame(parent)

    def add(self, page: ttk.Frame, text: str) -> None:
        index = len(self.pages)
        b = ttk.Button(self, text=text, style='Nav.TButton', command=lambda: self.select(index))
        b.pack(fill='x', pady=(0, self.app.px(2)))
        self.buttons.append(b)
        self.pages.append(page)
        self.labels.append(text)
        if index == 0:
            self.select(0)

    def select(self, index: int | None = None) -> int:
        """Show a section by index; without arguments, return the current section index."""
        if index is None:
            return self.current
        with batched(self.host.winfo_toplevel()):  # one repaint on Windows
            return self._select(index)

    def _select(self, index: int) -> int:
        self.current = index
        # Only what changes is touched (two buttons, two pages): restyling every button and
        # packing the page again made Windows repaint the whole window on each click.
        for i, (button, page) in enumerate(zip(self.buttons, self.pages, strict=True)):
            style = 'NavActive.TButton' if i == index else 'Nav.TButton'
            if str(button.cget('style')) != style:
                button.configure(style=style)
            if i != index and page.winfo_manager():
                page.pack_forget()
                page.place_forget()
        # Shown at once: sliding a whole section moved every control in it on each frame, which
        # Windows repaints one by one (it stuttered there).
        if self.pages[index].winfo_manager() != 'pack':
            self.pages[index].pack(fill='both', expand=True)
        return index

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
assert list(TAB_BUILDERS) == [key for key, _ in TABS]


class SettingsMixin(AppBase):
    """Configurações; mixed into ``App``."""

    def settings_window(self, tab: str | None = None) -> None:
        if self.busy:
            return
        if getattr(self, 'intro_dialog', None) and self.intro_dialog.winfo_exists():
            self.intro_dialog.lift()
            return
        if getattr(self, 'settings_dialog', None) and self.settings_dialog.winfo_exists():
            self.settings_dialog.lift()
            return
        px = self.px
        c = self.colors
        w = tk.Toplevel(self.root)
        self.settings_dialog = w
        present.prepare(self, w)  # invisible until every page is built
        w.title('Configurações')
        w.configure(bg=c['bg'])
        width = min(px(980), self.root.winfo_screenwidth() - 60)
        height = min(px(780), self.root.winfo_screenheight() - 80)
        w.geometry(f'{width}x{height}')
        w.minsize(min(px(720), width), min(px(520), height))
        w.resizable(True, True)
        w.transient(self.root)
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
        wrap = px(560)
        pages: dict[str, SettingsPage] = {}
        form: Any = None

        def page(key: str, label: str) -> SettingsPage:
            shell = self.card(tabs.host, 'Card.TFrame', padding=px(4))
            tabs.add(shell, label)
            canvas = tk.Canvas(shell, bg=c['surface'], highlightthickness=0)
            bar = ttk.Scrollbar(
                shell, orient='vertical', command=canvas.yview, style='Surface.Vertical.TScrollbar'
            )
            bar.pack(side='right', fill='y')
            canvas.pack(side='left', fill='both', expand=True)
            canvas.configure(yscrollcommand=bar.set)
            # The texts inside wrap to this page's width (form.rewrap).
            content = SettingsPage(canvas, style='Surface.TFrame', padding=(px(22), px(18), px(22), px(20)))
            item = canvas.create_window((0, 0), window=content, anchor='nw')
            content.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))

            def fit(width: int) -> None:
                canvas.itemconfigure(item, width=width)
                if form is not None:
                    form.rewrap(content, width)

            on_width(canvas, fit)  # only a new width re-wraps the texts, once per drawing pass

            scrolling.register(canvas, px(24))  # the wheel works anywhere on the page, even on new rows
            pages[key] = content
            return content

        for key, label in TABS:
            page(key, label)
        if tab is not None:
            index = next((i for i, (key, _) in enumerate(TABS) if key == tab), None)
            if index is not None:
                tabs.select(index)
        vals: dict[str, Any] = {}
        self.settings_form_vals = vals  # the open window's fields (tests read them)
        form = form_helpers(self, w, wrap, vals)
        extras: dict[str, Any] = {}
        for key, build in TAB_BUILDERS.items():
            extras.update(build(self, form, pages[key]) or {})
        prompt, modevar = extras['prompt'], extras['modevar']

        def save() -> None:
            settings = dict(self.settings)
            settings.update({k: v.get() for k, v in vals.items() if k in settings})
            settings.update(
                prompt=prompt.get('1.0', 'end-1c'),
                cleanup_pass=modevar.get() == 'audit',
                double_check=modevar.get() == 'double',
            )
            if not settings['output'].strip():
                feedback.choose(
                    window(self),
                    'Falta a pasta',
                    'Escolha a pasta onde os documentos vão ficar (aba Rotina).',
                    [('Entendi', True, 'primary')],
                )
                return
            if not settings['author'].strip():
                tabs.select(next(i for i, (key, _) in enumerate(TABS) if key == 'appearance'))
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
            keys = {k: vals[k].get().strip() for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY')}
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
