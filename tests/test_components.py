"""Listening pieces (yt-dlp + Deno): checksums in every published layout, extraction, self-healing."""

import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from receitas.errors import AppError
from receitas.services import components as comp
from receitas.services import listen

HASH = 'cba84b26e0df5ae7f74fc66b86a95b866872a86292ebd84fa1e959927edd93bf'
NAME = 'deno-x86_64-pc-windows-msvc.zip'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def zipped(program_name='deno', data=b'deno-program'):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as z:
        z.writestr(program_name, data)
    return buffer.getvalue()


class ParseSums(unittest.TestCase):
    def test_deno_windows_powershell_list(self):
        # Byte for byte the layout Deno publishes for its Windows build (CRLF, upper case, full path).
        text = (
            '\r\n'
            'Algorithm : SHA256\r\n'
            f'Hash      : {HASH.upper()}\r\n'
            f'Path      : C:\\a\\deno\\deno\\target\\release\\{NAME}\r\n'
            '\r\n'
        )
        self.assertEqual(comp.parse_sums(text, NAME), HASH)

    def test_powershell_table(self):
        text = (
            'Algorithm       Hash                                                                   Path\n'
            '---------       ----                                                                   ----\n'
            f'SHA256          {HASH.upper()}       D:\\build\\{NAME}\n'
        )
        self.assertEqual(comp.parse_sums(text, NAME), HASH)

    def test_shasum_and_bsd_layouts(self):
        name = 'deno-x86_64-unknown-linux-gnu.zip'
        self.assertEqual(comp.parse_sums(f'{HASH}  {name}\n', name), HASH)
        self.assertEqual(comp.parse_sums(f'{HASH} *{name}\n', name), HASH)
        self.assertEqual(comp.parse_sums(f'SHA256 ({name}) = {HASH}\n', name), HASH)
        self.assertEqual(comp.parse_sums(f'{HASH}  target/release/{name}\n', name), HASH)

    def test_multi_file_sums_pick_the_right_line(self):
        other = '1' * 64
        text = f'{other}  yt-dlp_macos\n{HASH}  yt-dlp.exe\n{"2" * 64}  yt-dlp_linux\n'
        self.assertEqual(comp.parse_sums(text, 'yt-dlp.exe'), HASH)
        self.assertIsNone(comp.parse_sums(text, 'yt-dlp_arm64.exe'))

    def test_single_bare_hash(self):
        self.assertEqual(comp.parse_sums(HASH + '\n', NAME), HASH)

    def test_powershell_list_for_another_file_is_refused(self):
        text = f'Algorithm : SHA256\nHash : {HASH}\nPath : C:\\x\\other.zip\n'
        self.assertIsNone(comp.parse_sums(text, NAME))

    def test_garbage(self):
        for text in ('', 'Not Found', '<html>rate limited</html>', 'abc  ' + NAME):
            self.assertIsNone(comp.parse_sums(text, NAME))

    def test_github_digest(self):
        self.assertEqual(comp.digest_of({'digest': f'sha256:{HASH.upper()}'}), HASH)
        for asset in (None, {}, {'digest': 'sha512:' + HASH}, {'digest': 'sha256:abc'}):
            self.assertIsNone(comp.digest_of(asset))


