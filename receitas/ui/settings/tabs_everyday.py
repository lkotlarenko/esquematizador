"""Settings pages for every day: Rotina, Documentos, Aparência."""

import tkinter as tk
from tkinter import filedialog, ttk
from tkinter import font as tkfont
from typing import Any

from receitas.ui.textfit import flow_with


def tab_routine(app: Any, form: Any, page: Any) -> None:
    """Rotina."""
    heading, field, switch = form.heading, form.field, form.switch
    routine = page
    heading(routine, 'Onde guardar os documentos', top=0)
    field(
        routine,
        'output',
        'Pasta das receitas',
        filedialog.askdirectory,
        hint='Dentro dela, o programa cria uma pasta para cada dia. Documentos antigos nunca são apagados.',
    )
    heading(routine, 'Como trabalhar', 'O que o programa faz sozinho, para você não precisar lembrar.')
    switch(
        routine,
        'auto_generate',
        'Criar os documentos sozinho, sem esperar minha conferência',
        hint='Quando houver dúvida, o documento recebe o aviso CONFERIR LISTA antes dos ingredientes.',
    )
    switch(
        routine,
        'open_folder_when_ready',
        'Abrir a pasta das receitas quando os documentos ficarem prontos',
        hint='Com o Google Drive ligado, abre a pasta no navegador; sem ele, abre a pasta aqui no computador. '
        'Abre uma vez só, mesmo quando muitos documentos ficam prontos juntos.',
    )
    heading(routine, 'Avisos', 'Quando o programa chama a sua atenção.')
    switch(
        routine,
        'clipboard_check',
        'Avisar quando eu copiar links de receitas',
        hint='Ao abrir o programa ou voltar para ele, oferece colocar no quadro as receitas copiadas. '
        'Só pergunta uma vez por texto copiado.',
    )
    switch(
        routine,
        'remind_waiting',
        'Avisar quando ficar receita de outro dia esperando conferência',
        hint='Ao abrir o programa, no máximo uma vez por dia. Não avisa no modo automático.',
    )
    heading(routine, 'Cópia de segurança', 'Para trazer as suas coisas de volta num computador novo.')
    switch(
        routine,
        'backup_auto',
        'Fazer uma cópia dos meus modelos, variáveis e configurações toda semana',
        hint='Suas receitas prontas já ficam no Google Drive; a cópia guarda o que só existe aqui no programa '
        '(com uma lista leve dos dias, para "Você já fez esta receita" e Estatísticas). Os códigos de acesso não vão '
        'na cópia. Ficam as 4 cópias mais novas.',
    )
    field(
        routine,
        'backup_folder',
        'Pasta das cópias (em branco: numa pasta separada dentro do Google Drive, ou aqui no computador)',
        filedialog.askdirectory,
    )
    summary = tk.StringVar(master=form.window, value=app.backup_summary())
    form.wraps(
        ttk.Label(routine, textvariable=summary, style='CardSmall.TLabel', justify='left'), routine
    ).pack(anchor='w', pady=(app.px(8), 0))
    row = ttk.Frame(routine, style='Surface.TFrame')
    row.pack(anchor='w', pady=(app.px(8), 0))

    def copy_now() -> None:
        def done(_path: Any) -> None:
            if form.window.winfo_exists():
                summary.set(app.backup_summary())

        app.backup_now(then=done)

    ttk.Button(row, text='Fazer uma cópia agora', style='Card.TButton', command=copy_now).pack(side='left')
    ttk.Button(row, text='Abrir pasta das cópias', style='Card.TButton', command=app.open_backups).pack(
        side='left', padx=(app.px(8), 0)
    )
    ttk.Button(
        routine,
        text='Trazer minhas coisas de volta…',
        style='Card.TButton',
        command=lambda: app.restore_from_file(parent=form.window),
    ).pack(anchor='w', pady=(app.px(8), 0))


