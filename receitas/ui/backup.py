"""Cópia de segurança in the window: the weekly copy, 'Fazer uma cópia agora' and
'Trazer minhas coisas de volta' (from Configurações → Rotina and from the welcome guide).

All file work runs in the background (``run_in_background``); see ``storage/backup.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog
from typing import Any

from receitas.config.defaults import DEFAULTS
from receitas.config.validation import effective_keys
from receitas.domain.earlier import short_date
from receitas.domain.text import plural
from receitas.errors import OPEN_SETTINGS, RETRY
from receitas.storage.backup import (
    BackupError,
    destination,
    due,
    latest,
    make_backup,
    note_failure,
    restore_backup,
    status,
)
from receitas.storage.recovery import diagnostic
from receitas.system.desktop import open_path
from receitas.ui import feedback
from receitas.ui.background import run_in_background
from receitas.ui.state import AppBase, window

KEY_NAMES = ('YOUTUBE_API_KEY', 'GROQ_API_KEY')

FIRST_CHECK_MS = 20 * 1000  # after start-up, once everything else has settled


class BackupMixin(AppBase):
    """The weekly copy and bringing a copy back."""

    store: Any
    local_keys: dict[str, str]

    def schedule_backup(self) -> None:
        """At start-up: make this week's copy in the background if it is due."""
        self.root.after(FIRST_CHECK_MS, self.backup_if_due)

    def backup_if_due(self) -> None:
        """The weekly copy: silent when it works; one calm note the first time it can't be made
        (Configurações → Rotina shows how it went; she is never reminded at every start)."""
        if getattr(self, 'closed', False) or not self.settings.get('backup_auto', True):
            return
        if not due(self.home):
            return
        settings = dict(self.settings)
        home = self.home

        def done(_path: Any, error: BaseException | None) -> None:
            if error is None:
                return
            diagnostic(home, error, 'cópia de segurança')
            if note_failure(home):
                self.toast(
                    'Não consegui fazer a cópia de segurança desta semana. Veja em Configurações → Rotina.',
                    'info',
                    action=lambda: self.settings_window('routine'),
                    action_label='Ver',
                    duration=10000,
                )

        run_in_background(window(self), lambda: make_backup(home, settings), done)

    def backup_now(self, then: Callable[[Path | None], object] | None = None) -> None:
        """Fazer uma cópia agora."""
        settings = dict(self.settings)
        self.toast('Fazendo a cópia…', 'info')

        def done(path: Any, error: BaseException | None) -> None:
            if error is not None:
                diagnostic(self.home, error, 'cópia de segurança')
                note_failure(self.home)
                feedback.show_error(
                    window(self),
                    'backup_failed',
                    actions={
                        RETRY: lambda: self.backup_now(then),
                        OPEN_SETTINGS: lambda: self.settings_window('routine'),
                    },
                )
            else:
                self.toast(
                    'Cópia feita ✓',
                    action=lambda: self.open_backup_folder(path),
                    action_label='Abrir pasta',
                )
            if then is not None:
                then(None if error else path)

        run_in_background(window(self), lambda: make_backup(self.home, settings), done)

    def backup_summary(self) -> str:
        """One calm line for Configurações → Rotina: when the last copy was made (or what went wrong)."""
        info = status(self.home)
        last, failed = str(info.get('last', '')), str(info.get('failed', ''))
        if failed:
            return (
                f'A última tentativa, em {short_date(failed)}, não deu certo. '
                'Clique em Fazer uma cópia agora para tentar de novo.'
            )
        if last:
            return f'Última cópia: {short_date(last)} ✓'
        return 'Ainda não há nenhuma cópia. A primeira é feita sozinha logo depois de abrir o programa.'

    def open_backups(self) -> None:
        """Abrir pasta das cópias (made now if it doesn't exist yet)."""
        folder = destination(self.settings, self.home)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            open_path(folder)
        except OSError as exc:
            diagnostic(self.home, exc, 'abrir pasta das cópias')
            self.inform('Não consegui abrir a pasta', 'As cópias ficam em:\n\n' + str(folder))

    def open_backup_folder(self, path: Path) -> None:
        """Show the folder that holds the copies."""
        try:
            open_path(Path(path).parent)
        except OSError as exc:
            diagnostic(self.home, exc, 'abrir pasta das cópias')

    def restore_from_file(
        self, path: str | None = None, parent: Any = None, then: Callable[[bool], object] | None = None
    ) -> None:
        """Trazer minhas coisas de volta: choose a copy and bring in what this computer lacks."""
        if self.busy:
            self.toast('Espere a busca terminar para trazer as suas coisas de volta.', 'info')
            return
        if path is None:
            suggestion = latest(self.settings, self.home)
            path = (
                filedialog.askopenfilename(
                    parent=parent or self.root,
                    title='Escolha a cópia do Esquematizador',
                    initialdir=str(suggestion.parent) if suggestion else str(Path.home()),
                    filetypes=[('Cópia do Esquematizador', '*.zip'), ('Todos os arquivos', '*.*')],
                )
                or None
            )
            if not path:
                return
        chosen = str(path)

        def done(added: Any, error: BaseException | None) -> None:
            if error is not None:
                if not isinstance(error, BackupError):
                    diagnostic(self.home, error, 'trazer cópia')
                feedback.show_error(window(self), getattr(error, 'kind', 'backup_damaged'))
                if then is not None:
                    then(False)
                return
            self.reload_after_restore()
            parts = []
            if added['days']:
                parts.append(f'{plural(added["days"], "dia")} de receitas')
            elif added['recipes']:
                parts.append(plural(added['recipes'], 'receita'))
            if added['templates']:
                parts.append(f'{plural(added["templates"], "modelo")}')
            if added['variables']:
                parts.append(plural(added['variables'], 'variável', 'variáveis'))
            if added['settings']:
                parts.append('as suas configurações')
            keys_missing = not all(self.keys.get(k) for k in KEY_NAMES)
            self.toast(
                (
                    'Trouxe de volta '
                    + ', '.join(parts)
                    + ' ✓'
                    + (
                        ' Os códigos de acesso do YouTube e da Groq precisam ser colados de novo.'
                        if keys_missing
                        else ''
                    )
                )
                if parts
                else 'Tudo o que estava na cópia já está neste computador ✓',
                duration=12000,
            )
            if then is not None:
                then(True)

        run_in_background(window(self), lambda: restore_backup(self.home, chosen, DEFAULTS), done)

    def reload_after_restore(self) -> None:
        """Read the settings and today's list again after a copy was brought back."""
        notices: list[str] = []
        try:
            self.settings, self.local_keys, _ = self.store.load(notices)
        except OSError as exc:
            diagnostic(self.home, exc, 'trazer cópia')
            return
        self.keys = effective_keys(self.local_keys)
        self.style()  # the theme and text size may have come back too
        self.load_day()
        self.refresh()
        self.update_view()
