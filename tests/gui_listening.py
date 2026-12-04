"""Listening to a video without a list, through the real window (network replaced by fakes)."""

import os
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.config.store import ConfigStore
from receitas.domain.extraction import validate_selection
from receitas.services.components import Components
from receitas.ui.app import App
from tests import QUESTIONS
from tests.helpers import descendants, switch_text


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

        fakes = (
            patch(
                'receitas.ui.workers.search.youtube',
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
                'receitas.services.pipeline.extract',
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
        )

        def search(rows=None):
            for f in fakes:
                f.start()
            try:
                a.process() if rows is None else a.start(rows, a.process_worker)
                settle()
            finally:
                for f in reversed(fakes):
                    f.stop()

        def settle(seconds=15):
            deadline = time.time() + seconds
            while time.time() < deadline:
                root.update()
                time.sleep(0.02)
                if not a.busy and not a.events.qsize():
                    for _ in range(10):
                        root.update()
                        time.sleep(0.01)
                    if not a.busy:
                        return

        # 1. First time a video has no list: no question before searching; the batch uses the captions,
        #    then ONE warm question appears. "Agora não" is remembered: never asked again.
        assert not a.settings['audio_consent_asked']
        QUESTIONS.clear()
        search()
        r = a.rows[0]
        assert not audio_file.exists() and r['source_kind'] != 'transcript', r
        assert r.get('audio_offer') is False  # answered
        assert QUESTIONS == ['Ouvir o vídeo para achar os ingredientes?'], QUESTIONS
        assert a.settings['audio_consent_asked'] and not a.settings['auto_transcribe_audio']
        assert ConfigStore(home).load([])[0]['audio_consent_asked']  # saved
        QUESTIONS.clear()
        r.update(status='pending')
        search()
        assert QUESTIONS == [], 'asked twice'

        # 2. Saying yes (the recommended button): saved, and the recipe is listened to right away.
        a.settings.update(audio_consent_asked=False, auto_transcribe_audio=False)
        a.rows[0].update(status='pending', ingredients='', file='')
        answers = []

        def choose(app, title, message, options, icon='help', default=0, escape=None):
            answers.append((title, options[0][0], options[0][2]))
            return True

        with patch('receitas.ui.feedback.choose', side_effect=choose):
            for f in fakes:
                f.start()
            try:
                a.process()
                settle()
                settle()  # the second, automatic reading with the audio
            finally:
                for f in reversed(fakes):
                    f.stop()
        assert answers == [
            (
                'Ouvir o vídeo para achar os ingredientes?',
                'Usar transcrição automática (recomendado para melhor qualidade)',
                'primary',
            )
        ], answers
        assert a.settings['auto_transcribe_audio'] and a.settings['audio_consent_asked']
        assert ConfigStore(home).load([])[0]['auto_transcribe_audio']
        r = a.rows[0]
        assert r['ingredients'] == '2 latas de leite condensado', r
        assert r['source_kind'] == 'transcript' and r['status'] == 'review'
        assert 'O que foi dito no vídeo' in r['transcript']
        assert any('Ouvindo o vídeo' in s for s in steps), steps
        assert 'Baixando o áudio do vídeo… 50%' in steps
        assert 'Escrevendo o que foi falado…' in steps and 'Conferindo a lista…' in steps
        assert not audio_file.exists(), 'the audio is deleted right after'

        # 3. From now on: no question, straight to listening.
        QUESTIONS.clear()
        steps.clear()
        a.rows[0].update(status='pending', ingredients='', file='')
        search()
        assert QUESTIONS == [] and a.rows[0]['source_kind'] == 'transcript'

        # 4. People who already had the pieces from an older version are never asked.
        a.settings.update(audio_consent_asked=False, auto_transcribe_audio=False)
        with patch.object(Components, 'ready', return_value=True):
            a.migrate_audio_consent()
        assert a.settings['auto_transcribe_audio'] and a.settings['audio_consent_asked']

        # Background download of the pieces still works.
        os.environ.pop('ESQUEMATIZADOR_OFFLINE', None)
        try:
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
            if isinstance(x, tk.ttk.Radiobutton) and 'só nas legendas' in switch_text(x)
        )
        radio.invoke()
        next(
            x
            for x in descendants(w)
            if isinstance(x, tk.ttk.Button) and x.cget('text') == 'Salvar configurações'
        ).invoke()
        root.update()
        assert a.settings['transcript_fallback'] and not a.settings['listen_videos']
        assert not a.settings['auto_transcribe_audio'] and a.settings['audio_consent_asked']
        a.close()
    print(
        'Listening: steps on the card, audio deleted, asked once after the first batch, yes re-listens, migration, settings OK'
    )


if __name__ == '__main__':
    main()
