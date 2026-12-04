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
from receitas.storage.backup import BackupError, due, latest, make_backup, restore_backup
from receitas.storage.recovery import diagnostic
from receitas.system.desktop import open_path
from receitas.ui.background import run_in_background
from receitas.ui.state import AppBase, window

FIRST_CHECK_MS = 20 * 1000  # after start-up, once everything else has settled


class BackupMixin(AppBase):
    """The weekly copy and bringing a copy back."""

    store: Any
    local_keys: dict[str, str]

    def schedule_backup(self) -> None:
        """At start-up: make this week's copy in the background if it is due."""
        self.root.after(FIRST_CHECK_MS, self.backup_if_due)

    def backup_if_due(self) -> None:
        """The weekly copy (silent when it works; one calm note when it can't be made)."""
        if getattr(self, 'closed', False) or not self.settings.get('backup_auto', True):
            return
        if not due(self.home) or not any((self.home / 'days').glob('*.json')):
            return
        settings = dict(self.settings)

        def done(_path: Any, error: BaseException | None) -> None:
            if error is not None:
                diagnostic(self.home, error, 'cópia de segurança')
                self.toast(
                    'Não consegui fazer a cópia de segurança desta semana. Confira a pasta das cópias em '
                    'Configurações → Rotina.',
                    'info',
                    duration=10000,
                )

        run_in_background(window(self), lambda: make_backup(self.home, settings), done)

    def backup_now(self, then: Callable[[Path | None], object] | None = None) -> None:
        """Fazer uma cópia agora."""
        settings = dict(self.settings)
        self.toast('Fazendo a cópia…', 'info')

        def done(path: Any, error: BaseException | None) -> None:
            if error is not None:
                diagnostic(self.home, error, 'cópia de segurança')
                self.inform(
                    'Não consegui fazer a cópia',
                    'O que aconteceu: a cópia não pôde ser gravada.\n\n'
                    'Por que isso costuma acontecer: a pasta escolhida não existe mais, está sem espaço ou '
                    'é só para leitura.\n\n'
                    'O que tentar agora: escolha outra pasta para as cópias em Configurações → Rotina e '
                    'tente de novo.',
                    icon='alert',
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
            suggestion = latest(self.settings)
            path = filedialog.askopenfilename(
                parent=parent or self.root,
                title='Escolha a cópia do Esquematizador',
                initialdir=str(suggestion.parent) if suggestion else str(Path.home()),
                filetypes=[('Cópia do Esquematizador', '*.zip'), ('Todos os arquivos', '*.*')],
            )
            if not path:
                return
        chosen = str(path)

        def done(added: Any, error: BaseException | None) -> None:
            if error is not None:
                if not isinstance(error, BackupError):
                    diagnostic(self.home, error, 'trazer cópia')
                self.inform(
                    'Não deu para usar este arquivo',
                    'O que aconteceu: '
                    + (str(error) if isinstance(error, BackupError) else 'a cópia não pôde ser lida.')
                    + '\n\nPor que isso costuma acontecer: o arquivo escolhido é outro, ou a cópia ainda não '
                    'terminou de chegar pelo Google Drive.\n\n'
                    'O que tentar agora: escolha um arquivo chamado "Esquematizador-copia-…" e, se ele '
                    'estiver no Google Drive, espere a sincronização terminar.',
                    icon='alert',
                )
                if then is not None:
                    then(False)
                return
            self.reload_after_restore()
            parts = []
            if added['days']:
                parts.append(f'{added["days"]} dia{"s" if added["days"] != 1 else ""} de receitas')
            elif added['recipes']:
                parts.append(f'{added["recipes"]} receita{"s" if added["recipes"] != 1 else ""}')
            if added['templates']:
                parts.append(f'{added["templates"]} modelo{"s" if added["templates"] != 1 else ""}')
            if added['variables']:
                parts.append(f'{added["variables"]} variáve{"is" if added["variables"] != 1 else "l"}')
            if added['settings']:
                parts.append('as suas configurações')
            self.toast(
                (
                    'Trouxe de volta '
                    + ', '.join(parts)
                    + ' ✓ As chaves do YouTube e da Groq precisam ser coladas de novo.'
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
