"""Real Tk + DOCX: first-run tour, transcript, and protected in-place updates."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from docx import Document

from receitas.ui.app import App
from tests.helpers import descendants


def main():
    with (
        tempfile.TemporaryDirectory() as d,
        patch('receitas.ui.feedback.ask', return_value=True),
        patch('receitas.ui.feedback.show_error'),
        patch('receitas.ui.feedback.show_error'),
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
            if isinstance(w, tk.ttk.Button) and w.cget('text') == 'Rever o guia de boas-vindas'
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

        def spoken(recipe, sources, s, k):
            from receitas.domain.spoken import validate_spoken

            raw = {
                'status': 'revisar',
                'items': [
                    {'fonte': 'legenda', 'line': 1, 'quote': '2 ovos', 'texto': '2 ovos'},
                    {'fonte': 'legenda', 'line': 2, 'quote': '1 limão', 'texto': '1 limão'},
                ],
                'reason': '',
            }
            return validate_spoken(raw, sources)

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
                'receitas.ui.workers.search.youtube',
                return_value={
                    'abcdefghijk': {'title': 'Bolo', 'channelTitle': 'Canal', 'description': 'Inscreva-se!'}
                },
            ),
            patch('receitas.services.pipeline.extract', side_effect=extract),
            patch('receitas.services.transcript.fetch_transcript', return_value='2 ovos\n1 limão'),
            patch('receitas.services.groq.spoken_select', side_effect=spoken),
            patch(
                'receitas.services.groq.spoken_audit', side_effect=lambda recipe, sources, first, s, k: first
            ),
        ):
            a.process()
            wait()
        r = a.rows[0]
        assert r['source_kind'] == 'transcript' and r['export_warning']
        assert Path(r['file']).name == 'Bolo de limão.docx'
        assert a.recipes.card(r['id']).title_text.endswith('Bolo de limão')
        a.recipes.selection_set(r['id'])
        root.update()
        assert r['list_source'] == 'captions' and a.source_title.get() == 'Legendas do vídeo', (
            a.source_title.get()
        )
        assert a.videobtn.winfo_ismapped()
        assert a.clearbtn.winfo_ismapped() or a.compact_layout, 'small screens show one pane at a time'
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
                'receitas.ui.workers.search.youtube',
                return_value={
                    'abcdefghijk': {
                        'title': 'Bolo',
                        'channelTitle': 'Canal',
                        'description': '2 ovos\n1 limão',
                    }
                },
            ),
            patch('receitas.services.pipeline.extract', side_effect=extract),
        ):
            a.retry()
            wait()
        assert r['file'] == str(paths[0]) and r['document_dirty']
        assert '3 ovos' in [p.text for p in Document(paths[0]).paragraphs]
        root.geometry('850x580')
        root.update()
        # Small window: the open recipe gets the whole screen, with a way back to the list.
        assert a.videobtn.winfo_ismapped() and a.reviewbtn.winfo_ismapped() and a.backbtn.winfo_ismapped()
        assert a.videobtn.winfo_height() > 10
        a.back_to_list()
        root.update()
        assert a.clearbtn.winfo_ismapped() and not a.review_panel.winfo_ismapped()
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
