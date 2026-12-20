"""Phase 4 experience: cards and badges, toasts with undo, friendly errors, summary card, updates."""

import json
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.errors import RETRY
from receitas.services.http import ServiceError
from receitas.ui.app import App
from receitas.update.release import Release
from tests.helpers import descendants, switch_text


def wait(root, app, seconds=10):
    deadline = time.monotonic() + seconds
    while app.busy and time.monotonic() < deadline:
        root.update()
        time.sleep(0.01)
    root.update()
    assert not app.busy, 'timed out'


def label_texts(widget):
    return [str(w.cget('text')) for w in descendants(widget) if isinstance(w, tk.ttk.Label)]


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d) / 'state'
        root = tk.Tk()
        a = App(root, home)
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        a.settings['output'] = str(Path(d) / 'out')
        root.geometry('1240x820')
        root.update()

        # Empty day: one welcoming paste card, no list yet.
        assert a.compose.winfo_ismapped() and not a.content.winfo_ismapped()
        assert a.compose_title.cget('text').endswith('Cole aqui o e-mail com os links das receitas ♡')
        assert a.placeholder.winfo_ismapped()

        # A batch where one video is gone and one fails with a bad key.
        a.input.insert(
            '1.0',
            'https://youtu.be/abcdefghijk (Bolo)\nhttps://youtu.be/ABCDEFGHIJK (Torta)\nhttps://youtu.be/Abc123xyz_0 (Pão)',
        )

        def fetch(ids, key, **_):
            return {
                i: {'title': 'Receita', 'channelTitle': 'Canal', 'description': '2 ovos'}
                for i in ids
                if i != 'Abc123xyz_0'
            }

        def extract(r, s, k):
            if r['id'] == 'ABCDEFGHIJK':
                raise ServiceError('groq_key_invalid', detail='status 401 groq')
            return {
                'ingredients': '2 ovos',
                'evidence': [{'line': 1, 'quote': '2 ovos', 'pos': 0}],
                'status': 'grounded',
                'note': '',
            }

        with (
            patch('receitas.ui.workers.search.youtube', side_effect=fetch),
            patch('receitas.services.pipeline.extract', side_effect=extract),
            patch('receitas.ui.feedback.show_error') as show_error,
        ):
            a.process()
            assert a.progress_card.winfo_manager(), 'calm progress card while working'
            assert a.progress_title.get() == 'Buscando receitas'
            wait(root, a)
        assert not a.progress_card.winfo_ismapped()
        assert a.content.winfo_ismapped() and a.compose_mode is True, 'paste card becomes a slim row'
        kinds = {vid: a.recipes.card(vid).state_kind for vid in a.recipes.get_children()}
        assert kinds == {'abcdefghijk': 'ready', 'ABCDEFGHIJK': 'attention', 'Abc123xyz_0': 'attention'}, (
            kinds
        )
        torta = a.recipes.card('ABCDEFGHIJK')
        assert torta.badge.cget('text').strip() == 'Precisa de você'
        assert 'Groq não aceitou o código' in torta.reason.cget('text'), 'reason shown right on the card'
        # The summary card replaces the old pop-up.
        assert a.summary_card.winfo_ismapped()
        assert a.summary_title.get() == 'Pronto! 3 receitas buscadas'
        assert '2 precisam de você' in a.summary_text.get()
        assert not show_error.called, 'problems with single recipes stay on their cards, no interruption'

        # Selecting a card reveals the review panel with the inline explanation.
        a.recipes.selection_set('ABCDEFGHIJK')
        root.update()
        assert a.review_panel.winfo_ismapped() and a.detailsbtn.winfo_ismapped()
        assert a.notebox.cget('style') == 'Attention.TFrame'
        # "Entender o problema" opens the real three-part window, with a working retry.
        a.show_note()
        root.update()
        assert a.last_error['kind'] == 'groq_key_invalid'
        dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_exists())
        texts = label_texts(dialog)
        for heading in ('O que aconteceu', 'Por que isso costuma acontecer', 'O que tentar agora'):
            assert heading in texts, texts
        assert not any('401' in t or 'HTTP' in t for t in texts), 'no codes on screen'
        buttons = {w.cget('text'): w for w in descendants(dialog) if isinstance(w, tk.ttk.Button)}
        assert 'Mostrar detalhes técnicos' in buttons and 'Abrir Configurações' in buttons
        buttons['Mostrar detalhes técnicos'].invoke()
        root.update()
        assert buttons['Mostrar detalhes técnicos'].cget('text') == 'Ocultar detalhes técnicos'
        buttons['Fechar'].invoke()
        root.update()
        actions = a.error_actions(a.get('ABCDEFGHIJK'))
        with (
            patch('receitas.ui.workers.search.youtube', side_effect=fetch),
            patch(
                'receitas.services.pipeline.extract',
                return_value={'ingredients': '3 ovos', 'evidence': [], 'status': 'review', 'note': ''},
            ),
        ):
            actions[RETRY]()
            wait(root, a)
        assert a.get('ABCDEFGHIJK')['ingredients'] == '3 ovos' and not a.get('ABCDEFGHIJK')['error_kind']

        # Removing is immediate and can be undone from the toast.
        a.recipes.selection_set('abcdefghijk')
        a.remove()
        root.update()
        assert 'abcdefghijk' not in a.recipes.get_children()
        toast = a.toaster.active[-1]
        assert toast['text'].endswith('saiu da lista.')
        a.toaster._act(toast)
        root.update()
        assert a.recipes.get_children()[0] == 'abcdefghijk', 'back in the same place'
        assert 'A receita voltou para a lista.' in a.toaster.history

        # Update window: "Depois" snoozes; "Atualizar agora" prepares, saves and hands over.
        release = Release('99.0.0', '• Novidades boas.', 'https://x', 'https://x')
        dialog = a.show_update(release)
        root.update()
        assert 'Atualização encontrada' in label_texts(dialog.window)
        dialog.later()
        assert json.loads((home / 'update-state.json').read_text())['snoozed_version'] == '99.0.0'
        assert not dialog.window.winfo_exists()

        class FakeInstaller:
            def __init__(self, rel, app_dir, progress=None, cancel=None, **_):
                self.progress = progress
                self.launched = None

            def prepare(self):
                self.progress(0.5, 'Baixando… 50%')
                return Path(d) / 'staging'

            def launch_apply(self, staging, pid=None):
                self.launched = staging

        with (
            patch('receitas.ui.updates.installer.Installer', FakeInstaller),
            patch('receitas.ui.updates.installer.install_dir', return_value=Path(d)),
        ):
            dialog = a.show_update(release)
            dialog.start()
            deadline = time.monotonic() + 5
            while not getattr(a, 'closed', False) and time.monotonic() < deadline:
                try:
                    root.update()
                except tk.TclError:
                    break
                time.sleep(0.01)
        assert getattr(a, 'closed', False), 'the app closes so the new version can take its place'
        assert a.update_installer.launched == Path(d) / 'staging'

        # The settings switch for automatic checks is saved to disk.
        root = tk.Tk()
        b = App(root, home)
        root.update()
        assert len(b.rows) == 3, 'history survives the update hand-over'
        b.settings_window('updates')
        root.update()
        switch = next(
            w
            for w in descendants(b.settings_dialog)
            if isinstance(w, tk.ttk.Checkbutton)
            and 'Verificar atualizações automaticamente' in switch_text(w)
        )
        assert switch.winfo_viewable()
        switch.invoke()
        next(
            w
            for w in descendants(b.settings_dialog)
            if isinstance(w, tk.ttk.Button) and w.cget('text') == 'Salvar configurações'
        ).invoke()
        root.update()
        saved = json.loads((home / 'config.json').read_text())
        assert saved['settings']['auto_update_check'] is False
        assert 'Configurações salvas ✓' in b.toaster.history
        with patch('receitas.ui.updates.installer.is_packaged', return_value=True):
            assert not b.schedule_update_check(), 'turned off means no automatic check'
        b.close()
    print(
        'Experience GUI: cards/badges, inline reasons, summary card, friendly error + retry, undo toast, update window, settings switch OK'
    )


if __name__ == '__main__':
    main()
