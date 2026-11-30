"""Download, verify and prepare a new version, then hand over to ``apply``.

Nothing in the installation folder changes until the new version has been
downloaded completely, verified against the published checksum, unpacked, had
its libraries installed and passed a trial start. Any failure before that point
leaves the current version exactly as it was.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import requests

from receitas.errors import AppError
from receitas.update import PROGRAM_FILE

CHUNK = 64 * 1024
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def is_packaged(argv0=None):
    """True when running from the distributed ``esquematizador.pyz`` (not from source)."""
    return Path(argv0 or sys.argv[0]).suffix.lower() == '.pyz'


def install_dir(argv0=None):
    return Path(argv0 or sys.argv[0]).resolve().parent


def console_python(executable=None):
    """python.exe next to pythonw.exe on Windows, so pip and checks can run."""
    exe = Path(executable or sys.executable)
    if exe.name.lower() == 'pythonw.exe' and exe.with_name('python.exe').is_file():
        return exe.with_name('python.exe')
    return exe


def windowed_python(executable=None):
    exe = Path(executable or sys.executable)
    if os.name == 'nt' and exe.with_name('pythonw.exe').is_file():
        return exe.with_name('pythonw.exe')
    return exe


class Installer:
    def __init__(self, release, app_dir, progress=None, cancel=None, python=None):
        self.release = release
        self.app_dir = Path(app_dir)
        self.work = self.app_dir / '.update'
        self.progress = progress or (lambda fraction, text: None)
        self.cancel = cancel
        self.python = Path(python) if python else console_python()

    def _cancelled(self):
        return self.cancel is not None and self.cancel.is_set()

    # --- steps -----------------------------------------------------------
    def download(self):
        self.work.mkdir(parents=True, exist_ok=True)
        target = self.work / self.release.asset_name
        part = target.with_suffix(target.suffix + '.part')
        part.unlink(missing_ok=True)
        try:
            with requests.get(self.release.asset_url, stream=True, timeout=(10, 30)) as response:
                if not response.ok:
                    raise AppError('update_offline', detail=f'download status {response.status_code}')
                total = int(response.headers.get('content-length') or self.release.asset_size or 0)
                done = 0
                with part.open('wb') as out:
                    for chunk in response.iter_content(CHUNK):
                        if self._cancelled():
                            raise AppError(
                                'update_offline', detail='cancelled by user', message='Atualização cancelada.'
                            )
                        if not chunk:
                            continue
                        out.write(chunk)
                        done += len(chunk)
                        if total:
                            self.progress(
                                min(done / total, 1.0) * 0.7, f'Baixando… {min(100, done * 100 // total)}%'
                            )
                    out.flush()
                    os.fsync(out.fileno())
                if total and done != total:
                    raise AppError('update_offline', detail=f'incomplete download {done}/{total}')
        except requests.RequestException as exc:
            part.unlink(missing_ok=True)
            raise AppError('update_offline', detail=f'download: {type(exc).__name__}') from None
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        os.replace(part, target)
        return target

    def expected_checksum(self):
        try:
            response = requests.get(self.release.checksums_url, timeout=(10, 20))
        except requests.RequestException as exc:
            raise AppError('update_offline', detail=f'checksums: {type(exc).__name__}') from None
        if not response.ok:
            raise AppError('update_offline', detail=f'checksums status {response.status_code}')
        for line in response.text.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].lstrip('*') == self.release.asset_name:
                return parts[0].lower()
        raise AppError('update_damaged', detail='asset missing from checksum list')

    def verify(self, archive):
        self.progress(0.72, 'Conferindo o arquivo…')
        digest = hashlib.sha256()
        with open(archive, 'rb') as handle:
            for chunk in iter(lambda: handle.read(CHUNK), b''):
                digest.update(chunk)
        if digest.hexdigest() != self.expected_checksum():
            Path(archive).unlink(missing_ok=True)
            raise AppError('update_damaged', detail='checksum mismatch')
        try:
            with zipfile.ZipFile(archive) as zf:
                if zf.testzip() is not None or PROGRAM_FILE not in zf.namelist():
                    raise AppError('update_damaged', detail='archive incomplete')
        except zipfile.BadZipFile:
            Path(archive).unlink(missing_ok=True)
            raise AppError('update_damaged', detail='not a zip') from None

    def stage(self, archive):
        self.progress(0.78, 'Preparando a nova versão…')
        staging = self.work / f'staging-{self.release.version}'
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        with zipfile.ZipFile(archive) as zf:
            for member in zf.infolist():
                name = Path(member.filename)
                # Flat release archive: refuse folders, absolute paths and "..".
                if (
                    member.is_dir()
                    or name.is_absolute()
                    or len(name.parts) != 1
                    or name.name in ('', '.', '..')
                ):
                    raise AppError('update_damaged', detail=f'unexpected entry {member.filename!r}')
                with zf.open(member) as src, (staging / name.name).open('wb') as dst:
                    shutil.copyfileobj(src, dst)
        return staging

    def prepare_dependencies(self, staging):
        """Install libraries the new version needs (only when its requirements changed)."""
        for name in ('requirements.txt', 'requirements-transcricao.txt'):
            new = staging / name
            old = self.app_dir / name
            if not new.is_file():
                continue
            if old.is_file() and old.read_bytes() == new.read_bytes():
                continue
            self.progress(0.85, 'Instalando o que a nova versão precisa…')
            optional = name != 'requirements.txt'
            try:
                result = subprocess.run(
                    [str(self.python), '-m', 'pip', 'install', '--disable-pip-version-check', '-r', str(new)],
                    capture_output=True,
                    timeout=900,
                    creationflags=NO_WINDOW,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                if optional:
                    continue
                raise AppError('update_failed', detail=f'pip: {type(exc).__name__}') from None
            if result.returncode != 0 and not optional:
                raise AppError('update_failed', detail=f'pip exit {result.returncode}')

    def trial(self, staging):
        self.progress(0.95, 'Testando a nova versão…')
        try:
            result = subprocess.run(
                [str(self.python), str(staging / PROGRAM_FILE), '--check'],
                capture_output=True,
                timeout=120,
                creationflags=NO_WINDOW,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise AppError('update_failed', detail=f'trial: {type(exc).__name__}') from None
        if result.returncode != 0:
            raise AppError('update_failed', detail=f'trial exit {result.returncode}')

    def prepare(self):
        """Everything up to (not including) replacing files. Returns the staging folder."""
        archive = self.download()
        self.verify(archive)
        staging = self.stage(archive)
        self.prepare_dependencies(staging)
        self.trial(staging)
        self.progress(1.0, 'Tudo pronto. Reiniciando…')
        return staging

    def launch_apply(self, staging, pid=None):
        """Start the new version's file swap in its own process (it waits for us to close)."""
        args = [
            str(self.python),
            str(staging / PROGRAM_FILE),
            '--apply-update',
            str(staging),
            str(self.app_dir),
            str(pid or os.getpid()),
        ]
        kwargs = {
            'cwd': str(self.app_dir),
            'stdin': subprocess.DEVNULL,
            'stdout': subprocess.DEVNULL,
            'stderr': subprocess.DEVNULL,
        }
        if os.name == 'nt':
            kwargs['creationflags'] = (
                NO_WINDOW
                | getattr(subprocess, 'DETACHED_PROCESS', 0)
                | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
            )
        else:
            kwargs['start_new_session'] = True
        return subprocess.Popen(args, **kwargs)
