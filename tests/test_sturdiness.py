"""3.12 sturdiness: the day summary index, PDF clean-up, update hand-over, shared patience for
rate limits, bounded thumbnails and protected keys."""

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.config import store
from receitas.config.store import ConfigStore, open_keys, seal_keys
from receitas.services import http
from receitas.storage import index
from receitas.system import word
from receitas.ui import cards
from receitas.update import installer


def write_day(home, iso, rows):
    folder = Path(home) / 'days'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{iso}.json').write_text(json.dumps(rows), encoding='utf-8')


class DayIndexTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)

    def test_summary_keeps_only_what_search_needs(self):
        write_day(self.home, '2026-01-02', [{'id': 'abcdefghijk', 'name': 'Bolo', 'description': 'x' * 5000}])
        rows = index.day_summary(self.home, '2026-01-02')
        self.assertEqual(rows, [{'id': 'abcdefghijk', 'name': 'Bolo'}])
        self.assertTrue(index.index_file(self.home, '2026-01-02').is_file())

    def test_summary_is_rebuilt_when_the_day_changes(self):
        write_day(self.home, '2026-01-02', [{'id': 'abcdefghijk', 'name': 'Bolo'}])
        index.day_summary(self.home, '2026-01-02')
        write_day(self.home, '2026-01-02', [{'id': 'abcdefghijk', 'name': 'Bolo de fubá, receita nova'}])
        self.assertEqual(index.day_summary(self.home, '2026-01-02')[0]['name'], 'Bolo de fubá, receita nova')

    def test_damaged_summary_or_day_is_survived(self):
        write_day(self.home, '2026-01-02', [{'id': 'abcdefghijk', 'name': 'Bolo'}])
        index.index_file(self.home, '2026-01-02').parent.mkdir(parents=True, exist_ok=True)
        index.index_file(self.home, '2026-01-02').write_text('{não é json', encoding='utf-8')
        self.assertEqual(index.day_summary(self.home, '2026-01-02')[0]['name'], 'Bolo')
        (self.home / 'days' / '2026-01-03.json').write_text('[quebrado', encoding='utf-8')
        self.assertEqual(list(index.all_summaries(self.home)), ['2026-01-02'])

    def test_find_video_returns_the_most_recent_other_day(self):
        write_day(self.home, '2026-01-02', [{'id': 'abcdefghijk', 'name': 'Bolo', 'file': 'a.docx'}])
        write_day(self.home, '2026-02-02', [{'id': 'abcdefghijk', 'name': 'Bolo', 'file': 'b.docx'}])
        write_day(self.home, '2026-03-02', [{'id': 'abcdefghijk', 'name': 'Bolo'}])
        iso, row = index.find_video(self.home, 'abcdefghijk', skip_day='2026-03-02')
        self.assertEqual((iso, row['file']), ('2026-02-02', 'b.docx'))
        self.assertIsNone(index.find_video(self.home, 'zzzzzzzzzzz'))

    def test_saved_days_ignores_other_files(self):
        write_day(self.home, '2026-01-02', [])
        (self.home / 'days' / 'notas.json').write_text('[]', encoding='utf-8')
        self.assertEqual(index.saved_days(self.home), ['2026-01-02'])


class WordCleanupTests(unittest.TestCase):
    """A stuck Word is closed (only the one started for the PDF or the print window)."""

    def test_closes_only_the_word_it_started_when_stuck(self):
        running = [{100}]  # her own Word, open before
        closed = []

        def opener():
            running.append({100, 200})
            return SimpleWord(hang=True)

        with self.assertRaises(word.WordStuck):
            word.with_word(
                lambda w, started: w.wait(),
                timeout=0.3,
                opener=opener,
                processes=lambda: running[-1],
                finish=lambda: None,
                closer=lambda pids: closed.append(set(pids)) or [],
            )
        self.assertEqual(closed, [{200}])

    def test_word_always_quits_and_errors_come_back(self):
        app = SimpleWord()
        with self.assertRaises(ValueError):
            word.with_word(
                lambda w, started: (_ for _ in ()).throw(ValueError('documento')),
                timeout=5,
                opener=lambda: app,
                processes=set,
                finish=lambda: None,
            )
        self.assertTrue(app.quit_called)

    def test_no_word_installed(self):
        for code in (-2147221164, -2147221005):  # class not registered / unknown class name

            def missing(code=code):
                raise OSError(code, 'Word não está instalado')

            with self.subTest(code=code), self.assertRaises(word.WordMissing):
                word.with_word(
                    lambda w, s: None, timeout=5, opener=missing, processes=set, finish=lambda: None
                )

    def test_close_processes_survives_one_already_gone(self):
        def kill(pid, sig):
            if pid == 34:
                raise ProcessLookupError()

        self.assertEqual(word.close_processes({12, 34}, kill=kill), [12])


class SimpleWord:
    def __init__(self, hang=False):
        self.hang = hang
        self.quit_called = False
        self.release = threading.Event()

    def wait(self):
        if self.hang:
            self.release.wait(2)

    def Quit(self, _save=0):  # noqa: N802 (Word's name)
        self.quit_called = True


