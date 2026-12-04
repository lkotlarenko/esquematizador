"""Step 5: where the documents go, automatic documents, and Google Drive."""

from tkinter import ttk
from typing import Any


def build(wizard: Any) -> None:
    """Build this step into ``wizard.body``."""
    px = wizard.app.px
    wizard.field('Pasta para os documentos', wizard.output, True)
    wizard.text('Dentro dela, o programa cria uma pasta para cada dia. Nada é apagado.', 'Sub.TLabel')
    wizard.text(
        'Dica: o jeito que as receitas ficam no Word (letras, cores, ordem das partes) pode ser mudado '
        'quando quiser, em Configurações → Documentos → Abrir modelos.',
        'Small.TLabel',
    )
    ttk.Checkbutton(
        wizard.body,
        text='  Criar os documentos sozinho, sem esperar minha conferência',
        variable=wizard.auto,
        style='Switch.TCheckbutton',
    ).pack(anchor='w', pady=(px(12), px(2)))
    wizard.text(
        'Desligado (recomendado): você confere cada receita e depois cria os documentos. '
        'Ligado: os documentos saem direto, e os que tiverem dúvida recebem o aviso CONFERIR LISTA.',
        'Small.TLabel',
    )
    wizard.text('Google Drive (opcional)', 'Section.TLabel', pady=(px(14), px(2)))
    ttk.Radiobutton(wizard.body, text='Guardar só no computador', variable=wizard.drive, value='off').pack(
        anchor='w'
    )
    ttk.Radiobutton(
        wizard.body,
        text='Copiar também para a pasta do Google Drive',
        variable=wizard.drive,
        value='sync',
    ).pack(anchor='w')
    if wizard.app.settings['drive_mode'] == 'api':
        ttk.Radiobutton(
            wizard.body,
            text='Manter o envio direto que já está configurado',
            variable=wizard.drive,
            value='api',
        ).pack(anchor='w')
    wizard.field('Pasta do Google Drive (se escolheu copiar)', wizard.sync, True)
    if wizard.detected_drive:
        wizard.text(
            f'Encontrei o seu Google Drive em {wizard.detected_drive[0]}. '
            'Os documentos vão para a pasta "Receitas" dentro dele.',
            'Small.TLabel',
        )
    else:
        wizard.link('Como instalar o Google Drive no computador', 'drive')
