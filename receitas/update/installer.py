"""Download, verify and prepare a new version, then hand over to the right installer.

How the app was installed decides how it updates (``install_kind``):

* ``windows``  – Windows installer: the new installer runs silently and reopens the app.
* ``appimage`` – Linux AppImage: the AppImage file is swapped (old one kept as backup).
* ``macos``    – macOS .app: the new .app from the .dmg replaces the old one (with backup).
* ``pyz``      – older ZIP installs: files are swapped by ``apply.py`` after a trial start.
  On Windows these move to the installer instead ("Nova forma de instalar").

Nothing changes until the download is complete and matches the published SHA-256.
Settings, keys, templates and history live in the user-data folder and are never touched.
"""

import base64
import hashlib
import os
import shlex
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

from receitas.update.release import NATIVE_ASSETS  # noqa: E402,F401  (one list of file names)

WINDOWS_INSTALLER = NATIVE_ASSETS['windows']
MACOS_INSTALLER = NATIVE_ASSETS['macos']
LINUX_APPIMAGE = NATIVE_ASSETS['appimage']
UPDATABLE = ('pyz', 'windows', 'macos', 'appimage')
WINDOWS_EXE = 'Esquematizador.exe'
WINDOWS_LOG = 'instalacao.log'
WINDOWS_SILENT = ('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-', '/RELAUNCH=1')
UPDATE_FAILED_FLAG = '--update-failed'


def ps_quote(value):
    """A PowerShell single-quoted string (no variables or escapes are interpreted inside)."""
    return "'" + str(value).replace("'", "''") + "'"


def windows_waiter(installer_file, args, reopen):
    """PowerShell that runs the installer and reopens the old program if it fails.

    ``Process.WaitForExit`` waits for the installer only (``Start-Process -Wait`` would also
    wait for the program the installer reopens). Paths are single-quoted, so spaces, accents
    and apostrophes in folder names (like ``João D'Ávila``) are safe.
    """
    line = ' '.join(f'/LOG="{a[5:]}"' if a.startswith('/LOG=') else a for a in args)
    return '\n'.join(
        [
            "$ErrorActionPreference = 'Stop'",
            'try {',
            '  $info = New-Object System.Diagnostics.ProcessStartInfo',
            f'  $info.FileName = {ps_quote(installer_file)}',
            f'  $info.Arguments = {ps_quote(line)}',
            '  $info.UseShellExecute = $false',
            '  $p = [System.Diagnostics.Process]::Start($info)',
            '  $p.WaitForExit()',
            '  $code = $p.ExitCode',
            '} catch { $code = -1 }',
            'if ($code -ne 0) {',
            '  $again = New-Object System.Diagnostics.ProcessStartInfo',
            f'  $again.FileName = {ps_quote(reopen[0])}',
            # list2cmdline quotes arguments with spaces (Start-Process -ArgumentList would not).
            f'  $again.Arguments = {ps_quote(subprocess.list2cmdline([str(a) for a in [*reopen[1:], UPDATE_FAILED_FLAG]]))} + " $code"',
            '  $again.UseShellExecute = $false',
            '  [void][System.Diagnostics.Process]::Start($again)',
            '}',
        ]
    )


def powershell():
    if os.name != 'nt':
        return None  # the helper is for the Windows installer only
    root = os.environ.get('SystemRoot') or r'C:\Windows'
    candidate = Path(root) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    if candidate.is_file():
        return candidate
    found = shutil.which('powershell')
    return Path(found) if found else None


def install_kind(argv0=None, executable=None, frozen=None, platform=None, environ=None):
    """How this copy of the program was installed (see the module docstring)."""
    argv0 = Path(argv0 or sys.argv[0])
    if argv0.suffix.lower() == '.pyz':
        return 'pyz'
    frozen = getattr(sys, 'frozen', False) if frozen is None else frozen
    if not frozen:
        return 'source'
    exe = Path(executable or sys.executable)
    platform = platform or sys.platform
    environ = os.environ if environ is None else environ
    if platform.startswith('win'):
        return 'windows' if any(exe.parent.glob('unins*.exe')) else 'frozen'
    if platform == 'darwin':
        return 'macos' if '.app/Contents/MacOS' in exe.as_posix() else 'frozen'
    if environ.get('APPIMAGE'):
        return 'appimage'
    return 'frozen'


