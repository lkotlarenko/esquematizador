"""Step 1: what the guide will do, that nothing is saved before the end, and (for a new
computer) 'Trazer minhas coisas de volta' from a weekly copy."""

from tkinter import ttk
from typing import Any


def build(wizard: Any) -> None:
    """Build this step into ``wizard.body``."""
    px = wizard.app.px
    wizard.text('Que bom ter você aqui ♡', 'Section.TLabel')
    wizard.text(
        'Vamos deixar tudo pronto juntos, em poucos minutos. Você só vai precisar da sua conta Google '
        '(a do Gmail serve) e de uma pasta para guardar os documentos.'
    )
    wizard.diagram(['Seu nome', 'Dois códigos gratuitos', 'Sua pasta'])
    wizard.pills(['Tudo gratuito', 'Sem cartão de crédito', 'Leva poucos minutos'])
    wizard.text(
        'Pode voltar a qualquer passo. Nada é salvo antes do final, e nenhuma receita sua é apagada. '
        'Se quiser rever este guia depois, ele fica em Como usar.',
        'Sub.TLabel',
    )
    card = wizard.app.card(wizard.body, 'Card.TFrame')
    card.pack(fill='x', pady=(px(14), 0))
    ttk.Label(card, text='Já usava o programa em outro computador?', style='CardTitle.TLabel').pack(
        anchor='w'
    )
    tip = ttk.Label(
        card,
        text='Se você tem uma cópia de segurança (um arquivo "Esquematizador-copia-…"), dá para trazer os seus '
        'modelos, variáveis e configurações de volta agora, com a lista dos dias. Nada que já está aqui é '
        'apagado.',
        style='CardSub.TLabel',
        justify='left',
    )
    tip.pack(anchor='w', fill='x', pady=(px(4), px(8)))
    wizard.wrap_inside(tip, px(40))
    ttk.Button(
        card, text='Trazer minhas coisas de volta…', style='Card.TButton', command=lambda: restore(wizard)
    ).pack(anchor='w')


def restore(wizard: Any) -> None:
    """Bring a copy back, then show what came back in the guide's own fields."""

    def after(ok: Any) -> None:
        if not ok or wizard.closed:
            return
        settings = wizard.app.settings
        if settings.get('author', '').strip():
            wizard.author.set(settings['author'])
        wizard.output.set(settings['output'])
        wizard.auto.set(settings['auto_generate'])
        wizard.drive.set(settings['drive_mode'])
        if settings.get('sync_path'):
            wizard.sync.set(settings['sync_path'])
        for key, var in wizard.social.items():
            var.set(settings[key])

    wizard.app.restore_from_file(parent=wizard.w, then=after)
