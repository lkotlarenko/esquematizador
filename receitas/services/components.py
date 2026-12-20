"""Extra pieces for listening to videos, downloaded once (with her OK) and kept up to date.

* yt-dlp — takes the audio out of a video link. YouTube changes often and yt-dlp is fixed
  within days, so this piece updates itself (at most every 3 days) instead of waiting for
  a new version of the Esquematizador.
* Deno — a small program yt-dlp needs to read YouTube pages.

Both come from the projects' own GitHub releases. Each download is checked against the SHA-256
that GitHub lists for the file (or, if missing, the sums file the project publishes, in any of
the layouts they use, including the PowerShell one of Deno's Windows build), then run once
(``--version``) to be sure it starts. A piece that is damaged or won't start is deleted and
downloaded again once before the app explains the problem. They live in the user-data folder (``componentes``), never in the
program folder, and nothing here runs unless "ouvir os vídeos" is turned on.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event
from typing import Any

from receitas.errors import AppError
from receitas.storage.files import atomic_json
from receitas.system.lazy import requests_attribute

FOLDER = 'componentes'


# One download/repair at a time in this program: the quiet startup refresh and a repair during a
# search would otherwise write the same half-downloaded files at once.
PIECES_LOCK = threading.RLock()


NETWORK_TRIES = 2  # a dropped connection is tried once more after a short pause
NETWORK_WAIT = 1.5


YTDLP_API = 'https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest'


DENO_API = 'https://api.github.com/repos/denoland/deno/releases/latest'


UPDATE_EVERY = timedelta(days=3)


REFRESH_EVERY = timedelta(hours=6)  # the early look for a newer yt-dlp after a sign it is out of date


CHUNK = 64 * 1024


NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


SMOKE_TIMEOUT = 90  # first start of yt-dlp.exe unpacks itself and the antivirus may scan it


HEX64 = re.compile(r'\b[0-9a-fA-F]{64}\b')


def parse_sums(text: str, name: str) -> str | None:
    """The SHA-256 for ``name`` in a published sums file, or None.

    Understands ``<hash>  <name>`` (shasum), ``SHA256 (<name>) = <hash>`` (BSD), PowerShell's
    ``Get-FileHash`` list (``Hash : …`` / ``Path : …\\<name>``) and table layouts, and a file
    holding one single hash.
    """
    text = (text or '').replace('\r', '')
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines:
        found = HEX64.search(line)
        if not found:
            continue
        rest = line.replace(found.group(0), ' ')
        tokens = re.split(r'[\s()=*]+', rest)
        if any(tok.replace('\\', '/').rsplit('/', 1)[-1] == name for tok in tokens if tok):
            return found.group(0).lower()
    # PowerShell list: "Hash : <hex>" and, on another line, "Path : C:\\…\\<name>".
    fields = {}
    for line in lines:
        key, sep, value = line.partition(':')
        if sep and key.strip().lower() in ('hash', 'path', 'algorithm'):
            fields[key.strip().lower()] = value.strip()
    path = fields.get('path', '').replace('\\', '/').rsplit('/', 1)[-1]
    if fields.get('hash') and HEX64.fullmatch(fields['hash']) and (not path or path == name):
        return fields['hash'].lower()
    hashes = {h.lower() for h in HEX64.findall(text)}
    if len(hashes) == 1 and (name in text or len(lines) <= 2):
        return hashes.pop()
    return None


def digest_of(asset: dict[Any, Any] | None) -> str | None:
    """GitHub's own SHA-256 for a release asset (``"sha256:<hex>"``), or None."""
    value = str(asset.get('digest') or '') if isinstance(asset, dict) else ''
    algo, _, hexdigest = value.partition(':')
    return hexdigest.lower() if algo.lower() == 'sha256' and HEX64.fullmatch(hexdigest) else None


def smoke_test(path: Path) -> bool:
    """Run ``<program> --version``; True when it starts and answers. PermissionError bubbles up."""
    try:
        result = subprocess.run(
            [str(path), '--version'],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=SMOKE_TIMEOUT,
            creationflags=NO_WINDOW,
            check=False,
        )
    except PermissionError:
        raise
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


