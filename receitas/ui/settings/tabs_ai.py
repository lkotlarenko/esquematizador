"""Settings pages about the reading: Inteligência artificial and Avançado."""

import tkinter as tk
from tkinter import ttk
from typing import Any

from receitas.domain.models import EFFORTS, MODELS
from receitas.domain.prompts import AUDIT_PROMPT, PROMPT
from receitas.services.components import Components
from receitas.texts import AI_NOTICE, AI_TITLE
from receitas.ui.settings.form import ChoiceVar
from receitas.ui.textfit import wrap_with


def tab_ai(app: Any, form: Any, page: Any) -> Any:
    """Inteligência artificial."""
    px, wrap, vals, heading, note, switch, choice = (
        app.px,
        form.wrap,
        form.vals,
        form.heading,
        form.note,
        form.switch,
        form.choice,
    )
    ai = page
    notice = app.card(ai, 'Inset.TFrame')
    notice.pack(fill='x', pady=(0, px(14)))
    title = ttk.Label(notice, text=AI_TITLE, style='Inset.TLabel', font=app.smallboldfont, justify='left')
    wrap_with(title, notice, inset=px(40), minimum=px(120)).pack(anchor='w')
    ttk.Label(notice, text=AI_NOTICE, style='Inset.TLabel', wraplength=wrap - px(40), justify='left').pack(
        anchor='w', pady=(px(4), 0)
    )
    heading(
        ai,
        'Leitura dos ingredientes',
        'Estas opções já vêm ajustadas. Mude só se alguém que cuida do programa pedir.',
        top=0,
    )
    heading(ai, 'Ingredientes numa linha', top=12)
    switch(
        ai,
        'inline_without_quantities',
        'Tirar medidas da lista de ingredientes em linha',
        hint='Transforma "3 ovos, 250 g de farinha" em "ovos, farinha" quando o modelo usa '
        '{ingredientes_linha}. A lista normal de ingredientes continua com todas as medidas.',
    )
    heading(ai, 'Quando a descrição não tiver a lista', top=12)
    switch(
        ai,
        'author_comment',
        'Olhar primeiro o comentário do próprio canal',
        hint='Muitos canais deixam a lista fixada num comentário. Só os comentários do dono do vídeo '
        'são lidos, nunca os de outras pessoas.',
    )
    captions = tk.BooleanVar(value=app.settings.get('transcript_fallback', True))
    hearing = tk.BooleanVar(value=app.settings.get('listen_videos', True))
    vals['transcript_fallback'], vals['listen_videos'] = captions, hearing
    mode = ChoiceVar(
        value='listen'
        if captions.get() and hearing.get() and app.settings.get('auto_transcribe_audio', False)
        else 'captions'
        if captions.get()
        else 'off'
    )
    mode.initial = mode.get()  # read back by settings/window.save
    vals['_listen_mode'] = mode

    def mode_set(*_: Any) -> None:
        captions.set(mode.get() != 'off')
        hearing.set(mode.get() == 'listen')

    for key, label in (
        ('listen', 'Procurar nas legendas e ouvir o vídeo (recomendado)'),
        ('captions', 'Procurar só nas legendas'),
        ('off', 'Não procurar (eu confiro no vídeo)'),
    ):
        ttk.Radiobutton(
            ai, text=label, value=key, variable=mode, style='Card.TRadiobutton', command=mode_set
        ).pack(anchor='w', pady=px(3))
    pieces_status = tk.StringVar(master=page, value=Components(app.home).summary())
    pieces = ttk.Frame(ai, style='Surface.TFrame')
    pieces.pack(fill='x', pady=(px(6), 0))
    status_label = ttk.Label(pieces, textvariable=pieces_status, style='CardSmall.TLabel')

    def download() -> None:
        pieces_status.set('Baixando… pode continuar usando o programa.')
        app.download_listening_pieces(
            done=lambda error: (
                pieces_status.set(Components(app.home).summary()) if page.winfo_exists() else None
            )
        )

    # The button first, so the packer gives it its room; the status wraps into what is left.
    ttk.Button(pieces, text='Baixar as peças agora', style='CardChip.TButton', command=download).pack(
        side='right'
    )
    wrap_with(status_label, status_label, minimum=px(120)).pack(
        side='left', fill='x', expand=True, padx=(0, px(12))
    )
    note(
        ai,
        'Para ouvir, o programa baixa duas peças extras uma vez só e manda o áudio do vídeo para a Groq, '
        'que escreve o que foi falado. O áudio é apagado logo depois.',
    )

    def model_picker(key: Any, title: Any) -> Any:
        ttk.Label(ai, text=title, style='Card.TLabel').pack(anchor='w', pady=(px(12), px(4)))
        choices = {label: mid for mid, (label, _) in MODELS.items()}
        current = app.settings[key]
        if current not in MODELS:
            choices['Outro: ' + current] = current
        display = tk.StringVar(value=next(label for label, mid in choices.items() if mid == current))
        value = tk.StringVar(value=current)
        vals[key] = value
        cb = ttk.Combobox(ai, textvariable=display, values=list(choices), state='readonly')
        cb.pack(fill='x')
        info = tk.StringVar()
        ttk.Label(ai, textvariable=info, wraplength=wrap, style='CardSmall.TLabel').pack(
            anchor='w', pady=(px(4), 0)
        )

        def update(*_: Any) -> None:
            mid = choices[display.get()]
            value.set(mid)
            if key == 'cleanup_model' and mid != current:
                vals['cleanup_model_chosen'].set(True)  # her choice: future defaults won't replace it
            info.set(MODELS.get(mid, ('', 'Modelo escolhido à mão por quem cuida do programa.'))[1])

        cb.bind('<<ComboboxSelected>>', update)
        update()
        return cb

    model_picker('model', 'Primeira leitura')
    heading(ai, 'Conferência automática')
    # Options whose words wrap (never cut at large text); only read back through ``modevar``.
    modevar = choice(
        ai,
        '_reading_mode',
        [
            ('audit', 'Uma segunda leitura confere a primeira (recomendado)'),
            ('double', 'Duas leituras separadas comparadas no final'),
            ('single', 'Só uma leitura (mais rápido)'),
        ],
        initial='audit'
        if app.settings['cleanup_pass']
        else 'double'
        if app.settings['double_check']
        else 'single',
    )
    vals['cleanup_model_chosen'] = tk.BooleanVar(value=app.settings.get('cleanup_model_chosen', False))
    auditbox = model_picker('cleanup_model', 'Segunda leitura')
    parallel = switch(ai, 'parallel_checks', 'Fazer as duas leituras ao mesmo tempo')
    parallelbox = parallel.widget

    def mode_changed(*_: Any) -> None:
        auditbox.configure(state='readonly' if modevar.get() == 'audit' else 'disabled')
        parallelbox.configure(state='normal' if modevar.get() == 'double' else 'disabled')

    modevar.trace_add('write', mode_changed)
    mode_changed()
    del parallel
    heading(ai, 'Lista final')
    switch(ai, 'portuguese_cleanup', 'Traduzir ingredientes simples que vierem em inglês')
    heading(ai, 'Velocidade')
    choice(ai, 'effort', list(EFFORTS.items()))
    workers = tk.IntVar(value=app.settings['workers'])
    vals['workers'] = workers
    wr = ttk.Frame(ai, style='Surface.TFrame')
    wr.pack(fill='x', pady=(px(10), 0))
    ttk.Label(wr, text='Receitas ao mesmo tempo:', style='Card.TLabel').pack(side='left')
    ttk.Combobox(
        wr, values=['1', '2', '3', '4', '5', '6'], textvariable=workers, width=5, state='readonly'
    ).pack(side='left', padx=px(8))
    note(ai, 'Se o serviço pedir pausas com frequência, diminua este número.')

    return {'modevar': modevar}


