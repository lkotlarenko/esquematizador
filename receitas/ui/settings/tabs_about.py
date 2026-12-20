"""Settings page: Créditos (version, credit line, AI notice, privacy, licence)."""

from tkinter import ttk
from typing import Any

from receitas import __version__
from receitas.texts import AI_NOTICE, AI_TITLE, on_site
from receitas.ui.credit import CreditLine
from receitas.update import REPOSITORY


def tab_credits(app: Any, form: Any, page: Any) -> None:
    """Créditos: who made it, the version, the AI notice and the licence."""
    px, heading = app.px, form.heading
    top = ttk.Frame(page, style='Surface.TFrame')
    top.pack(fill='x')
    if getattr(app, 'app_icon', None):
        app.credits_icon = app.app_icon.subsample(4, 4)
        ttk.Label(top, image=app.credits_icon, style='Card.TLabel').pack(side='left', padx=(0, px(14)))
    names = ttk.Frame(top, style='Surface.TFrame')
    names.pack(side='left', fill='x', expand=True)
    ttk.Label(names, text='Esquematizador de Receitas', style='CardTitle.TLabel').pack(anchor='w')
    ttk.Label(names, text=f'Versão {__version__}', style='CardSub.TLabel').pack(anchor='w')
    app.credits_label = CreditLine(page, app, 'CardCredit.TLabel', 'Surface.TFrame')
    app.credits_label.pack(anchor='w', pady=(px(18), 0))
    heading(page, AI_TITLE, AI_NOTICE)
    heading(
        page,
        'Privacidade',
        'Seus ajustes, códigos de acesso, histórico e estatísticas ficam só neste computador. '
        'O programa só usa a internet para buscar receitas (YouTube e inteligência artificial), '
        'enviar documentos ao Google Drive e procurar atualizações.',
    )
    heading(
        page,
        'Licença',
        'Programa livre e de código aberto, com licença MIT: pode ser usado, copiado e compartilhado '
        'à vontade. Usa ferramentas livres como ' + on_site('Python, python-docx e yt-dlp') + '.',
    )

    def open_repository() -> None:
        app.open_link(f'https://github.com/{REPOSITORY}')

    ttk.Button(
        page, text='Ver o código e a licença  ↗', style='CardLink.TButton', command=open_repository
    ).pack(anchor='w', pady=(px(10), 0))