def tab_documents(app: Any, form: Any, page: Any) -> None:
    """Documentos."""
    px, w, wrap, vals, heading, field = app.px, form.window, form.wrap, form.vals, form.heading, form.field
    documents = page
    switch = form.switch
    heading(
        documents,
        'Modelo do documento',
        'Escolha e monte como as receitas ficam no Word: letras, cores, ordem das partes e mais.',
        top=0,
    )
    model_card = app.card(documents, 'Inset.TFrame')
    model_card.pack(fill='x', pady=(px(4), 0))
    model_name = tk.StringVar(master=w)

    def refresh_model() -> None:
        model_name.set('Em uso: ' + app.active_template()['name'])

    refresh_model()
    ttk.Label(model_card, textvariable=model_name, style='Inset.TLabel').pack(side='left')
    ttk.Button(
        model_card,
        text='Abrir modelos…',
        style='CardPrimary.TButton',
        command=lambda: app.template_editor(parent=w, on_change=refresh_model),
    ).pack(side='right')
    heading(documents, 'Lista de ingredientes')
    switch(
        documents,
        'shuffle_ingredients',
        'Misturar a ordem dos ingredientes na lista',
        hint='O próprio programa mistura, depois de conferir a lista. A leitura dos ingredientes não muda.',
    )
    heading(
        documents,
        'Divulgação nas redes sociais (opcional)',
        'Deixe o perfil em branco para não incluir a frase de divulgação nos documentos.',
    )
    field(documents, 'social_handle', 'Perfil (ex.: @seu_perfil)')
    field(documents, 'social_url', 'Endereço do perfil (opcional, começa com https://)')
    field(documents, 'social_text', 'Frase de divulgação ({perfil} vira o seu perfil)')
    preview_social = tk.StringVar(master=w)

    def refresh_social(*_: Any) -> None:
        handle = vals['social_handle'].get().strip()
        preview_social.set(
            vals['social_text'].get().replace('$SocialHandle$', handle).replace('{perfil}', handle)
            if handle
            else '(sem divulgação)'
        )

    for key in ('social_text', 'social_handle'):
        vals[key].trace_add('write', refresh_social)
    refresh_social()
    ttk.Label(documents, text='Como vai ficar:', style='CardSmall.TLabel').pack(
        anchor='w', pady=(px(12), px(2))
    )
    preview = app.card(documents, 'Inset.TFrame')
    preview.pack(fill='x')
    ttk.Label(preview, textvariable=preview_social, style='Inset.TLabel', wraplength=wrap - px(40)).pack(
        anchor='w'
    )


def tab_appearance(app: Any, form: Any, page: Any) -> None:
    """Aparência."""
    px, w, vals, heading, note, switch, choice = (
        app.px,
        form.window,
        form.vals,
        form.heading,
        form.note,
        form.switch,
        form.choice,
    )
    access = page
    heading(access, 'Você', top=0)
    form.field(
        access,
        'author',
        'Seu nome',
        hint='Ex.: Ana Souza. Ele aparece no final de cada receita ("Receita escrita por…") e o primeiro '
        'nome aparece na saudação da tela inicial. É obrigatório.',
    )
    heading(
        access,
        'Tema',
        'No automático, o programa fica escuro quando o computador está no modo escuro, e claro quando está no claro.',
    )
    choice(
        access,
        'theme',
        [('auto', 'Automático (igual ao computador)'), ('light', 'Claro'), ('dark', 'Escuro')],
        initial=app.settings.get('theme', 'auto'),
    )
    heading(access, 'Tamanho das letras')
    fontvar = tk.IntVar(value=app.settings['font_size'])
    vals['font_size'] = fontvar
    sizes = ttk.Frame(access, style='Surface.TFrame')
    sizes.pack(fill='x', pady=(px(4), 0))
    # The five sizes flow onto a second line when they don't fit side by side (large text).
    flow_with(
        sizes,
        [
            ttk.Radiobutton(sizes, text=label, value=size, variable=fontvar, style='Card.TRadiobutton')
            for size, label in (
                (11, 'Pequeno'),
                (12, 'Normal'),
                (14, 'Grande'),
                (16, 'Muito grande'),
                (18, 'Enorme'),
            )
        ],
        gap=px(14),
    )
    previewfont = tkfont.Font(root=w, family=app.font_family, size=fontvar.get())
    sample = app.card(access, 'Inset.TFrame')
    sample.pack(fill='x', pady=(px(10), 0))
    ttk.Label(
        sample, text='Exemplo: 2 xícaras de farinha de trigo', style='Inset.TLabel', font=previewfont
    ).pack(anchor='w')
    fontvar.trace_add('write', lambda *_: previewfont.configure(size=fontvar.get()))
    heading(access, 'Conforto')
    switch(access, 'high_contrast', 'Alto contraste (cores mais fortes)')
    switch(access, 'reduce_motion', 'Menos animação')
    switch(
        access,
        'show_thumbnails',
        'Mostrar miniaturas dos vídeos',
        hint='As miniaturas vêm do YouTube. Desligado, os cartões mostram um desenho no lugar.',
    )
    switch(access, 'seasonal_themes_off', 'Desativar temas especiais (não recomendado)')
    note(access, 'As mudanças aparecem assim que você clicar em Salvar configurações.')