def machine() -> str:
    """This computer's processor family as the downloads name it: ``arm64`` or ``x64``."""
    arch = platform.machine().lower()
    return 'arm64' if arch in ('arm64', 'aarch64') else 'x64'


def components_folder(home: Path | str, system: str | None = None) -> Path:
    """Where the pieces live: on Windows, this computer's own app folder (``%LOCALAPPDATA%``, which
    Windows never copies between computers), next to the update cache; elsewhere, and for any data
    folder other than the usual one (tests, development), inside the data folder."""
    system = system or sys.platform
    local = os.environ.get('LOCALAPPDATA', '')
    if system.startswith('win') and local:
        from receitas.config.store import app_home

        try:
            usual = Path(home).resolve() == app_home().resolve()
        except OSError:
            usual = False
        if usual:
            return Path(local) / 'EsquematizadorReceitas' / 'Componentes'
    return Path(home) / FOLDER


def ytdlp_asset(system: str | None = None, arch: str | None = None) -> str:
    """The yt-dlp download that fits this system.

    On Windows, the folder version (a ``.zip`` with the program and its files), not the single
    ``yt-dlp.exe`` that unpacks itself every time it starts: self-unpacking programs are what
    antivirus programs distrust most, and the folder version also starts faster.
    """
    system, arch = system or sys.platform, arch or machine()
    if system.startswith('win'):
        return 'yt-dlp_win_arm64.zip' if arch == 'arm64' else 'yt-dlp_win.zip'
    if system == 'darwin':
        return 'yt-dlp_macos'
    return 'yt-dlp_linux_aarch64' if arch == 'arm64' else 'yt-dlp_linux'


def deno_asset(system: str | None = None, arch: str | None = None) -> str:
    """The Deno download that fits this system."""
    system, arch = system or sys.platform, arch or machine()
    cpu = 'aarch64' if arch == 'arm64' else 'x86_64'
    if system.startswith('win'):
        return f'deno-{cpu}-pc-windows-msvc.zip'
    if system == 'darwin':
        return f'deno-{cpu}-apple-darwin.zip'
    return f'deno-{cpu}-unknown-linux-gnu.zip'


def _due(last: Any, now: datetime, every: timedelta) -> bool:
    """True when ``every`` has passed since ``last`` (an ISO date), or ``last`` is missing,
    unreadable or in the future (a clock that was once set ahead never blocks updates)."""
    try:
        elapsed = now - datetime.fromisoformat(str(last))
    except ValueError:
        return True
    return not last or elapsed >= every or elapsed < timedelta(0)


