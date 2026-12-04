"""Tentar enviar novamente: only the documents that didn't reach Google Drive are sent again (no
new search, no new file), from the recipe's note, the summary card, the ⋯ menu and the error
window's "Tentar novamente"."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.domain.parsing import parse_email
from receitas.errors import RETRY
from receitas.services.http import ServiceError
from receitas.ui.app import App


def pump(root, until, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        if until():
            return True
        time.sleep(0.02)
    return False


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        drive = home / 'Drive'
        drive.mkdir()
        root = tk.Tk()
        a = App(root, home)
        a.settings.update(drive_mode='sync', sync_path=str(drive), output=str(home / 'Receitas'))
        root.update()
        docs = home / 'Receitas'
        docs.mkdir()
        for ch in 'abc':
            row = parse_email(f'https://youtu.be/{ch * 11}')[0][0]
            doc = docs / f'Receita {ch}.docx'
            doc.write_bytes(b'documento ' + ch.encode())
            row.update(
                name=f'Receita {ch}',
                channel='Canal',
                ingredients='2 ovos',
                approved=True,
                status='saved',
                file=str(doc),
            )
            a.rows.append(row)
        a.persist()
        a.refresh()

        # The first send fails for two of them (Drive was busy).
        real_sync = __import__('receitas.ui.workers.uploads', fromlist=['sync_local']).sync_local
        flaky = {'aaaaaaaaaaa', 'bbbbbbbbbbb'}

        def sometimes(path, root_folder, iso):
            if any(v[0] in Path(path).stem[-1] for v in flaky):
                raise ServiceError('drive_failed', detail='ocupado')
            return real_sync(path, root_folder, iso)

        with patch('receitas.ui.workers.uploads.sync_local', side_effect=sometimes):
            a.upload()
            assert pump(root, lambda: not a.busy)
        failed = a.failed_uploads()
        assert sorted(r['id'][0] for r in failed) == ['a', 'b'], [r['id'] for r in failed]
        assert a.summary and a.summary.get('resend') == 2, a.summary
        assert a.summary_resend_btn.winfo_manager()
        assert a.summary_resend_btn.cget('text') == 'Tentar enviar novamente (2)'

        # The recipe's note offers it too; the error window's "Tentar novamente" never searches.
        a.recipes.selection_set('aaaaaaaaaaa')
        root.update()
        assert a.resendbtn.winfo_manager() and a.resendbtn.cget('text') == 'Tentar enviar novamente'
        actions = a.error_actions(a.get('aaaaaaaaaaa'))
        searched, sent = [], []
        with (
            patch.object(a, 'process_worker', side_effect=lambda *x: searched.append(1)),
            patch.object(a, 'retry', side_effect=lambda *x, **k: searched.append(1)),
            patch.object(
                a,
                'start',
                side_effect=lambda rows, worker: sent.append(([r['id'] for r in rows], worker.__name__)),
            ),
        ):
            actions[RETRY]()
            a.reupload()
        assert not searched, 'never a new search'
        assert sent == [
            (['aaaaaaaaaaa'], 'upload_worker'),
            (['aaaaaaaaaaa', 'bbbbbbbbbbb'], 'upload_worker'),
        ], sent

        # Now Drive answers: only the two failed ones go, and nothing new appears on this computer.
        before = sorted(p.name for p in docs.iterdir())
        sent_paths = []
        with patch(
            'receitas.ui.workers.uploads.sync_local',
            side_effect=lambda p, r, i: sent_paths.append(Path(p).name) or real_sync(p, r, i),
        ):
            a.summary_resend_btn.invoke()
            assert pump(root, lambda: not a.busy)
        assert sorted(sent_paths) == ['Receita a.docx', 'Receita b.docx'], sent_paths
        assert a.failed_uploads() == []
        assert sorted(p.name for p in docs.iterdir()) == before
        assert all(r['status'] == 'uploaded' for r in a.rows), [r['status'] for r in a.rows]
        root.update()
        assert not a.resendbtn.winfo_manager()
        a.close()
    print('gui_drive_retry ok')


if __name__ == '__main__':
    main()
