"""Extra pieces for listening to videos, downloaded once (with her OK) and kept up to date.

* yt-dlp — takes the audio out of a video link. YouTube changes often and yt-dlp is fixed
  within days, so this piece updates itself (at most every 3 days) instead of waiting for
  a new version of the Esquematizador.
* Deno — a small program yt-dlp needs to read YouTube pages.

Both come from the projects' own GitHub releases and are checked against the SHA-256 sums
those releases publish. They live in the user-data folder (``componentes``), never in the
program folder, and nothing here runs unless "ouvir os vídeos" is turned on.
"""

import hashlib
import json
import os
import platform
import shutil
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import requests

from receitas.errors import AppError
from receitas.storage.files import atomic_json

FOLDER = 'componentes'


YTDLP_API = 'https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest'


DENO_API = 'https://api.github.com/repos/denoland/deno/releases/latest'


UPDATE_EVERY = timedelta(days=3)


CHUNK = 64 * 1024


def machine():
    arch = platform.machine().lower()
    return 'arm64' if arch in ('arm64', 'aarch64') else 'x64'


def ytdlp_asset(system=None, arch=None):
    system, arch = system or sys.platform, arch or machine()
    if system.startswith('win'):
        return 'yt-dlp_arm64.exe' if arch == 'arm64' else 'yt-dlp.exe'
    if system == 'darwin':
        return 'yt-dlp_macos'
    return 'yt-dlp_linux_aarch64' if arch == 'arm64' else 'yt-dlp_linux'


def deno_asset(system=None, arch=None):
    system, arch = system or sys.platform, arch or machine()
    cpu = 'aarch64' if arch == 'arm64' else 'x86_64'
    if system.startswith('win'):
        return f'deno-{cpu}-pc-windows-msvc.zip'
    if system == 'darwin':
        return f'deno-{cpu}-apple-darwin.zip'
    return f'deno-{cpu}-unknown-linux-gnu.zip'