class UpdateHandOverTests(unittest.TestCase):
    def test_reset_environment_for_the_next_frozen_program(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('PYINSTALLER_RESET_ENVIRONMENT', None)
            installer.fresh_environment()
            self.assertEqual(os.environ['PYINSTALLER_RESET_ENVIRONMENT'], '1')

    def test_translocated_mac_app_is_explained_before_downloading(self):
        work = installer.Installer.__new__(installer.Installer)
        work.kind = 'macos'
        work.app_dir = Path('/private/var/folders/x/AppTranslocation/ABC/d/Esquematizador.app')
        self.assertEqual(work.location_problem(), 'update_mac_location')

    def test_appimage_in_folder_she_cannot_write(self):
        with tempfile.TemporaryDirectory() as d:
            work = installer.Installer.__new__(installer.Installer)
            work.kind = 'appimage'
            work.app_dir = Path(d) / 'Esquematizador.AppImage'
            self.assertIsNone(work.location_problem())
            with patch.object(installer.os, 'access', return_value=False):
                self.assertEqual(work.location_problem(), 'update_linux_location')

    def test_windows_has_no_location_problem(self):
        work = installer.Installer.__new__(installer.Installer)
        work.kind = 'windows'
        work.app_dir = Path('C:/Arquivos/Esquematizador')
        self.assertIsNone(work.location_problem())

    def test_new_problem_kinds_are_written_in_plain_portuguese(self):
        from receitas.errors import describe

        for kind in ('update_mac_location', 'update_linux_location'):
            text = describe(kind)
            self.assertTrue(text.title and text.what and text.why and text.steps)

    def test_inno_cancel_reopens_calmly(self):
        script = (Path(__file__).resolve().parent.parent / 'installer/windows/esquematizador.iss').read_text(
            encoding='utf-8-sig'
        )
        self.assertIn('CancelButtonClick', script)
        self.assertIn(installer.UPDATE_CANCELLED_FLAG, script)


class PatienceTests(unittest.TestCase):
    def test_patience_is_shared_by_helper_threads(self):
        patience = http.Patience(100)
        seen = []
        with http.waiting_notice(seen.append, patience):
            worker = threading.Thread(target=http.carry(lambda: http.current_context()[1].spend(30)))
            worker.start()
            worker.join()
            http.carry(lambda: http._notify_wait(5))()
        self.assertEqual(patience.remaining(), 70)
        self.assertEqual(seen, [5])
        self.assertIsNone(http.current_context())

    def test_shared_pause_ends_with_a_small_random_stagger(self):
        patience = http.Patience(60)
        sleeps = []
        with (
            patch.object(http, '_groq_until', time.monotonic() + 2),
            patch.object(http, '_sleep', side_effect=lambda s, c=None: sleeps.append(s)),
            patch.object(http.time, 'monotonic', side_effect=[0.0, 1.0, 5.0]),
            patch.object(http.random, 'uniform', return_value=0.7),
        ):
            http._groq_until = 2.0
            waited = http._wait_groq(None, None, patience)
        self.assertEqual(sleeps, [1.0, 1.0, 0.7])
        self.assertAlmostEqual(waited, 2.7)
        self.assertAlmostEqual(patience.remaining(), 57.3)

    def test_a_pause_longer_than_the_patience_left_reports_busy(self):
        patience = http.Patience(10)
        with patch.object(http, '_groq_until', 0.0), patch.object(http.time, 'monotonic', return_value=0.0):
            http._groq_until = 60.0
            with self.assertRaises(http.ServiceError) as caught:
                http._wait_groq(None, None, patience)
        self.assertEqual(caught.exception.kind, 'busy')


class ThumbnailTests(unittest.TestCase):
    def test_old_thumbnails_are_pruned_recent_kept(self):
        with tempfile.TemporaryDirectory() as d:
            cache = cards.ThumbnailCache(d, lambda vid: None, enabled=False)
            self.addCleanup(cache.shutdown)
            old, new = Path(d) / 'aaaaaaaaaaa.jpg', Path(d) / 'bbbbbbbbbbb.jpg'
            old.write_bytes(b'x')
            new.write_bytes(b'x')
            now = time.time()
            os.utime(old, (now - 100 * 86400, now - 100 * 86400))
            self.assertEqual(cache.prune(now=now), 1)
            self.assertFalse(old.exists())
            self.assertTrue(new.exists())

    def test_memory_cache_is_bounded(self):
        self.assertLessEqual(cards.MAX_READY, 500)

    def test_forget_thumbnails_keeps_the_current_list(self):
        class FakeApp:
            pass

        app = FakeApp()
        app._thumb_photos = {('a', 1, 0): 1, ('b', 1, 0): 2, ('placeholder', 1, 0): 3}
        cards.forget_thumbnails(app, {'a'})
        self.assertEqual(set(app._thumb_photos), {('a', 1, 0), ('placeholder', 1, 0)})


def fake_protect(data):
    return b'P' + data[::-1]


def fake_unprotect(blob):
    return blob[1:][::-1] if blob[:1] == b'P' else None


class ProtectedKeysTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.keys = {'YOUTUBE_API_KEY': 'chave-yt-exemplo', 'GROQ_API_KEY': 'chave-groq-exemplo'}

    def windows(self):
        return patch.multiple(
            store.secrets, available=lambda: True, protect=fake_protect, unprotect=fake_unprotect
        )

    def test_keys_are_never_written_in_plain_text_on_windows(self):
        with self.windows():
            cfg = ConfigStore(self.home)
            settings, _keys, _ = cfg.load([])
            cfg.save(settings, self.keys)
            raw = (self.home / 'config.json').read_text(encoding='utf-8')
            self.assertNotIn('chave-yt-exemplo', raw)
            self.assertIn('protected_keys', raw)
            _settings, keys, _ = ConfigStore(self.home).load([])
        self.assertEqual(keys['YOUTUBE_API_KEY'], 'chave-yt-exemplo')
        self.assertEqual(keys['GROQ_API_KEY'], 'chave-groq-exemplo')

    def test_plain_keys_from_before_are_protected_on_first_start(self):
        cfg = ConfigStore(self.home)
        with patch.object(store.secrets, 'available', return_value=False):  # as saved before 3.12
            settings, _keys, _ = cfg.load([])
            cfg.save(settings, self.keys)
        self.assertIn('chave-yt-exemplo', (self.home / 'config.json').read_text(encoding='utf-8'))
        with self.windows():
            _settings, keys, _ = ConfigStore(self.home).load([])
        self.assertEqual(keys['YOUTUBE_API_KEY'], 'chave-yt-exemplo')
        self.assertNotIn('chave-yt-exemplo', (self.home / 'config.json').read_text(encoding='utf-8'))

    def test_keys_from_another_computer_are_asked_again_calmly(self):
        with self.windows():
            sealed = seal_keys(self.keys)
            problems = []
            data = {
                'version': store.CONFIG_VERSION,
                'settings': {},
                'keys': {},
                'protected_keys': 'X' + sealed,
            }
            _settings, keys = store.clean_config(data, problems)
        self.assertIn('keys', problems)
        self.assertFalse(keys.get('YOUTUBE_API_KEY'))
        self.assertIsNone(open_keys('não é base64!'))

    def test_keys_windows_wont_open_once_are_kept_for_the_next_start(self):
        with self.windows():
            cfg = ConfigStore(self.home)
            settings, _keys, _ = cfg.load([])
            cfg.save(settings, self.keys)
        with patch.multiple(
            store.secrets, available=lambda: True, protect=fake_protect, unprotect=lambda b: None
        ):
            hiccup = ConfigStore(self.home)  # a slow login: Windows refuses this time
            notices = []
            settings, keys, _ = hiccup.load(notices)
            self.assertFalse(keys.get('YOUTUBE_API_KEY'))
            hiccup.save(dict(settings, theme='dark'), keys)  # she changes any setting meanwhile
        with self.windows():
            settings, keys, _ = ConfigStore(self.home).load([])  # the next start works again
        self.assertEqual(keys['YOUTUBE_API_KEY'], 'chave-yt-exemplo')
        self.assertEqual(settings['theme'], 'dark')

    def test_new_keys_replace_the_ones_that_would_not_open(self):
        with self.windows():
            cfg = ConfigStore(self.home)
            settings, _keys, _ = cfg.load([])
            cfg.save(settings, self.keys)
        with patch.multiple(
            store.secrets, available=lambda: True, protect=fake_protect, unprotect=lambda b: None
        ):
            again = ConfigStore(self.home)
            settings, _keys, _ = again.load([])
            again.save(settings, {'YOUTUBE_API_KEY': 'nova-yt', 'GROQ_API_KEY': 'nova-groq'})
            self.assertIsNone(again.unopened_keys)
        with self.windows():
            _settings, keys, _ = ConfigStore(self.home).load([])
        self.assertEqual(keys['YOUTUBE_API_KEY'], 'nova-yt')

    def test_nothing_is_sealed_off_windows(self):
        with patch.object(store.secrets, 'available', return_value=False):
            self.assertIsNone(seal_keys(self.keys))
        with self.windows():
            self.assertIsNone(seal_keys({'YOUTUBE_API_KEY': '', 'GROQ_API_KEY': ''}))  # nothing to protect

    @unittest.skipUnless(os.name == 'nt', 'Windows only')
    def test_real_windows_round_trip(self):
        from receitas.system import secrets

        blob = secrets.protect(b'segredo de teste')
        self.assertIsNotNone(blob)
        self.assertNotIn(b'segredo de teste', blob)
        self.assertEqual(secrets.unprotect(blob), b'segredo de teste')
        self.assertIsNone(secrets.unprotect(b'lixo'))


if __name__ == '__main__':
    unittest.main()