def folder_zip(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class FakeWeb:
    """Two GitHub releases served from memory; counts downloads."""

    def __init__(self, system='linux', ytdlp=b'yt-dlp-program', deno=b'deno-program', digests=True):
        self.ytdlp_name = comp.ytdlp_asset(system, 'x64')
        self.deno_name = comp.deno_asset(system, 'x64')
        program = 'deno.exe' if system.startswith('win') else 'deno'
        self.archive = zipped(program, deno)
        if system.startswith('win'):  # yt-dlp's folder version: the program and its files
            ytdlp = folder_zip({'yt-dlp.exe': ytdlp, '_internal/base_library.zip': b'biblioteca'})
        self.files = {
            'https://x/yt': ytdlp,
            'https://x/deno.zip': self.archive,
            'https://x/SHA2-256SUMS': f'{sha(ytdlp)}  {self.ytdlp_name}\n'.encode(),
        }
        deno_sums = f'{sha(self.archive)}  {self.deno_name}\n'
        if system.startswith('win'):
            deno_sums = (
                f'\r\nAlgorithm : SHA256\r\nHash      : {sha(self.archive).upper()}\r\n'
                f'Path      : C:\\a\\deno\\deno\\target\\release\\{self.deno_name}\r\n\r\n'
            )
        self.files['https://x/deno.sums'] = deno_sums.encode()
        self.digests = digests
        self.downloads = []
        self.corrupt_next = 0

    def releases(self):
        def asset(name, url, data=None):
            out = {'name': name, 'browser_download_url': url}
            if self.digests and data is not None:
                out['digest'] = 'sha256:' + sha(data)
            return out

        return {
            comp.YTDLP_API: {
                'tag_name': '2026.11.23',
                'assets': [
                    asset(self.ytdlp_name, 'https://x/yt', self.files['https://x/yt']),
                    asset('SHA2-256SUMS', 'https://x/SHA2-256SUMS'),
                ],
            },
            comp.DENO_API: {
                'tag_name': 'v2.9.8',
                'assets': [
                    asset(self.deno_name, 'https://x/deno.zip', self.archive),
                    asset(self.deno_name + '.sha256sum', 'https://x/deno.sums'),
                ],
            },
        }

    def get(self, url, **kwargs):
        web = self

        class Response:
            ok, status_code = True, 200

            def __init__(self):
                self.url = url
                content = web.files.get(url, b'')
                if url in ('https://x/yt', 'https://x/deno.zip'):
                    web.downloads.append(url)
                    if web.corrupt_next:
                        web.corrupt_next -= 1
                        content = content[:-3] + b'xxx'
                self.content = content
                self.text = content.decode('utf-8', 'replace')
                self.headers = {'content-length': str(len(content))}

            def json(self):
                return web.releases()[url]

            def iter_content(self, size):
                yield self.content

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        return Response()


class Install(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.ran = []

    def pieces(self, system='linux', works=lambda path: True):
        def check(path):
            self.ran.append(path.name)
            return works(path)

        return comp.Components(self.home, system=system, arch='x64', check=check)

    def test_windows_installs_with_the_github_digest(self):
        web = FakeWeb('win32')
        pieces = self.pieces('win32')
        with patch.object(comp.requests, 'get', side_effect=web.get):
            pieces.install()
        self.assertTrue(pieces.ready())
        self.assertEqual(pieces.deno.name, 'deno.exe')
        self.assertEqual(pieces.deno.read_bytes(), b'deno-program')
        # yt-dlp's folder version, never the single self-unpacking yt-dlp.exe
        self.assertEqual(pieces.ytdlp, pieces.folder / 'yt-dlp' / 'yt-dlp.exe')
        self.assertEqual(pieces.ytdlp.read_bytes(), b'yt-dlp-program')
        self.assertTrue((pieces.folder / 'yt-dlp' / '_internal' / 'base_library.zip').is_file())
        self.assertEqual(sorted(self.ran), ['deno.exe', 'yt-dlp.exe'])  # both started once
        self.assertEqual(
            sorted(p.name for p in pieces.folder.iterdir()), ['deno.exe', 'pecas.json', 'yt-dlp']
        )

    def test_an_archive_entry_outside_its_folder_is_refused(self):
        evil = folder_zip({'yt-dlp.exe': b'x', '../fora.exe': b'mal'})
        web = FakeWeb('win32')
        web.files['https://x/yt'] = evil
        web.files['https://x/SHA2-256SUMS'] = f'{sha(evil)}  {web.ytdlp_name}\n'.encode()
        web.digests = False
        pieces = self.pieces('win32')
        with patch.object(comp.requests, 'get', side_effect=web.get), self.assertRaises(AppError) as caught:
            pieces.install()
        self.assertEqual(caught.exception.kind, 'components_damaged')
        self.assertFalse((pieces.folder.parent / 'fora.exe').exists())

    def test_old_single_file_and_old_place_are_tidied(self):
        pieces = self.pieces('win32')
        pieces.folder.mkdir(parents=True, exist_ok=True)
        (pieces.folder / 'yt-dlp.exe').write_bytes(b'antigo')  # the self-unpacking one from before
        pieces.clean_leftovers()
        self.assertFalse((pieces.folder / 'yt-dlp.exe').exists())

    def test_windows_pieces_live_in_this_computers_own_folder(self):
        local = self.home / 'Local'
        with (
            patch.dict(comp.os.environ, {'LOCALAPPDATA': str(local)}),
            patch('receitas.config.store.app_home', return_value=self.home / 'Roaming'),
        ):
            usual = comp.components_folder(self.home / 'Roaming', 'win32')
            other = comp.components_folder(self.home / 'teste', 'win32')
            old = self.home / 'Roaming' / comp.FOLDER
            old.mkdir(parents=True)
            (old / 'deno.exe').write_bytes(b'd')
            moved = comp.Components(self.home / 'Roaming', system='win32', check=lambda p: True)
            moved.clean_leftovers()
        self.assertEqual(usual, local / 'EsquematizadorReceitas' / 'Componentes')
        self.assertEqual(other, self.home / 'teste' / comp.FOLDER)  # tests and development stay apart
        self.assertEqual((usual / 'deno.exe').read_bytes(), b'd')
        self.assertFalse(old.exists())

    def test_windows_powershell_sums_work_without_digests(self):
        """The 3.6.0 bug: Deno's Windows sums file is PowerShell output, not "<hash>  <name>"."""
        web = FakeWeb('win32', digests=False)
        pieces = self.pieces('win32')
        with patch.object(comp.requests, 'get', side_effect=web.get):
            pieces.install()
        self.assertTrue(pieces.ready())

    def test_mac_and_linux(self):
        for system in ('darwin', 'linux'):
            with self.subTest(system=system):
                folder = self.home / system
                web = FakeWeb(system, digests=False)
                pieces = comp.Components(folder, system=system, arch='x64', check=lambda p: True)
                with patch.object(comp.requests, 'get', side_effect=web.get):
                    pieces.install()
                self.assertTrue(pieces.ready())

    def test_damaged_transfer_is_downloaded_once_more(self):
        web = FakeWeb()
        web.corrupt_next = 1
        pieces = self.pieces()
        with patch.object(comp.requests, 'get', side_effect=web.get):
            pieces.install()
        self.assertTrue(pieces.ready())
        self.assertEqual(web.downloads.count('https://x/yt'), 2)

    def test_damaged_twice_is_refused_and_nothing_is_kept(self):
        web = FakeWeb()
        web.corrupt_next = 2
        pieces = self.pieces()
        with patch.object(comp.requests, 'get', side_effect=web.get):
            with self.assertRaises(AppError) as caught:
                pieces.install()
        self.assertEqual(caught.exception.kind, 'components_damaged')
        self.assertFalse(pieces.ytdlp.exists())
        self.assertEqual([p.name for p in pieces.folder.iterdir() if p.name != 'pecas.json'], [])

    def test_no_checksum_anywhere(self):
        web = FakeWeb(digests=False)
        web.files['https://x/SHA2-256SUMS'] = b'<html>oops</html>'
        pieces = self.pieces()
        with patch.object(comp.requests, 'get', side_effect=web.get):
            with self.assertRaises(AppError) as caught:
                pieces.install()
        self.assertEqual(caught.exception.kind, 'components_failed')

    def test_archive_without_the_program(self):
        web = FakeWeb()
        web.archive = zipped('README.md', b'hello')
        web.files['https://x/deno.zip'] = web.archive
        pieces = self.pieces()
        with patch.object(comp.requests, 'get', side_effect=web.get):
            with self.assertRaises(AppError) as caught:
                pieces.install()
        self.assertEqual(caught.exception.kind, 'components_damaged')
        self.assertFalse(pieces.deno.exists())
        self.assertFalse(any(p.suffix in ('.novo', '.part') for p in pieces.folder.iterdir()))

    def test_bad_zip(self):
        web = FakeWeb()
        web.archive = b'PK not really a zip'
        web.files['https://x/deno.zip'] = web.archive
        pieces = self.pieces()
        with patch.object(comp.requests, 'get', side_effect=web.get):
            with self.assertRaises(AppError) as caught:
                pieces.install()
        self.assertEqual(caught.exception.kind, 'components_damaged')

    def test_piece_that_does_not_start_is_removed(self):
        web = FakeWeb()
        pieces = self.pieces(works=lambda path: path.name != 'deno')
        with patch.object(comp.requests, 'get', side_effect=web.get):
            with self.assertRaises(AppError) as caught:
                pieces.install()
        self.assertEqual(caught.exception.kind, 'components_failed')
        self.assertTrue(pieces.ytdlp.exists())
        self.assertFalse(pieces.deno.exists())

    def test_antivirus_block_is_named(self):
        def blocked(path):
            raise PermissionError

        web = FakeWeb()
        pieces = self.pieces(works=blocked)
        with patch.object(comp.requests, 'get', side_effect=web.get):
            with self.assertRaises(AppError) as caught:
                pieces.install()
        self.assertEqual(caught.exception.kind, 'components_blocked')

    def test_healthy_pieces_run_only_once(self):
        web = FakeWeb()
        pieces = self.pieces()
        with patch.object(comp.requests, 'get', side_effect=web.get):
            pieces.install()
            self.ran.clear()
            self.assertFalse(pieces.heal())
        self.assertEqual(self.ran, [])  # remembered: same size and date


class SelfHealing(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.web = FakeWeb()
        self.pieces = comp.Components(self.home, system='linux', arch='x64', check=self.check)
        self.broken = set()
        with patch.object(comp.requests, 'get', side_effect=self.web.get):
            self.pieces.install()
        self.web.downloads.clear()

    def check(self, path):
        return path.read_bytes() not in (b'', b'junk') and path.name not in self.broken

    def test_corrupt_cached_piece_is_replaced(self):
        self.pieces.deno.write_bytes(b'junk')  # e.g. truncated by a crash or an antivirus
        with patch.object(comp.requests, 'get', side_effect=self.web.get):
            self.assertTrue(self.pieces.heal())
        self.assertEqual(self.pieces.deno.read_bytes(), b'deno-program')
        self.assertEqual(self.web.downloads, ['https://x/deno.zip'])

    def test_empty_or_missing_piece_is_not_ready(self):
        self.pieces.ytdlp.write_bytes(b'')
        self.assertFalse(self.pieces.ready())
        with patch.object(comp.requests, 'get', side_effect=self.web.get):
            self.pieces.install()
        self.assertTrue(self.pieces.ready())

    def test_leftovers_are_cleaned(self):
        for name in ('yt-dlp.part', 'deno.novo', 'deno-x86_64-unknown-linux-gnu.zip.part'):
            (self.pieces.folder / name).write_bytes(b'x')
        self.pieces.clean_leftovers()
        self.assertEqual(
            sorted(p.name for p in self.pieces.folder.iterdir()), ['deno', 'pecas.json', 'yt-dlp']
        )

    def test_audio_download_repairs_once_and_retries(self):
        calls = []

        def download(video_id, components, folder, cancel=None, progress=None):
            calls.append(components.deno.read_bytes())
            if components.deno.read_bytes() == b'junk':
                raise AppError('audio_failed', detail='yt-dlp exit 1')
            return Path(folder) / 'a.m4a'

        self.pieces.deno.write_bytes(b'junk')
        steps = []
        with (
            patch.object(listen, 'download_audio', download),
            patch.object(comp.requests, 'get', side_effect=self.web.get),
        ):
            path = listen.download_with_repair('abc', self.pieces, self.home, step=steps.append)
        self.assertEqual(path.name, 'a.m4a')
        self.assertEqual(calls, [b'junk', b'deno-program'])
        self.assertIn('Arrumando as peças para ouvir os vídeos…', steps)

    def test_healthy_pieces_dont_hide_a_real_video_problem(self):
        def download(*a, **k):
            raise AppError('audio_failed', detail='yt-dlp exit 1')

        with patch.object(listen, 'download_audio', download):
            with self.assertRaises(AppError) as caught:
                listen.download_with_repair('abc', self.pieces, self.home)
        self.assertEqual(caught.exception.kind, 'audio_failed')
        self.assertEqual(self.web.downloads, [])

    def test_second_failure_shows_the_plain_error(self):
        self.broken.add('deno')  # still won't start after downloading again

        def download(*a, **k):
            raise AppError('components_failed', detail='yt-dlp could not start')

        with (
            patch.object(listen, 'download_audio', download),
            patch.object(comp.requests, 'get', side_effect=self.web.get),
        ):
            with self.assertRaises(AppError) as caught:
                listen.download_with_repair('abc', self.pieces, self.home)
        self.assertEqual(caught.exception.kind, 'components_failed')
        self.assertEqual(self.web.downloads, ['https://x/deno.zip'])  # exactly one new try

    def test_other_problems_are_not_repairs(self):
        def download(*a, **k):
            raise AppError('youtube_blocked', detail='bot check')

        with patch.object(listen, 'download_audio', download):
            with self.assertRaises(AppError):
                listen.download_with_repair('abc', self.pieces, self.home)
        self.assertEqual(self.web.downloads, [])


class Progress(unittest.TestCase):
    def test_download_percentages_are_thinned_out(self):
        shown = []
        report = listen.progress_steps(shown.append)
        for pct in [0, 0.4, 1.2, 3, 4.9, 5, 5.1, 7, 9.9, 10, 37.2, 37.9, 99.9, 100]:
            report(pct)
        self.assertEqual([s.rsplit(' ', 1)[-1] for s in shown], ['0%', '5%', '10%', '35%', '95%', '100%'])


class RealSmokeTest(unittest.TestCase):
    def test_runs_a_real_program(self):
        import sys

        self.assertTrue(comp.smoke_test(Path(sys.executable)))
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / 'not-a-program'
            fake.write_bytes(b'junk')
            fake.chmod(0o755)  # runnable bit set, but not a real program
            self.assertFalse(comp.smoke_test(fake) if sys.platform != 'win32' else False)
            self.assertFalse(comp.smoke_test(Path(d) / 'missing'))


if __name__ == '__main__':
    unittest.main()
