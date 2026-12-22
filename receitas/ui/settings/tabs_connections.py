"""Settings pages that talk to services: Códigos de acesso, Google Drive, Atualizações."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any

from receitas import __version__
from receitas.services.drive import (
    connect_drive,
    describe_folder,
    detect_sync_folders,
    documents_root,
    suggested_folder,
    test_api,
    test_sync,
)
from receitas.services.http import ServiceError
from receitas.storage.recovery import diagnostic
from receitas.ui.background import run_in_background
from receitas.update import installer


def tab_keys(app: Any, form: Any, page: Any) -> None:
    """Códigos de acesso: the two free codes, each with "Colar" and an instant check."""
    from receitas.ui.access_code import AccessCodeBox  # noqa: PLC0415 - only when this page opens

    px, w, heading, vals = app.px, form.window, form.heading, form.vals
    heading(
        page,
        'Códigos de acesso',
        'São dois códigos gratuitos e pessoais: um deixa o programa ler os vídeos do YouTube e o outro '
        'deixa a inteligência artificial separar os ingredientes. Ficam guardados só neste computador. '
        'Não envie para ninguém.',
        top=0,
        tip=(
            'Se um código parar de funcionar, apague, clique em "Colar" com o código novo e espere o '
            '"Tudo certo!". Depois clique em Salvar configurações.',
            'Os códigos de acesso',
        ),
    )
    for name in ('YOUTUBE_API_KEY', 'GROQ_API_KEY'):
        var = tk.StringVar(w, value=app.local_keys.get(name) or app.keys.get(name) or '')
        vals[name] = var  # saved with the other settings by "Salvar configurações"
        box = AccessCodeBox(app, page, name, var, wrap=form.wrap - px(60), framed=False)
        box.frame.pack(fill='x', pady=(px(14), 0))
    ttk.Button(
        page,
        text='Ainda não tem os códigos? Ver o passo a passo',
        style='Next.CardLink.TButton',
        command=lambda: (w.destroy(), app.onboarding(start=2)),
    ).pack(anchor='w', pady=(px(14), 0))


def tab_drive(app: Any, form: Any, page: Any) -> None:
    """Google Drive."""
    px, w, wrap, vals, heading, field, switch, choice = (
        app.px,
        form.window,
        form.wrap,
        form.vals,
        form.heading,
        form.field,
        form.switch,
        form.choice,
    )
    drive = page
    heading(
        drive,
        'Enviar os documentos ao Google Drive',
        top=0,
        tip=(
            'O jeito mais simples: com o Google Drive instalado no computador, o programa só copia os '
            'documentos para a pasta dele. O envio direto manda pela internet, sem precisar instalar nada, '
            'mas pede para entrar na sua conta Google uma vez.',
            'Google Drive',
        ),
    )
    choice(
        drive,
        'drive_mode',
        [
            ('off', 'Não enviar (só no computador)'),
            ('sync', 'Copiar para a pasta do Google Drive no computador (mais simples)'),
            ('api', 'Enviar direto pela internet (avançado)'),
        ],
    )
    status = tk.StringVar(master=w)
    detected = detect_sync_folders()
    sync_var = field(
        drive,
        'sync_path',
        'Pasta do Google Drive no computador',
        filedialog.askdirectory,
        hint='Com o Google Drive para computador instalado, tudo o que vai para esta pasta aparece no seu Drive sozinho.',
    )
    card = app.card(drive, 'Inset.TFrame')
    card.pack(fill='x', pady=(px(8), 0))
    ttk.Label(card, textvariable=status, style='Inset.TLabel', wraplength=wrap - px(40), justify='left').pack(
        anchor='w'
    )
    row = ttk.Frame(card, style='InsetRow.TFrame')
    row.pack(fill='x', pady=(px(8), 0))
    use_btn = ttk.Button(row, text='Usar esta pasta', style='CardChip.TButton')
    test_btn = ttk.Button(row, text='Testar envio', style='CardChip.TButton')
    test_btn.pack(side='right')

    def refresh_status(*_: Any) -> None:
        path = Path(sync_var.get().strip()) if sync_var.get().strip() else None
        use_btn.pack_forget()
        mode = vals['drive_mode'].get()
        if test_btn.winfo_manager() and mode != 'sync':
            test_btn.pack_forget()
        elif not test_btn.winfo_manager() and mode == 'sync':
            test_btn.pack(side='right')
        if mode == 'api':
            # Direct mode never uses the Google Drive folder of this computer, even when it is installed.
            output = vals['output'].get() if 'output' in vals else app.settings['output']  # section Rotina
            local = documents_root({**app.settings, 'output': output, 'drive_mode': 'api'})
            name = vals['drive_folder_name'].get().strip() if 'drive_folder_name' in vals else ''
            status.set(
                'Envio direto: os documentos vão pela internet direto para a sua conta do Google Drive'
                + (f', na pasta "{name}"' if name else '')
                + '. A pasta do Google Drive deste computador não é usada. '
                f'Aqui no computador, as cópias ficam em {local}.'
            )
            return
        if mode == 'off' and not detected:
            status.set(
                'Os documentos ficam só neste computador. Para mandar ao Google Drive, escolha uma das opções acima.'
            )
            return
        if path and path.is_dir():
            status.set(f'Conectado ✓ · {describe_folder(path)}')
        elif path and path.parent.is_dir():
            status.set(f'Pronto para usar: {describe_folder(path)} (a pasta será criada no primeiro envio).')
        elif detected:
            status.set(
                f'Encontrei o seu Google Drive em {detected[0]}. Os documentos irão para a pasta "Receitas" dentro dele.'
            )
            use_btn.pack(side='left')
        else:
            status.set(
                'Não encontrei o Google Drive no computador. Instale o Google Drive para computador '
                '(é gratuito) ou escolha a pasta à mão.'
            )

    def use_detected() -> None:
        sync_var.set(str(suggested_folder(detected[0])))
        vals['drive_mode'].set('sync')

    def test() -> None:
        # The Drive folder can be slow to answer: test in the background, one test at a time.
        if str(test_btn.cget('state')) == 'disabled':
            return
        test_btn.configure(state='disabled')
        status.set('Testando a pasta do Google Drive…')
        folder = sync_var.get().strip()

        def done(where: Any, error: Any) -> None:
            if isinstance(error, ServiceError):
                text = str(error)
            elif error is not None:
                diagnostic(app.home, error, 'teste do Google Drive')
                text = 'Não consegui testar a pasta agora. Tente de novo em alguns minutos.'
            else:
                text = f'Tudo certo ✓ Consegui gravar um arquivo de teste em {where} (e já apaguei).'
            if w.winfo_exists():
                status.set(text)
                test_btn.configure(state='normal')

        run_in_background(app, lambda: test_sync(folder), done, poll_ms=150)

    use_btn.configure(command=use_detected)
    test_btn.configure(command=test)
    sync_var.trace_add('write', refresh_status)
    vals['drive_mode'].trace_add('write', refresh_status)
    switch(drive, 'auto_upload', 'Enviar sozinho depois de criar os documentos')
    heading(
        drive,
        'Envio direto (avançado)',
        'Só para quem configurou uma autorização do Google para este programa. '
        'Para a maioria das pessoas, a pasta do Google Drive no computador é mais simples.',
    )
    field(
        drive,
        'oauth_file',
        'Arquivo de autorização baixado do Google',
        lambda: filedialog.askopenfilename(filetypes=[('Arquivo de autorização', '*.json')]),
    )
    field(drive, 'drive_folder_name', 'Nome da pasta no Drive (o programa cria se ainda não existir)')
    switch(drive, 'drive_convert', 'Transformar em Google Docs ao enviar')
    vals['drive_folder_name'].trace_add('write', refresh_status)
    refresh_status()
    msg = tk.StringVar(master=w)

    def drive_job(job: Any, busy_text: Any, done_text: Any) -> None:
        local = dict(app.settings)
        local.update({k: v.get() for k, v in vals.items() if k in app.settings})
        for b in (authbtn, apitest):
            b.configure(state='disabled')
        msg.set(busy_text)

        def done(value: Any, error: Any) -> None:
            if isinstance(error, ServiceError):
                text = str(error)
            elif error is not None:
                diagnostic(app.home, error, 'Google Drive')
                text = 'Não deu para falar com o Google Drive agora. Tente de novo em alguns minutos.'
            else:
                text = done_text(value)
            if w.winfo_exists():
                msg.set(text)
                for b in (authbtn, apitest):
                    b.configure(state='normal')

        run_in_background(app, lambda: job(local), done, poll_ms=200)

    def auth() -> None:
        def connect(local: Any) -> None:
            connect_drive(local, app.token, True).close()

        drive_job(connect, 'Abrindo o navegador para você autorizar…', lambda _: 'Conta conectada ✓')

    def api_test() -> None:
        drive_job(
            lambda local: test_api(local, app.token),
            'Testando o envio…',
            lambda name: f'Tudo certo ✓ Consegui enviar e apagar um arquivo de teste na pasta "{name}".',
        )

    buttons = ttk.Frame(drive, style='Surface.TFrame')
    buttons.pack(anchor='w', pady=(px(12), 0))
    authbtn = ttk.Button(buttons, text='Conectar conta', style='Card.TButton', command=auth)
    authbtn.pack(side='left')
    apitest = ttk.Button(buttons, text='Testar envio', style='CardChip.TButton', command=api_test)
    apitest.pack(side='left', padx=(px(8), 0))
    ttk.Label(drive, textvariable=msg, wraplength=wrap, style='Card.TLabel').pack(anchor='w', pady=(px(6), 0))


def tab_updates(app: Any, form: Any, page: Any) -> None:
    """Atualizações."""
    px, w, heading, note, switch = app.px, form.window, form.heading, form.note, form.switch
    updates = page
    heading(updates, 'Atualizações', f'Você está usando a versão {__version__}.', top=0)
    switch(
        updates,
        'auto_update_check',
        'Verificar atualizações automaticamente',
        hint='Uma vez por dia, em segundo plano. Quando houver novidade, o programa avisa e pergunta antes de instalar.',
    )
    app.settings_update_button = ttk.Button(
        updates,
        text='Verificar atualizações agora',
        style='CardPrimary.TButton',
        command=lambda: (w.destroy(), app.check_updates_now()),
    )
    app.settings_update_button.pack(anchor='w', pady=(px(16), 0))
    if not installer.is_packaged():
        note(updates, 'Esta cópia roda direto dos arquivos de desenvolvimento e não se atualiza sozinha.')
