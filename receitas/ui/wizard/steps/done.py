"""Step 7: a summary of every choice before saving, and the way into the templates."""

from tkinter import ttk
from typing import Any

from receitas.config.store import KEY_NAMES


def build(wizard: Any) -> None:
    """Build this step into ``wizard.body``."""
    px = wizard.app.px
    wizard.text('Confira se está tudo certo:', 'Section.TLabel')
    summary = wizard.app.card(wizard.body, 'Card.TFrame')
    summary.pack(fill='x', pady=(px(4), px(10)))
    tested = {
        k: wizard.tested.get(k) == wizard.keys[k].get().strip() and bool(wizard.keys[k].get().strip())
        for k in KEY_NAMES
    }
    for label, value in (
        ('Seu nome', wizard.author.get().strip() or 'falta escrever'),
        ('Perfil', wizard.social['social_handle'].get().strip() or 'sem divulgação'),
        ('Pasta', wizard.output.get()),
        ('Código do YouTube', 'funcionando ✓' if tested[KEY_NAMES[0]] else 'ainda não conferido'),
        ('Código da Groq', 'funcionando ✓' if tested[KEY_NAMES[1]] else 'ainda não conferido'),
    ):
        row = ttk.Frame(summary, style='Surface.TFrame')
        row.pack(fill='x', pady=px(2))
        ttk.Label(row, text=label, style='CardSmall.TLabel', width=18).pack(side='left')
        ttk.Label(row, text=value, style='Card.TLabel').pack(side='left')
    wizard.text(
        'Ainda não tem os códigos? Tudo bem: salve assim mesmo e termine depois, pelo guia em Como usar.',
        'Sub.TLabel',
    )
    looks = wizard.app.card(wizard.body, 'Card.TFrame')
    looks.pack(fill='x', pady=(px(10), 0))
    ttk.Label(looks, text='Quer deixar os documentos com a sua cara?', style='CardTitle.TLabel').pack(
        anchor='w'
    )
    tip = ttk.Label(
        looks,
        text='Você pode escolher as letras, as cores e a ordem das partes das receitas no Word, quando quiser. '
        'Um passo a passo mostra como, com calma.',
        style='CardSub.TLabel',
        justify='left',
    )
    tip.pack(anchor='w', fill='x', pady=(px(4), px(8)))
    wizard.wrap_inside(tip, px(40))
    wizard.templates_button = ttk.Button(
        looks,
        text='Salvar e abrir os modelos',
        style='Card.TButton',
        command=lambda: wizard.finish(then_templates=True),
    )
    wizard.templates_button.pack(anchor='w')