def tab_advanced(app: Any, form: Any, page: Any) -> Any:
    """Avançado."""
    px, heading = app.px, form.heading
    adv = page
    heading(
        adv,
        'Para quem cuida do programa',
        'Instruções da inteligência artificial. Mudanças aqui afetam todas as receitas.',
        top=0,
    )
    subtabs = ttk.Notebook(adv, style='Card.TNotebook')
    subtabs.pack(fill='both', expand=True, pady=(px(6), 0))
    p = app.card(subtabs, 'Inset.TFrame')
    auditpage = app.card(subtabs, 'Inset.TFrame')
    subtabs.add(p, text='Instruções da leitura')
    subtabs.add(auditpage, text='Instruções da segunda leitura')
    prompt = app.textbox(p, height=12)
    prompt.insert('1.0', app.settings['prompt'])
    audittext = app.textbox(auditpage, height=12, readonly=True)
    audittext.insert('1.0', AUDIT_PROMPT)
    audittext.configure(state='disabled')

    def restore() -> None:
        prompt.delete('1.0', 'end')
        prompt.insert('1.0', PROMPT)

    ttk.Button(adv, text='Voltar instruções ao padrão', style='CardGhost.TButton', command=restore).pack(
        anchor='w', pady=(px(6), 0)
    )

    return {'prompt': prompt}
