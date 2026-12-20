"""v3.21 through the real window: fixing a problem right where it happened.

* Google Drive disconnected: "Reconectar Google Drive agora" in the explanation, on the recipe and
  on the summary card signs in again and then sends only the documents that didn't go.
* An access code refused: "Corrigir código agora" opens a small window; "Colar" keeps only the
  code (even with extra text around it), checks it by itself and saves it, then reads again.
* The documents' folder is gone: one calm explanation; "Escolher pasta agora" picks another and
  the documents are made there.
* The welcome guide's code steps: green pills, "Colar", a gentle hint for the other service's
  code, and a green "Tudo certo!" without the page jumping.
* The "?" tips open beside their button (never in a corner) and "Como usar" lists every topic.
"""

import gc
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.domain.parsing import parse_email
from receitas.errors import AppError
from receitas.services.http import ServiceError
from receitas.ui import access_code, feedback
from receitas.ui.app import App
from receitas.ui.guide import GUIDE, topic
from tests.helpers import descendants

YT = 'AIza' + 'Sy' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q'
GQ = 'gsk' + '_' + 'Ab12Cd34Ef56Gh78Ij90Kl12Mn34Op56Qr78St90Uv12Wx34Yz56'


def recipe(vid, name, **extra):
    """A recipe as the app makes it from a link, with these changes."""
    row = parse_email(f'https://youtu.be/{vid}')[0][0]
    row.update({'name': name, 'channel': 'Canal', 'ingredients': '2 ovos', **extra})
    return row


def pump(root, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def wait_for(root, condition, seconds=10, what='condition'):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError(f'{what} never happened')


def buttons(widget):
    return {w.cget('text'): w for w in descendants(widget) if w.winfo_class() == 'TButton'}


def toplevels(root):
    return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_exists()]


def drive_reconnect(root, a, d):
    """Disconnected Drive: the button in the explanation, on the recipe and on the summary."""
    doc = Path(d) / 'Bolo.docx'
    doc.write_bytes(b'not really a document')
    a.settings.update(drive_mode='api', oauth_file=str(Path(d) / 'client.json'))
    row = recipe('abcdefghijk', 'Bolo', status='upload_error', file=str(doc), approved=True,
                 error_kind='drive_not_connected', error_detail='status 401',
                 note='O Google Drive se desconectou.')  # fmt: skip
    a.rows.append(row)
    a.refresh()
    a.select_row(row['id'])
    pump(root)
    assert a.resendbtn.cget('text') == 'Reconectar Google Drive agora', a.resendbtn.cget('text')
    assert a.disconnected(a.failed_uploads())

    signed_in, sent = [], []

    def fake_connect(settings, token, interactive=False, renew=False):
        signed_in.append((interactive, renew))

        class Drive:
            def close(self):
                pass

        return Drive()

    with (
        patch('receitas.ui.fixes.connect_drive', side_effect=fake_connect),
        patch.object(a, 'reupload', side_effect=lambda rows=None: sent.append([r['id'] for r in rows or []])),
    ):
        # 1. In the explanation: the primary button, and "Tentar novamente" runs after it worked.
        dialog = feedback.show_error(a, AppError('drive_not_connected'), actions=a.error_actions(row))
        found = buttons(dialog.window)
        assert 'Reconectar Google Drive agora' in found, list(found)
        assert str(found['Reconectar Google Drive agora'].cget('style')) == 'Primary.TButton'
        found['Reconectar Google Drive agora'].invoke()
        wait_for(root, lambda: sent, what='the documents sent after reconnecting')
        assert signed_in == [(True, True)], signed_in
        assert sent == [['abcdefghijk']], sent
        assert not dialog.window.winfo_exists()
        assert any('conectado de novo' in t for t in a.toaster.history), a.toaster.history
        # 2. On the recipe's note.
        sent.clear()
        a.resendbtn.invoke()
        wait_for(root, lambda: sent, what='the recipe sent after reconnecting')
        assert sent == [['abcdefghijk']]
        # 3. On the summary card.
        sent.clear()
        a.summary = {'icon': 'alert', 'title': 'x', 'text': 'y', 'review': False, 'export': 0,
                     'retry': 0, 'resend': 1, 'saved': 0, 'blocked': []}  # fmt: skip
        a.show_summary()
        pump(root)
        assert a.summary_resend_btn.cget('text') == 'Reconectar e enviar (1)', a.summary_resend_btn.cget(
            'text'
        )
        a.summary_resend_btn.invoke()
        wait_for(root, lambda: sent, what='the summary resend after reconnecting')

    # Signing in failed: calm explanation again, nothing sent.
    with (
        patch('receitas.ui.fixes.connect_drive', side_effect=ServiceError('drive_not_connected', detail='x')),
        patch('receitas.ui.feedback.show_error') as shown,
        patch.object(a, 'reupload') as resend,
    ):
        a.reconnect_drive(then=lambda: resend())
        wait_for(root, lambda: shown.called, what='the explanation after a failed sign-in')
        assert not resend.called
        assert not a.drive_connecting
    a.rows.remove(row)
    a.refresh()