def prune_downloads(folder, keep=None):
    """Remove installers and unfinished downloads left by earlier updates (each one 25–50 MB).

    Errors are ignored: right after an update the installer may still be finishing and its
    file is in use; it will be removed next time.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return 0
    removed = 0
    names = set(NATIVE_ASSETS.values())
    for path in folder.iterdir():
        if keep is not None and path.name == Path(keep).name:
            continue
        if path.is_file() and (path.name in names or path.suffix == '.part' or path.name == 'atualizar.sh'):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def clean_previous_version(kind=None, target=None):
    """Remove the copy of the previous version kept during an AppImage or Mac update.

    It is only there to undo a swap that fails half-way. Once the new version is open
    and running, it is not needed anymore (and takes about 45 MB).
    """
    kind = kind or install_kind()
    if kind not in ('appimage', 'macos'):
        return []
    target = Path(target) if target else install_dir()
    removed = []
    for suffix in ('.anterior', '.novo'):
        leftover = target.with_name(target.name + suffix)
        try:
            if leftover.is_dir() and not leftover.is_symlink():
                shutil.rmtree(leftover)
            elif leftover.exists():
                leftover.unlink()
            else:
                continue
            removed.append(leftover.name)
        except OSError:
            pass
    return removed


def is_packaged(argv0=None):
    """True when this copy can update itself (an installed or packaged copy, not source)."""
    return install_kind(argv0) in UPDATABLE


def install_dir(argv0=None):
    """The folder (or file, for an AppImage) that an update replaces."""
    kind = install_kind(argv0)
    if kind == 'appimage':
        return Path(os.environ['APPIMAGE'])
    if kind == 'macos':
        exe = Path(sys.executable).resolve()
        return next(p for p in exe.parents if p.suffix == '.app')
    if kind in ('windows', 'frozen'):
        return Path(sys.executable).resolve().parent
    return Path(argv0 or sys.argv[0]).resolve().parent


def console_python(executable=None):
    """python.exe next to pythonw.exe on Windows, so pip and checks can run."""
    exe = Path(executable or sys.executable)
    if exe.name.lower() == 'pythonw.exe' and exe.with_name('python.exe').is_file():
        return exe.with_name('python.exe')
    return exe


def detached(args, cwd=None):
    """Start a process that outlives the app (the app closes right after)."""
    kwargs = {'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
    if cwd:
        kwargs['cwd'] = str(cwd)
    if os.name == 'nt':
        kwargs['creationflags'] = (
            NO_WINDOW
            | getattr(subprocess, 'DETACHED_PROCESS', 0)
            | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
        )
    else:
        kwargs['start_new_session'] = True
    return subprocess.Popen([str(a) for a in args], **kwargs)


class Installer:
    def __init__(
        self,
        release,
        app_dir,
        progress=None,
        cancel=None,
        python=None,
        kind=None,
        work_dir=None,
        platform=None,
    ):
        self.release = release
        self.app_dir = Path(app_dir)
        self.kind = kind or install_kind()
        self.platform = platform or sys.platform
        # Older Windows ZIP installs move to the installer when the release has one.
        self.migrating = False
        if self.kind == 'pyz' and self.platform.startswith('win') and release.asset_for('windows'):
            self.kind = 'windows'
            self.migrating = True
        asset = release.asset_for(self.kind)
        if not asset:
            raise AppError('update_failed', detail=f'no release asset for {self.kind}')
        self.asset_name, self.asset_url, self.asset_size = asset
        default_work = (
            self.app_dir / '.update'
            if self.kind == 'pyz'
            else Path(work_dir or self.app_dir.parent) / '.update'
        )
        self.work = Path(work_dir) if work_dir else default_work
        self.progress = progress or (lambda fraction, text: None)
        self.cancel = cancel
        self.python = Path(python) if python else console_python()

    def _cancelled(self):
        return self.cancel is not None and self.cancel.is_set()

    # --- shared steps ---------------------------------------------------------
    def download(self):
        self.work.mkdir(parents=True, exist_ok=True)
        target = self.work / self.asset_name
        if self.kind != 'pyz':
            prune_downloads(self.work, keep=None)
        part = target.with_suffix(target.suffix + '.part')
        part.unlink(missing_ok=True)
        try:
            with requests.get(self.asset_url, stream=True, timeout=(10, 30)) as response:
                if not response.ok:
                    raise AppError('update_offline', detail=f'download status {response.status_code}')
                total = int(response.headers.get('content-length') or self.asset_size or 0)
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
            if len(parts) == 2 and parts[1].lstrip('*') == self.asset_name:
                return parts[0].lower()
        raise AppError('update_damaged', detail='asset missing from checksum list')

    def verify_checksum(self, path):
        self.progress(0.72, 'Conferindo o arquivo…')
        digest = hashlib.sha256()
        with open(path, 'rb') as handle:
            for chunk in iter(lambda: handle.read(CHUNK), b''):
                digest.update(chunk)
        if digest.hexdigest() != self.expected_checksum():
            Path(path).unlink(missing_ok=True)
            raise AppError('update_damaged', detail='checksum mismatch')

    def verify(self, archive):
        """Checksum, and for the ZIP layout also an intact archive with the program inside."""
        self.verify_checksum(archive)
        if self.kind != 'pyz':
            return
        try:
            with zipfile.ZipFile(archive) as zf:
                if zf.testzip() is not None or PROGRAM_FILE not in zf.namelist():
                    raise AppError('update_damaged', detail='archive incomplete')
        except zipfile.BadZipFile:
            Path(archive).unlink(missing_ok=True)
            raise AppError('update_damaged', detail='not a zip') from None

    # --- ZIP (pyz) layout ---------------------------------------------------------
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

    # --- entry points -----------------------------------------------------------
    def prepare(self):
        """Everything up to (not including) replacing files. Returns what ``launch_apply`` needs."""
        download = self.download()
        self.verify(download)
        if self.kind == 'pyz':
            staging = self.stage(download)
            self.prepare_dependencies(staging)
            self.trial(staging)
            result = staging
        else:
            result = download
        self.progress(1.0, 'Tudo pronto. Reiniciando…')
        return result

    def launch_apply(self, prepared, pid=None):
        """Hand over to the installer/swap step, which waits for the app to close."""
        pid = pid or os.getpid()
        if self.kind == 'windows':
            return detached(self.windows_command(prepared), cwd=Path(prepared).parent)
        if self.kind == 'appimage':
            return self._swap_appimage(prepared, pid)
        if self.kind == 'macos':
            return self._swap_mac_app(prepared, pid)
        return detached(
            [self.python, Path(prepared) / PROGRAM_FILE, '--apply-update', prepared, self.app_dir, pid],
            cwd=self.app_dir,
        )

    def windows_command(self, installer_file):
        """Run the installer silently; if it fails, reopen the old version with an explanation.

        Inno Setup closes the program, installs and reopens it (/RELAUNCH=1). When it fails
        (disk full, a file locked by an antivirus…) it puts the old files back but would not
        reopen anything, so a hidden PowerShell waits for it and reopens the old program with
        ``--update-failed``. The installer log goes to the update folder in the user's data.
        """
        args = [*WINDOWS_SILENT, f'/LOG={self.work / WINDOWS_LOG}']
        shell = powershell()
        if shell is None:
            return [installer_file, *args]  # very old or locked-down Windows: just install
        if self.migrating:  # an old ZIP copy: reopen it the way it was started
            reopen = [Path(sys.executable), self.app_dir / PROGRAM_FILE]
        else:
            reopen = [self.app_dir / WINDOWS_EXE]
        script = windows_waiter(installer_file, args, reopen)
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        return [shell, '-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-EncodedCommand', encoded]

    def _swap_appimage(self, new_file, pid):
        """Replace the AppImage file (the running one keeps working until it closes)."""
        target = self.app_dir
        staged = target.with_name(target.name + '.novo')
        backup = target.with_name(target.name + '.anterior')
        shutil.copy2(new_file, staged)
        staged.chmod(0o755)
        if target.exists():
            shutil.copy2(target, backup)
        os.replace(staged, target)
        script = f'while kill -0 {int(pid)} 2>/dev/null; do sleep 0.2; done; exec {shlex.quote(str(target))}'
        return detached(['/bin/sh', '-c', script])

    def mac_swap_script(self, dmg, pid):
        app = self.app_dir
        mount = self.work / 'montagem'
        q = shlex.quote
        return '\n'.join(
            [
                'set -u',
                f'while kill -0 {int(pid)} 2>/dev/null; do sleep 0.2; done',
                f'mkdir -p {q(str(mount))}',
                f'hdiutil detach {q(str(mount))} -quiet 2>/dev/null',  # left over from an interrupted try
                f'if ! hdiutil attach -nobrowse -readonly -mountpoint {q(str(mount))} {q(str(dmg))}; then',
                f'  open {q(str(app))}',  # never leave her with the program closed
                '  exit 1',
                'fi',
                f'rm -rf {q(str(app) + ".novo")}',
                f'if ditto {q(str(mount / app.name))} {q(str(app) + ".novo")}; then',
                f'  rm -rf {q(str(app) + ".anterior")}',
                f'  mv {q(str(app))} {q(str(app) + ".anterior")} && mv {q(str(app) + ".novo")} {q(str(app))} '
                f'|| mv {q(str(app) + ".anterior")} {q(str(app))}',
                'fi',
                f'hdiutil detach {q(str(mount))} -quiet',
                f'open {q(str(app))}',
            ]
        )

    def _swap_mac_app(self, dmg, pid):
        script = self.work / 'atualizar.sh'
        script.write_text(self.mac_swap_script(dmg, pid) + '\n', encoding='utf-8')
        return detached(['/bin/sh', script])
