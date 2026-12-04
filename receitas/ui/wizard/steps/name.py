"""Step 2: her name (required, signs every recipe) and the optional social media invitation."""

import tkinter as tk
from datetime import date
from tkinter import ttk
from typing import Any


def build(wizard: Any) -> None:
    """Build this step into ``wizard.body``."""
    px = wizard.app.px
    if not wizard.first and wizard.app.migrated:
        wizard.text(
            'Esta versão não traz mais nomes nem perfis prontos. Confira abaixo como eles devem aparecer '
            'nos seus documentos.',
            'Section.TLabel',
        )
    wizard.text(
        'Como você se chama? O seu nome aparece no final de cada receita, como quem a escreveu, '
        'e o primeiro nome aparece na saudação da tela inicial. (Não é o nome do canal do YouTube.)'
    )
    wizard.field('Seu nome', wizard.author)
    wizard.text('Ex.: Ana Souza', 'Small.TLabel', pady=(0, px(8)))
    preview = wizard.app.card(wizard.body, 'Card.TFrame')
    preview.pack(fill='x', pady=(px(4), px(8)))
    credit = tk.StringVar(wizard.w)
    wizard.author.trace_add(
        'write',
        lambda *_: credit.set(
            f'Receita escrita por {wizard.author.get().strip()} em {date.today():%d/%m/%Y}.'
            if wizard.author.get().strip()
            else 'Escreva o seu nome acima: ele vai no final de cada receita.'
        ),
    )
    wizard.author.set(wizard.author.get())
    ttk.Label(preview, textvariable=credit, style='CardSub.TLabel').pack(anchor='w')
    wizard.text('Divulgação nas redes sociais (opcional)', 'Section.TLabel', pady=(px(14), px(2)))
    wizard.text(
        'Quer convidar quem lê a seguir seu perfil? Preencha abaixo. '
        'Se deixar o perfil em branco, a frase não aparece.',
        'Sub.TLabel',
    )
    wizard.field('Perfil (ex.: @seu_perfil)', wizard.social['social_handle'])
    wizard.field('Endereço do perfil (opcional, começa com https://)', wizard.social['social_url'])
    wizard.field('Frase de divulgação ({perfil} vira o seu perfil)', wizard.social['social_text'])
    sample = wizard.app.card(wizard.body, 'Card.TFrame')
    sample.pack(fill='x', pady=(px(6), 0))
    ttk.Label(sample, textvariable=wizard.social_preview, style='CardSub.TLabel').pack(anchor='w')