def fix_code(root, a):
    """A refused code: "Corrigir código agora", "Colar" keeps only the code, checks, saves, reads again."""
    a.local_keys = {'YOUTUBE_API_KEY': 'old', 'GROQ_API_KEY': GQ}
    again = []
    with patch('receitas.ui.access_code.probe_key', return_value=(True, access_code.OK)) as probe:
        dialog = feedback.show_error(
            a,
            AppError('youtube_key_invalid'),
            actions={**a.error_actions(), 'retry': lambda: again.append(1)},
        )
        found = buttons(dialog.window)
        assert 'Corrigir código agora' in found, list(found)
        opened = []
        real = access_code.FixAccessCode

        def capture(app, kind, then=None):
            box = real(app, kind, then)
            opened.append(box)
            root.clipboard_clear()
            root.clipboard_append(f'Aqui está: "{YT}" (não compartilhe)')
            box.box.paste()
            wait_for(root, lambda: box.box.state == 'ok', what='the green check')
            assert box.var.get() == YT, 'only the code is kept'
            assert box.box.message.get() == access_code.OK
            assert box.save()
            return box

        with patch('receitas.ui.access_code.FixAccessCode', side_effect=capture):
            found['Corrigir código agora'].invoke()
        wait_for(root, lambda: again, what='the search again after fixing the code')
        assert opened and not opened[0].window.winfo_exists()
        assert probe.call_args[0][:2] == ('YOUTUBE_API_KEY', YT)
        opened.clear()  # the mock keeps ``capture`` in a cycle: let go of the window here
    assert a.local_keys['YOUTUBE_API_KEY'] == YT and a.keys['YOUTUBE_API_KEY'] == YT
    assert a.local_keys['GROQ_API_KEY'] == GQ, 'the other code stays as it was'
    assert any('Código de acesso salvo' in t for t in a.toaster.history)


def missing_folder(root, a, d):
    """The documents' folder is gone (an unplugged pen drive): one explanation, choose another."""
    blocker = Path(d) / 'arquivo'
    blocker.write_text('x', encoding='utf-8')
    a.settings.update(output=str(blocker / 'Receitas'), drive_mode='off', auto_upload=False)
    row = recipe('bcdefghijkl', 'Pudim', approved=True, status='done',
                 ingredients='1 lata de leite condensado\n3 ovos')  # fmt: skip
    a.rows.append(row)
    a.refresh()
    shown = []
    with patch('receitas.ui.feedback.show_error', side_effect=lambda *x, **k: shown.append((x, k))):
        a.start([row], a.export_worker)
        wait_for(root, lambda: shown and not a.busy, seconds=20, what='the folder explanation')
    (_, kind), options = shown[0]
    assert kind == 'folder_unavailable', kind
    assert row['status'] == 'save_error' and row['error_kind'] == 'folder_unavailable'
    actions = options['actions']
    assert 'choose_folder' in actions and 'retry' in actions and 'settings' not in actions
    new = Path(d) / 'nova pasta'
    new.mkdir()
    made = []
    with (
        patch('receitas.ui.fixes.filedialog.askdirectory', return_value=str(new)),
        patch.object(a, 'store') as store,
    ):
        a.choose_output_folder(then=lambda: made.append(1))
    assert a.settings['output'] == str(new) and made and store.save.called
    a.rows.remove(row)
    a.refresh()