class Components:
    """The listening pieces (yt-dlp and Deno) kept in the user-data folder.

    Downloaded on first use, checked against published SHA-256 sums, tested before use, repaired
    when broken and refreshed now and then. Only one install or repair runs at a time.
    """

    def __init__(
        self,
        home: Path | str,
        system: str | None = None,
        arch: str | None = None,
        check: Callable[..., Any] | None = None,
    ) -> None:
        self.system = system or sys.platform
        self.old_folder = Path(home) / FOLDER
        self.folder = components_folder(home, self.system)
        self.arch = arch or machine()
        self.check = check or smoke_test
        windows = self.system.startswith('win')
        exe = '.exe' if windows else ''
        # Windows: yt-dlp's folder version lives in its own folder (yt-dlp/yt-dlp.exe + _internal).
        self.ytdlp = self.folder / 'yt-dlp' / 'yt-dlp.exe' if windows else self.folder / 'yt-dlp'
        self.deno = self.folder / f'deno{exe}'
        self.state_path = self.folder / 'pecas.json'

    # --- state -----------------------------------------------------------------
    def state(self) -> dict[Any, Any]:
        """What was installed and when (empty when the state file is missing or damaged)."""
        try:
            data = json.loads(self.state_path.read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_state(self, **changes: Any) -> None:
        """Remember install details; a failure to write is ignored (only a check is lost)."""
        try:
            atomic_json(self.state_path, dict(self.state(), **changes))
        except OSError:
            pass

    def ready(self) -> bool:
        """Both pieces are on disk and not empty (cheap; ``healthy`` also runs them)."""
        try:
            return self.ytdlp.stat().st_size > 0 and self.deno.stat().st_size > 0
        except OSError:
            return False

    def update_due(self, now: datetime | None = None) -> bool:
        """True when the pieces haven't been checked for updates recently."""
        return _due(self.state().get('checked'), now or datetime.now(), UPDATE_EVERY)

    def summary(self) -> str:
        """Plain status for Settings, e.g. "Peças prontas ✓ (atualizadas em 28/11)"."""
        if not self.ready():
            return 'As peças para ouvir os vídeos ainda não foram baixadas.'
        checked = self.state().get('checked', '')
        try:
            when = datetime.fromisoformat(checked).strftime('%d/%m')
        except ValueError:
            return 'Peças prontas ✓'
        return f'Peças prontas ✓ (conferidas em {when})'

    def clean_leftovers(self) -> None:
        """Half-finished downloads from an interrupted run, and what older versions left."""
        self.move_from_old_place()
        if not self.folder.is_dir():
            return
        for path in self.folder.iterdir():
            old_single_file = self.system.startswith('win') and path.name == 'yt-dlp.exe'
            if path.suffix in ('.part', '.novo') or path.name.endswith('.zip') or old_single_file:
                try:
                    if path.is_dir():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
                except OSError:
                    pass

    def move_from_old_place(self) -> None:
        """Before 3.15 the pieces lived in the settings folder (which Windows copies between
        computers); now they live in this computer's own folder. Move them once."""
        old = self.old_folder
        if old == self.folder or not old.is_dir():
            return
        try:
            if self.folder.exists():
                shutil.rmtree(old)
            else:
                self.folder.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old), str(self.folder))
        except OSError:
            pass  # they are simply downloaded again in the new place when needed

    # --- health ------------------------------------------------------------------
    @staticmethod
    def _signature(path: Path) -> list[int]:
        st = path.stat()
        return [st.st_size, st.st_mtime_ns]

    def works(self, path: Path) -> bool:
        """True when the piece starts. Remembered per file, so a healthy piece runs only once."""
        try:
            signature = self._signature(path)
        except OSError:
            return False
        if signature[0] == 0:
            return False
        verified = self.state().get('verified', {})
        if verified.get(path.name) == signature:
            return True
        try:
            ok = self.check(path)
        except PermissionError:
            raise AppError('components_blocked', detail=f'{path.name} blocked') from None
        if ok:
            self.save_state(verified=dict(verified, **{path.name: signature}))
        return ok

    def forget(self, path: Path) -> None:
        """Delete a broken piece so the next step downloads it again."""
        try:
            if path == self.ytdlp and path.parent != self.folder:
                shutil.rmtree(path.parent)  # yt-dlp's folder version: the whole folder
            else:
                path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            raise AppError('components_blocked', detail=f'{path.name} locked') from None
        verified = self.state().get('verified', {})
        verified.pop(path.name, None)
        self.save_state(verified=verified)

    def heal(
        self, progress: Callable[..., Any] | None = None, cancel: Event | None = None, recheck: bool = False
    ) -> bool:
        """Re-download (once) any piece that is missing, damaged or won't start.

        ``recheck`` runs each piece again even if it worked before (used after a failed download).
        Returns True when something was repaired; raises AppError if it still doesn't work.
        """
        with PIECES_LOCK:
            return self._heal(progress, cancel, recheck)

    def _heal(
        self, progress: Callable[..., Any] | None = None, cancel: Event | None = None, recheck: bool = False
    ) -> bool:
        if recheck:
            self.save_state(verified={})
        repaired = False
        for path, install in ((self.ytdlp, self.install_ytdlp), (self.deno, self.install_deno)):
            if path.is_file() and self.works(path):
                continue
            self.forget(path)
            install(progress, cancel)
            repaired = True
        return repaired

    # --- downloading -------------------------------------------------------------
    def _release(self, url: str) -> tuple[str, dict[str, Any]]:
        import requests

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
        try:
            data = response.json()
        except ValueError:
            raise AppError('components_offline', detail='release: not json') from None
        assets = {
            a['name']: a
            for a in data.get('assets', [])
            if isinstance(a, dict) and isinstance(a.get('name'), str) and a.get('browser_download_url')
        }
        return str(data.get('tag_name', '')), assets

    def _download(
        self,
        url: str,
        target: Path,
        progress: Callable[..., Any] | None = None,
        cancel: Event | None = None,
        share: tuple[float, float] = (0.0, 1.0),
        sleep: Callable[..., Any] = time.sleep,
    ) -> Path:
        """Stream to ``<target>.part``; a dropped connection is tried once more."""
        for attempt in range(NETWORK_TRIES):
            try:
                return self._download_once(url, target, progress, cancel, share)
            except AppError as exc:
                if exc.kind != 'components_offline' or attempt == NETWORK_TRIES - 1:
                    raise
                sleep(NETWORK_WAIT)
        raise AssertionError('unreachable')

    def _download_once(
        self,
        url: str,
        target: Path,
        progress: Callable[..., Any] | None = None,
        cancel: Event | None = None,
        share: tuple[float, float] = (0.0, 1.0),
    ) -> Path:
        import requests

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
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with open(path, 'rb') as handle:
            for chunk in iter(lambda: handle.read(CHUNK), b''):
                digest.update(chunk)
        return digest.hexdigest()

    def _checked_text(self, url: str) -> str:
        import requests

        try:
            response = requests.get(url, timeout=(8, 20), headers={'User-Agent': 'esquematizador'})
        except requests.RequestException as exc:
            raise AppError('components_offline', detail=f'sums: {type(exc).__name__}') from None
        if not response.ok:
            raise AppError('components_offline', detail=f'sums status {response.status_code}')
        return response.text

    def expected_hash(self, assets: dict[str, Any], name: str, sums_names: Sequence[str]) -> str:
        """GitHub's digest for the file; otherwise the project's published sums file."""
        expected = digest_of(assets.get(name))
        if expected:
            return expected
        for sums in sums_names:
            if sums in assets:
                expected = parse_sums(self._checked_text(assets[sums]['browser_download_url']), name)
                if expected:
                    return expected
        raise AppError('components_failed', detail=f'no checksum published for {name}')

    def _fetch_verified(
        self,
        url: str,
        target: Path,
        expected: str,
        progress: Callable[..., Any] | None,
        cancel: Event | None,
        share: tuple[float, float],
    ) -> Path:
        """Download and compare; a damaged transfer is tried once more."""
        for attempt in (1, 2):
            part = self._download(url, target, progress, cancel, share)
            if self._sha256(part) == expected:
                return part
            part.unlink(missing_ok=True)
            if attempt == 2:
                raise AppError('components_damaged', detail=f'{target.name} checksum mismatch')
        raise AssertionError('unreachable')

    def _finish(self, path: Path, tag_key: str, tag: str) -> None:
        if not self.system.startswith('win'):
            path.chmod(0o755)
        if not self.works(path):
            self.forget(path)
            raise AppError('components_failed', detail=f'{path.name} does not start')
        self.save_state(**{tag_key: tag})

    def install_ytdlp(
        self,
        progress: Callable[..., Any] | None = None,
        cancel: Event | None = None,
        share: tuple[float, float] = (0.0, 0.4),
    ) -> str:
        """Download, verify and test yt-dlp; returns its version tag."""
        self.folder.mkdir(parents=True, exist_ok=True)
        tag, assets = self._release(YTDLP_API)
        name = ytdlp_asset(self.system, self.arch)
        if name not in assets:
            raise AppError('components_failed', detail=f'yt-dlp asset missing: {name}')
        expected = self.expected_hash(assets, name, ('SHA2-256SUMS',))
        if not name.endswith('.zip'):
            part = self._fetch_verified(
                assets[name]['browser_download_url'], self.ytdlp, expected, progress, cancel, share
            )
            os.replace(part, self.ytdlp)
        else:
            part = self._fetch_verified(
                assets[name]['browser_download_url'], self.folder / name, expected, progress, cancel, share
            )
            try:
                self._unpack_folder(part, self.ytdlp.parent, self.ytdlp.name)
            finally:
                part.unlink(missing_ok=True)
        self._finish(self.ytdlp, 'ytdlp', tag)
        return tag

    @staticmethod
    def _unpack_folder(archive_path: Path, target: Path, program: str) -> None:
        """Put a verified ``.zip`` in place as a folder (every entry must stay inside it)."""
        staged = target.with_name(target.name + '.novo')
        shutil.rmtree(staged, ignore_errors=True)
        try:
            with zipfile.ZipFile(archive_path) as archive:
                root = staged.resolve()
                for member in archive.infolist():
                    destination = (staged / member.filename).resolve()
                    if destination != root and root not in destination.parents:
                        raise AppError('components_damaged', detail='archive entry outside its folder')
                archive.extractall(staged)
            if not (staged / program).is_file():
                raise AppError('components_damaged', detail=f'archive without {program}')
            shutil.rmtree(target, ignore_errors=True)
            os.replace(staged, target)
        except zipfile.BadZipFile:
            raise AppError('components_damaged', detail='archive damaged') from None
        finally:
            shutil.rmtree(staged, ignore_errors=True)

    def install_deno(
        self,
        progress: Callable[..., Any] | None = None,
        cancel: Event | None = None,
        share: tuple[float, float] = (0.4, 1.0),
    ) -> str:
        """Download, verify and test Deno (yt-dlp needs it for YouTube); returns its version tag."""
        self.folder.mkdir(parents=True, exist_ok=True)
        tag, assets = self._release(DENO_API)
        name = deno_asset(self.system, self.arch)
        if name not in assets:
            raise AppError('components_failed', detail=f'deno asset missing: {name}')
        expected = self.expected_hash(
            assets, name, (name + '.sha256sum', name.removesuffix('.zip') + '.sha256sum')
        )
        part = self._fetch_verified(
            assets[name]['browser_download_url'], self.folder / name, expected, progress, cancel, share
        )
        staged = self.deno.with_name(self.deno.name + '.novo')
        try:
            program = self.deno.name
            with zipfile.ZipFile(part) as archive:
                member = next((m for m in archive.infolist() if Path(m.filename).name == program), None)
                if member is None or member.is_dir():
                    raise AppError('components_damaged', detail='deno archive without the program')
                with archive.open(member) as src, staged.open('wb') as dst:
                    shutil.copyfileobj(src, dst)
        except zipfile.BadZipFile:
            staged.unlink(missing_ok=True)
            raise AppError('components_damaged', detail='deno archive damaged') from None
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
        finally:
            part.unlink(missing_ok=True)
        os.replace(staged, self.deno)
        self._finish(self.deno, 'deno', tag)
        return tag

    def install(self, progress: Callable[..., Any] | None = None, cancel: Event | None = None) -> None:
        """Download what is missing or broken (about 60 MB). Raises AppError with a friendly kind."""
        with PIECES_LOCK:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.clean_leftovers()
            self._heal(progress, cancel)
            self.save_state(checked=datetime.now().isoformat(timespec='seconds'))
        if progress:
            progress(1.0)

    def refresh(self, now: datetime | None = None) -> bool:
        """YouTube changed and yt-dlp seems out of date: look for a newer one now, not in 3 days.

        At most once every ``REFRESH_EVERY`` (a video that fails for another reason never makes it
        ask GitHub over and over). True when a newer yt-dlp was installed. Never raises.
        """
        now = now or datetime.now()
        if not _due(self.state().get('refreshed'), now, REFRESH_EVERY):
            return False
        if not self.ready() or not PIECES_LOCK.acquire(blocking=False):
            return False
        try:
            self.save_state(refreshed=now.isoformat(timespec='seconds'))
            tag, _ = self._release(YTDLP_API)
            if not tag or tag == self.state().get('ytdlp'):
                return False
            self.install_ytdlp()
            return True
        except (AppError, OSError):
            return False
        finally:
            PIECES_LOCK.release()

    def update(self) -> bool:
        """Quiet background refresh: newer yt-dlp, and repair of a broken piece. Never raises."""
        if not self.ready() or not self.update_due():
            return False
        if not PIECES_LOCK.acquire(blocking=False):
            return False  # a download or repair is already running: try another day
        try:
            self.clean_leftovers()
            self._heal()
            tag, _ = self._release(YTDLP_API)
            if tag and tag != self.state().get('ytdlp'):
                self.install_ytdlp()
            self.save_state(checked=datetime.now().isoformat(timespec='seconds'))
            return True
        except (AppError, OSError):
            return False
        finally:
            PIECES_LOCK.release()


__getattr__ = requests_attribute  # ``module.requests`` loads the library on first use