class Components:
    def __init__(self, home, system=None, arch=None):
        self.folder = Path(home) / FOLDER
        self.system = system or sys.platform
        self.arch = arch or machine()
        exe = '.exe' if self.system.startswith('win') else ''
        self.ytdlp = self.folder / f'yt-dlp{exe}'
        self.deno = self.folder / f'deno{exe}'
        self.state_path = self.folder / 'pecas.json'

    # --- state -----------------------------------------------------------------
    def state(self):
        try:
            data = json.loads(self.state_path.read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_state(self, **changes):
        try:
            atomic_json(self.state_path, dict(self.state(), **changes))
        except OSError:
            pass

    def ready(self):
        return self.ytdlp.is_file() and self.deno.is_file()

    def update_due(self, now=None):
        last = self.state().get('checked')
        try:
            return not last or (now or datetime.now()) - datetime.fromisoformat(last) >= UPDATE_EVERY
        except ValueError:
            return True

    def summary(self):
        """Plain status for Settings, e.g. "Peças prontas ✓ (atualizadas em 28/11)"."""
        if not self.ready():
            return 'As peças para ouvir os vídeos ainda não foram baixadas.'
        checked = self.state().get('checked', '')
        try:
            when = datetime.fromisoformat(checked).strftime('%d/%m')
        except ValueError:
            return 'Peças prontas ✓'
        return f'Peças prontas ✓ (conferidas em {when})'

    # --- downloading -------------------------------------------------------------
    def _release(self, url):
        try:
            response = requests.get(
                url,
                headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'esquematizador'},
                timeout=(8, 20),
            )
        except requests.RequestException as exc:
            raise AppError('components_offline', detail=f'release: {type(exc).__name__}') from None
        if not response.ok:
            raise AppError('components_offline', detail=f'release status {response.status_code}')
        data = response.json()
        assets = {a['name']: a['browser_download_url'] for a in data.get('assets', []) if isinstance(a, dict)}
        return str(data.get('tag_name', '')), assets

    def _download(self, url, target, progress=None, cancel=None, share=(0.0, 1.0)):
        part = target.with_name(target.name + '.part')
        try:
            with requests.get(
                url, stream=True, timeout=(10, 30), headers={'User-Agent': 'esquematizador'}
            ) as r:
                if not r.ok:
                    raise AppError('components_offline', detail=f'download status {r.status_code}')
                total = int(r.headers.get('content-length') or 0)
                done = 0
                with part.open('wb') as out:
                    for chunk in r.iter_content(CHUNK):
                        if cancel is not None and cancel.is_set():
                            raise AppError('cancelled')
                        out.write(chunk)
                        done += len(chunk)
                        if progress and total:
                            progress(share[0] + (share[1] - share[0]) * done / total)
        except requests.RequestException as exc:
            part.unlink(missing_ok=True)
            raise AppError('components_offline', detail=f'download: {type(exc).__name__}') from None
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        return part

    @staticmethod
    def _sha256(path):
        digest = hashlib.sha256()
        with open(path, 'rb') as handle:
            for chunk in iter(lambda: handle.read(CHUNK), b''):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _expected(text, name):
        for line in text.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[-1].lstrip('*') == name:
                return parts[0].lower()
        return None

    def _checked_text(self, url):
        try:
            response = requests.get(url, timeout=(8, 20), headers={'User-Agent': 'esquematizador'})
        except requests.RequestException as exc:
            raise AppError('components_offline', detail=f'sums: {type(exc).__name__}') from None
        if not response.ok:
            raise AppError('components_offline', detail=f'sums status {response.status_code}')
        return response.text

    def install_ytdlp(self, progress=None, cancel=None, share=(0.0, 0.4)):
        tag, assets = self._release(YTDLP_API)
        name = ytdlp_asset(self.system, self.arch)
        if name not in assets or 'SHA2-256SUMS' not in assets:
            raise AppError('components_failed', detail=f'yt-dlp asset missing: {name}')
        expected = self._expected(self._checked_text(assets['SHA2-256SUMS']), name)
        part = self._download(assets[name], self.ytdlp, progress, cancel, share)
        if not expected or self._sha256(part) != expected:
            part.unlink(missing_ok=True)
            raise AppError('components_damaged', detail='yt-dlp checksum mismatch')
        os.replace(part, self.ytdlp)
        if not self.system.startswith('win'):
            self.ytdlp.chmod(0o755)
        self.save_state(ytdlp=tag)
        return tag

    def install_deno(self, progress=None, cancel=None, share=(0.4, 1.0)):
        tag, assets = self._release(DENO_API)
        name = deno_asset(self.system, self.arch)
        sums = name + '.sha256sum'
        if name not in assets or sums not in assets:
            raise AppError('components_failed', detail=f'deno asset missing: {name}')
        expected = self._expected(self._checked_text(assets[sums]), name)
        part = self._download(assets[name], self.folder / name, progress, cancel, share)
        try:
            if not expected or self._sha256(part) != expected:
                raise AppError('components_damaged', detail='deno checksum mismatch')
            program = self.deno.name
            with zipfile.ZipFile(part) as archive:
                member = next((m for m in archive.infolist() if Path(m.filename).name == program), None)
                if member is None or member.is_dir():
                    raise AppError('components_damaged', detail='deno archive without the program')
                staged = self.deno.with_name(self.deno.name + '.novo')
                with archive.open(member) as src, staged.open('wb') as dst:
                    shutil.copyfileobj(src, dst)
        except zipfile.BadZipFile:
            raise AppError('components_damaged', detail='deno archive damaged') from None
        finally:
            part.unlink(missing_ok=True)
        os.replace(staged, self.deno)
        if not self.system.startswith('win'):
            self.deno.chmod(0o755)
        self.save_state(deno=tag)
        return tag

    def install(self, progress=None, cancel=None):
        """Download both pieces (about 60 MB). Raises AppError with a friendly kind on failure."""
        self.folder.mkdir(parents=True, exist_ok=True)
        if not self.ytdlp.is_file():
            self.install_ytdlp(progress, cancel)
        if not self.deno.is_file():
            self.install_deno(progress, cancel)
        self.save_state(checked=datetime.now().isoformat(timespec='seconds'))
        if progress:
            progress(1.0)

    def update(self):
        """Quiet background refresh of yt-dlp; the copy in use keeps working if this fails."""
        if not self.ready() or not self.update_due():
            return False
        try:
            tag, _ = self._release(YTDLP_API)
            if tag and tag != self.state().get('ytdlp'):
                self.install_ytdlp()
            self.save_state(checked=datetime.now().isoformat(timespec='seconds'))
            return True
        except (AppError, OSError):
            return False