def welcome_codes(root, a):
    """The welcome guide's code pages: pills, "Colar", gentle hint, green check, no jump."""
    a.onboarding()
    pump(root)
    w = a.setup_wizard
    w.author.set('Maria')
    w.move(1)
    w.move(1)
    pump(root)
    assert w.index == 2
    labels = [x.cget('text') for x in descendants(w.body) if x.winfo_class() == 'TLabel']
    assert '✓ 100% gratuito' in labels and '✓ Sem cartão de crédito' in labels, labels
    assert 'Create credentials' in labels and 'Chave de API' in labels, 'the exact names on Google'
    texts = buttons(w.body)
    assert 'Abrir site para pegar o código  ↗' in texts and 'Colar' in texts, list(texts)
    box = w.boxes['YOUTUBE_API_KEY']
    with patch('receitas.ui.access_code.probe_key', return_value=(True, access_code.OK)):
        root.clipboard_clear()
        root.clipboard_append(GQ)
        box.paste()
        pump(root)
        assert box.state == 'problem' and 'código da Groq' in box.message.get(), box.message.get()
        height = w.content.winfo_height()
        root.clipboard_clear()
        root.clipboard_append(YT + '\n')
        box.paste()
        wait_for(root, lambda: box.state == 'ok', what='the green check in the guide')
        pump(root, 0.2)
        assert w.tested['YOUTUBE_API_KEY'] == YT
        assert abs(w.content.winfo_height() - height) <= 2, 'the page did not jump'
    w.move(1)
    pump(root)
    assert w.title.cget('text') == 'Código de acesso da Groq'
    assert any(x.cget('text') == 'Create API Key' for x in descendants(w.body) if x.winfo_class() == 'TLabel')
    w.w.destroy()
    pump(root)


def tips_and_guide(root, a):
    """A "?" opens its card beside it, closes with Escape; "Como usar" lists every topic."""
    a.rows.append(recipe('cdefghijklm', 'Bolo', status='done'))
    a.refresh()
    if a.current is not None:  # a small window shows only the recipe being reviewed
        a.back_to_list()
    a.update_view()
    pump(root)
    tip = a.list_tip
    wait_for(root, tip.button.winfo_viewable, what='the "?" beside the list title')
    tip.toggle()
    pump(root)
    card = tip.card
    assert card is not None and card.winfo_viewable()
    bx, by = tip.button.winfo_rootx(), tip.button.winfo_rooty()
    assert abs(card.winfo_rootx() - bx) < 400 and 0 < card.winfo_rooty() - by < 80, (card.winfo_rootx(), bx)
    card.event_generate('<Escape>')
    pump(root)
    assert not tip.is_open()
    tip.open()
    pump(root)
    tip.more()
    pump(root)
    assert a.guide_dialog.winfo_exists()
    listbox = next(x for x in descendants(a.guide_dialog) if x.winfo_class() == 'Listbox')
    assert listbox.size() == len(GUIDE)
    assert listbox.curselection() == (topic('Entenda as etiquetas'),)
    listbox.selection_clear(0, 'end')
    listbox.selection_set(topic('Google Drive'))
    listbox.event_generate('<<ListboxSelect>>')
    pump(root)
    title = next(x for x in descendants(a.guide_dialog) if x.winfo_class() == 'TLabel' and
                 str(x.cget('style')) == 'Title.TLabel')  # fmt: skip
    assert title.cget('text') == 'Google Drive'
    assert 'Reconectar Google Drive agora' in a.guide_text.get('1.0', 'end')
    bold = a.guide_text.tag_ranges('button')
    assert bold, 'button names are bold'
    a.guide_dialog.destroy()
    a.rows.clear()
    a.refresh()


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d) / 'dados')
        root.geometry('1200x800+0+0')
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        pump(root)
        for part in (drive_reconnect, fix_code, missing_folder, welcome_codes, tips_and_guide):
            part(root, a, d) if part.__code__.co_argcount == 3 else part(root, a)
            # Leftovers of closed windows are freed here, on Tk's thread (a background thread
            # freeing a Tk variable makes Tk complain).
            gc.collect()
        assert not toplevels(root), [str(w) for w in toplevels(root)]
        a.close()
    print('ok')


if __name__ == '__main__':
    main()
