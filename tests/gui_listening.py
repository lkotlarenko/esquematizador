"""Listening to a video without a list, through the real window (network replaced by fakes)."""

import os
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.domain.extraction import validate_selection
from receitas.services.components import Components
from receitas.ui.app import App
from tests import QUESTIONS
from tests.gui_polish import descendants


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d) / 'dados'
        root = tk.Tk()
        a = App(root, home)
        a.settings.update(auto_generate=False, output=str(Path(d) / 'out'))
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        a.input.insert('1.0', 'https://youtu.be/abcdefghijk (Pudim)')
        steps = []
        original_put = a.events.put

        def put(event):
            if event[0] == 'step':
                steps.append(event[1][1])
            original_put(event)

        a.events.put = put
        audio_file = home / 'audio-temp' / 'abcdefghijk.m4a'

        def download(video_id, components, folder, cancel=None, progress=None, **_):
            Path(folder).mkdir(parents=True, exist_ok=True)
            audio_file.write_bytes(b'audio')
            progress(50.0)
            return audio_file

        def spoken(recipe, sources, settings, key):
            from receitas.domain.spoken import validate_spoken

            raw = {
                'status': 'revisar',
                'items': [
                    {
                        'fonte': 'fala',
                        'line': 1,
                        'quote': 'duas latas de leite condensado',
                        'texto': '2 latas de leite condensado',
                    },
                ],
                'reason': '',
            }
            return validate_spoken(raw, sources)

        with (
            patch(
                'receitas.ui.workers.youtube',
                return_value={
                    'abcdefghijk': {
                        'title': 'Pudim',
                        'channelTitle': 'Canal',
                        'description': 'Inscreva-se!',
                        'duration': 'PT6M',
                    }
                },
            ),
            patch(
                'receitas.ui.workers.extract',
                side_effect=lambda r, s, k: validate_selection(
                    {'status': 'ausente', 'items': [], 'reason': ''}, r['description']
                ),
            ),
            patch.object(Components, 'ready', return_value=True),
            patch('receitas.services.listen.caption_lines', return_value={}),
            patch('receitas.services.listen.download_audio', side_effect=download),
            patch(
                'receitas.services.listen.transcribe',
                return_value={1: 'aí você usa duas latas de leite condensado'},
            ),
            patch('receitas.services.groq.spoken_select', side_effect=spoken),
            patch('receitas.services.groq.spoken_audit', side_effect=lambda r, s, p, st, k: p),
        ):
            a.process()
            deadline = time.time() + 15
            while a.busy and time.time() < deadline:
                root.update()
                time.sleep(0.02)
        r = a.rows[0]
        assert r['ingredients'] == '2 latas de leite condensado', r
        assert r['source_kind'] == 'transcript' and r['status'] == 'review'
        assert 'O que foi dito no vídeo' in r['transcript']
        assert any('Ouvindo o vídeo' in s for s in steps), steps
        assert 'Baixando o áudio do vídeo… 50%' in steps
        assert 'Escrevendo o que foi falado…' in steps and 'Conferindo a lista…' in steps
        assert not audio_file.exists(), 'the audio is deleted right after'

        # The one-time question (the test answers "Agora não"): listening is turned off, asked once.
        os.environ.pop('ESQUEMATIZADOR_OFFLINE', None)
        try:
            QUESTIONS.clear()
            assert not a.offer_listening_pieces()
            assert QUESTIONS == ['Ouvir os vídeos que não têm a lista?'] and not a.settings['listen_videos']
            a.settings['listen_videos'] = True
            assert not a.offer_listening_pieces() and QUESTIONS == ['Ouvir os vídeos que não têm a lista?']
            with patch.object(Components, 'install') as install:
                done = []
                a.download_listening_pieces(done=done.append)
                deadline = time.time() + 5
                while not done and time.time() < deadline:
                    root.update()
                    time.sleep(0.02)
                assert done == [None] and install.called
        finally:
            os.environ['ESQUEMATIZADOR_OFFLINE'] = '1'

        # Settings: "Procurar só nas legendas".
        a.settings_window('ai')
        root.update()
        w = a.settings_dialog
        radio = next(
            x
            for x in descendants(w)
            if isinstance(x, tk.ttk.Radiobutton) and 'só nas legendas' in x.cget('text')
        )
        radio.invoke()
        next(
            x
            for x in descendants(w)
            if isinstance(x, tk.ttk.Button) and x.cget('text') == 'Salvar configurações'
        ).invoke()
        root.update()
        assert a.settings['transcript_fallback'] and not a.settings['listen_videos']
        a.close()
    print('Listening: steps on the card, audio deleted, one-time question, background pieces, settings OK')


if __name__ == '__main__':
    main()
