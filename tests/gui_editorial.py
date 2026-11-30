"""Real Tk + DOCX: first-run tour, transcript, and protected in-place updates."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from docx import Document

from receitas.ui.app import App
from tests.gui_polish import descendants


def main():
    with (
        tempfile.TemporaryDirectory() as d,
        patch('receitas.ui.app.messagebox.askyesno', return_value=True),
        patch('receitas.ui.app.messagebox.showwarning'),
        patch('receitas.ui.app.messagebox.showerror'),
    ):
        home = Path(d) / 'state'
        drive = Path(d) / 'drive'
        drive.mkdir()
        root = tk.Tk()
        a = App(root, home)
        root.update()
        a.offer_onboarding(True)
        root.after(300, lambda: None)
        time.sleep(0.3)
        root.update()
        assert a.intro_dialog.winfo_exists()
        a.intro_dialog.destroy()
        a.offer_onboarding(True)
        root.update()
        assert not a.intro_dialog.winfo_exists()
        a.help()
        root.update()
        next(
            w
            for w in descendants(a.guide_dialog)
            if isinstance(w, tk.ttk.Button) and w.cget('text') == 'Introdução guiada'
        ).invoke()
        root.update()
        assert a.intro_dialog.winfo_exists()
        a.intro_dialog.destroy()
        a.guide_dialog.destroy()
        a.settings.update(
            auto_generate=True,
            output=str(Path(d) / 'out'),
            drive_mode='sync',
            sync_path=str(drive),
            auto_upload=True,
            author='Maria Teste',
        )
        a.update_mode()
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        a.input.insert('1.0', 'https://youtu.be/abcdefghijk (Bolo de Limão)')

        def extract(r, s, k):
            if r['description'] == '2 ovos\n1 limão':
                return {
                    'ingredients': '2 ovos\n1 limão',
                    'status': 'grounded',
                    'evidence': [{'line': 1, 'quote': '2 ovos'}],
                    'note': '',
                }
            return {'ingredients': '', 'status': 'review', 'evidence': [], 'note': 'Sem lista.'}

        def wait():
            end = time.monotonic() + 12
            while a.busy and time.monotonic() < end:
                root.update()
                time.sleep(0.02)
            root.update()
            assert not a.busy

        with (
            patch(
                'receitas.ui.workers.youtube',
                return_value={
                    'abcdefghijk': {'title': 'Bolo', 'channelTitle': 'Canal', 'description': 'Inscreva-se!'}
                },
            ),
            patch('receitas.ui.workers.extract', side_effect=extract),
            patch('receitas.services.transcript.fetch_transcript', return_value='2 ovos\n1 limão'),
        ):
            a.process()
            wait()
        r = a.rows[0]
        assert r['source_kind'] == 'transcript' and r['export_warning']
        assert Path(r['file']).name == 'Bolo de limão.docx'
        assert a.tree.item(r['id'], 'text').endswith('Bolo de limão')
        a.load_editor(r['id'])
        root.update()
        assert a.source_title.get() == 'Transcrição do vídeo'
        assert a.videobtn.winfo_ismapped() and a.clearbtn.winfo_ismapped()
        assert a.reviewbtn.cget('text') == 'Atualizar documento'
        paths = [Path(r['file']), Path(r['uploaded'])]
        for p in paths:
            doc = Document(p)
            i = next(i for i, v in enumerate(doc.paragraphs) if v.text == 'Modo de preparo')
            doc.paragraphs[i + 1].text = 'Preparo já escrito.'
            doc.save(p)
        a.ingredients.delete('1.0', 'end')
        a.ingredients.insert('1.0', '3 ovos\n1 limão')
        root.update()
        assert a.editor_dirty
        a.save_review()
        assert r['document_dirty'] and r['file'] == str(paths[0])
        assert a.reviewbtn.cget('text') == 'Atualizar documento'
        a.approve()
        wait()
        assert r['approved'] and not r['document_dirty'] and not r['export_warning']
        assert r['file'] == str(paths[0])
        assert not r['remote_update_required']
        for p in paths:
            text = [x.text for x in Document(p).paragraphs]
            assert 'Preparo já escrito.' in text and '3 ovos' in text and 'CONFERIR LISTA:' not in text
        assert len(list((home / 'document-backups').rglob('*.docx'))) == 2
        # A successful re-extraction must not detach the existing document or overwrite it automatically.
        with (
            patch(
                'receitas.ui.workers.youtube',
                return_value={
                    'abcdefghijk': {
                        'title': 'Bolo',
                        'channelTitle': 'Canal',
                        'description': '2 ovos\n1 limão',
                    }
                },
            ),
            patch('receitas.ui.workers.extract', side_effect=extract),
        ):
            a.retry()
            wait()
        assert r['file'] == str(paths[0]) and r['document_dirty']
        assert '3 ovos' in [p.text for p in Document(paths[0]).paragraphs]
        root.geometry('850x580')
        root.update()
        assert a.videobtn.winfo_ismapped() and a.clearbtn.winfo_ismapped()
        assert a.videobtn.winfo_height() > 10 and a.clearbtn.winfo_height() > 10
        a.close()
        root = tk.Tk()
        a = App(root, home)
        root.update()
        a.offer_onboarding(False)
        assert a.rows[0]['document_dirty']
        assert not hasattr(a, 'intro_dialog')
        a.close()
        print(
            'Editorial GUI: one-time tour, replay, captions, sentence case, same-file local + synchronized updates, backup, re-extraction safety, small-window video button, restart OK'
        )


if __name__ == '__main__':
    main()
