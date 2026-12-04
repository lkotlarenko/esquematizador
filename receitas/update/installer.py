"""Download, verify and hand over to the system's own way of installing a new version.

How the app was installed decides how it updates (``install_kind``):

* ``windows``  – the Inno Setup installer is opened the normal Windows way (a visible window,
  no command prompt, no helper scripts) with its standard upgrade switches: it closes the app,
  updates the files in place and reopens it. If installing fails, the installer itself reopens
  the old version, which then explains what happened.
* ``appimage`` – Linux AppImage: the file is replaced (old one kept until the new one runs).
* ``macos``    – macOS .app: the .app from the .dmg replaces the old one (with rollback).
* ``source`` / ``frozen`` – running from the source files or an unrecognised package: no
  self-update (the app points to the download page instead).

Nothing changes until the download has the published size, looks like the right kind of file,
matches the published SHA-256 and, on Windows, carries no broken signature. On macOS and Linux
the new version is started only after this one has closed (no scripts are written anywhere).
Settings, keys, templates and history live in the user-data folder and are never touched.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from threading import Event
from typing import Any

from receitas.errors import AppError
from receitas.update import user_agent
from receitas.update.release import NATIVE_ASSETS, Release

CHUNK = 64 * 1024

WINDOWS_INSTALLER = NATIVE_ASSETS['windows']
MACOS_INSTALLER = NATIVE_ASSETS['macos']
LINUX_APPIMAGE = NATIVE_ASSETS['appimage']
UPDATABLE = ('windows', 'macos', 'appimage')
WINDOWS_EXE = 'Esquematizador.exe'
WINDOWS_LOG = 'instalacao.log'
# The installer opens as its normal, visible window, in its short update form (/UPDATE=1, read by
# our installer script: no first-install pages), and she clicks Instalar herself. No silent or
# message-hiding switches: a program starting a freshly downloaded installer silently is exactly
# what antivirus behaviour shields look for. /RELAUNCH=1 reopens the app when Setup finishes.
WINDOWS_SWITCHES = (
    '/SP-',
    '/UPDATE=1',
    '/NORESTART',
    '/RELAUNCH=1',
)
UPDATE_FAILED_FLAG = '--update-failed'
UPDATE_CANCELLED_FLAG = '--update-cancelled'
CACHE_FOLDER = 'EsquematizadorReceitas'
# What each download must start (or, for a disk image, end) with.
WINDOWS_MAGIC, APPIMAGE_MAGIC, DMG_TRAILER = b'MZ', b'\x7fELF', b'koly'

# Started after the app has closed (macOS/Linux): see ``relaunch_after_exit``.
PENDING_RELAUNCH: list[str] = []


def cache_dir(platform: str | None = None, environ: Mapping[str, str] | None = None) -> Path:
    """The per-user folder for downloaded updates (a cache: safe to empty at any time)."""
    system = platform or sys.platform
    env = os.environ if environ is None else environ
    if system.startswith('win'):
        base = Path(env.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
        return base / CACHE_FOLDER / 'Atualizacao'
    if system == 'darwin':
        return Path.home() / 'Library' / 'Caches' / CACHE_FOLDER / 'Atualizacao'
    return Path(env.get('XDG_CACHE_HOME') or Path.home() / '.cache') / CACHE_FOLDER / 'atualizacao'


def looks_right(path: Path, kind: str) -> bool:
    """True when the file is the kind of program we asked for (not, say, an error page)."""
    try:
        with open(path, 'rb') as handle:
            head = handle.read(4)
            if kind == 'macos':
                handle.seek(-512, os.SEEK_END)
                return handle.read(4) == DMG_TRAILER
    except OSError:
        return False
    if kind == 'windows':
        return head[:2] == WINDOWS_MAGIC
    if kind == 'appimage':
        return head == APPIMAGE_MAGIC
    return True


# WinVerifyTrust results that mean "this file was changed after it was signed" (or the signer
# was revoked or blocked). An unsigned file is not one of them: releases are signed only once
# code signing is approved, and the published SHA-256 already proves the file is the real one.
TAMPERED = {0x80096010, 0x800B0111, 0x800B010C, 0x80096019}
NOT_SIGNED = {0x800B0100, 0x800B0003, 0x800B0001}


def authenticode(path: Path) -> str:
    """Windows signature check of a downloaded installer: 'signed', 'unsigned', 'tampered',
    'unverified' (signed, but Windows couldn't confirm it) or 'unknown' (not on Windows)."""
    if sys.platform != 'win32':
        return 'unknown'
    from ctypes import wintypes

    class FileInfo(ctypes.Structure):
        _fields_ = [
            ('cbStruct', wintypes.DWORD),
            ('pcwszFilePath', wintypes.LPCWSTR),
            ('hFile', wintypes.HANDLE),
            ('pgKnownSubject', ctypes.c_void_p),
        ]

    class TrustData(ctypes.Structure):
        _fields_ = [
            ('cbStruct', wintypes.DWORD),
            ('pPolicyCallbackData', ctypes.c_void_p),
            ('pSIPClientData', ctypes.c_void_p),
            ('dwUIChoice', wintypes.DWORD),
            ('fdwRevocationChecks', wintypes.DWORD),
            ('dwUnionChoice', wintypes.DWORD),
            ('pFile', ctypes.POINTER(FileInfo)),
            ('dwStateAction', wintypes.DWORD),
            ('hWVTStateData', wintypes.HANDLE),
            ('pwszURLReference', wintypes.LPCWSTR),
            ('dwProvFlags', wintypes.DWORD),
            ('dwUIContext', wintypes.DWORD),
            ('pSignatureSettings', ctypes.c_void_p),
        ]

    class Guid(ctypes.Structure):
        _fields_ = [
            ('Data1', wintypes.DWORD),
            ('Data2', wintypes.WORD),
            ('Data3', wintypes.WORD),
            ('Data4', ctypes.c_ubyte * 8),
        ]

    action = Guid(
        0xAAC56B, 0xCD44, 0x11D0, (ctypes.c_ubyte * 8)(0x8C, 0xC2, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE)
    )
    info = FileInfo(ctypes.sizeof(FileInfo), str(path), None, None)
    data = TrustData()
    data.cbStruct = ctypes.sizeof(TrustData)
    data.dwUIChoice = 2  # WTD_UI_NONE
    data.fdwRevocationChecks = 0  # WTD_REVOKE_NONE (no network wait)
    data.dwUnionChoice = 1  # WTD_CHOICE_FILE
    data.pFile = ctypes.pointer(info)
    data.dwStateAction = 1  # WTD_STATEACTION_VERIFY
    verify = ctypes.WinDLL('wintrust').WinVerifyTrust
    verify.restype = ctypes.c_long
    result = verify(None, ctypes.byref(action), ctypes.byref(data)) & 0xFFFFFFFF
    data.dwStateAction = 2  # WTD_STATEACTION_CLOSE
    verify(None, ctypes.byref(action), ctypes.byref(data))
    if result == 0:
        return 'signed'
    if result in NOT_SIGNED:
        return 'unsigned'
    if result in TAMPERED:
        return 'tampered'
    return 'unverified'


def shell_open(path: Path, arguments: str, cwd: Path) -> None:
    """Open a program the way double-clicking it does (``ShellExecute``): a normal, visible start."""
    if sys.platform != 'win32':
        raise OSError('only on Windows')
    fresh_environment()
    os.startfile(str(path), 'open', arguments, str(cwd))


def fresh_environment() -> None:
    """Tell the next frozen program not to reuse this one's internal settings.

    The installer, and the new version it reopens, inherit this process's environment. PyInstaller
    documents this switch for exactly that case (a frozen program starting another one, or a new
    copy of itself). Called only right before handing over, when this copy is about to close.
    """
    os.environ['PYINSTALLER_RESET_ENVIRONMENT'] = '1'


def relaunch_after_exit() -> None:
    """Start the new version (macOS/Linux) once this one has closed and let go of its lock.

    Called by the launcher as its very last step, so the new copy never meets the old one.
    """
    if not PENDING_RELAUNCH:
        return
    command = list(PENDING_RELAUNCH)
    PENDING_RELAUNCH.clear()
    fresh_environment()
    try:
        if sys.platform == 'darwin':
            subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        else:
            os.execv(command[0], command)
    except OSError:
        pass  # the new version is in place; she opens it from its usual shortcut


def install_kind(
    executable: Path | str | None = None,
    frozen: bool | None = None,
    platform: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    """How this copy of the program was installed (see the module docstring)."""
    frozen = getattr(sys, 'frozen', False) if frozen is None else frozen
    if not frozen:
        return 'source'
    exe = Path(executable or sys.executable)
    platform = platform or sys.platform
    env: Mapping[str, str] = os.environ if environ is None else environ
    if platform.startswith('win'):
        return 'windows' if any(exe.parent.glob('unins*.exe')) else 'frozen'
    if platform == 'darwin':
        return 'macos' if '.app/Contents/MacOS' in exe.as_posix() else 'frozen'
    if env.get('APPIMAGE'):
        return 'appimage'
    return 'frozen'


def prune_downloads(folder: Path | str, keep: str | Path | None = None) -> int:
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
        # 'atualizar.sh' was the Mac helper of versions before 3.11; only ever deleted now.
        if path.is_file() and (path.name in names or path.suffix == '.part' or path.name == 'atualizar.sh'):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def clean_previous_version(kind: str | None = None, target: Path | None = None) -> list[Any]:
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


def is_packaged() -> bool:
    """True when this copy can update itself (an installed copy, not the source files)."""
    return install_kind() in UPDATABLE


def install_dir() -> Path:
    """The folder (or file, for an AppImage) that an update replaces."""
    kind = install_kind()
    if kind == 'appimage':
        return Path(os.environ['APPIMAGE'])
    if kind == 'macos':
        exe = Path(sys.executable).resolve()
        return next(p for p in exe.parents if p.suffix == '.app')
    if kind in ('windows', 'frozen'):
        return Path(sys.executable).resolve().parent
    return Path(sys.argv[0]).resolve().parent


class Installer:
    """Downloads, verifies and applies one update for the way this copy was installed."""

    def __init__(
        self,
        release: Release,
        app_dir: Path,
        progress: Callable[..., Any] | None = None,
        cancel: Event | None = None,
        kind: str | None = None,
        work_dir: Path | None = None,
        platform: str | None = None,
    ) -> None:
        self.release = release
        self.app_dir = Path(app_dir)
        self.kind = kind or install_kind()
        self.platform = platform or sys.platform
        asset = release.asset_for(self.kind)
        if not asset:
            raise AppError('update_failed', detail=f'no release asset for {self.kind}')
        self.asset_name, self.asset_url, self.asset_size = asset
        self.work = Path(work_dir) if work_dir else cache_dir(self.platform)
        self.progress = progress or (lambda fraction, text: None)
        self.cancel = cancel

    def _cancelled(self) -> bool:
        return self.cancel is not None and self.cancel.is_set()

    # --- shared steps ---------------------------------------------------------
    def download(self) -> Path:
        """Download the update into the per-user update cache, with progress; returns the file."""
        import requests

        self.work.mkdir(parents=True, exist_ok=True)
        target = self.work / self.asset_name
        prune_downloads(self.work, keep=None)
        part = target.with_suffix(target.suffix + '.part')
        part.unlink(missing_ok=True)
        try:
            with requests.get(
                self.asset_url, stream=True, timeout=(10, 30), headers={'User-Agent': user_agent()}
            ) as response:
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

    def expected_checksum(self) -> str:
        """The SHA-256 the release publishes for this download."""
        import requests

        try:
            response = requests.get(
                self.release.checksums_url, timeout=(10, 20), headers={'User-Agent': user_agent()}
            )
        except requests.RequestException as exc:
            raise AppError('update_offline', detail=f'checksums: {type(exc).__name__}') from None
        if not response.ok:
            raise AppError('update_offline', detail=f'checksums status {response.status_code}')
        for line in response.text.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].lstrip('*') == self.asset_name:
                return parts[0].lower()
        raise AppError('update_damaged', detail='asset missing from checksum list')

    def verify(self, path: Path) -> None:
        """Raise AppError (and delete the file) unless it is exactly the published download.

        Checks, in order: the size GitHub announced, that it is the right kind of program, the
        published SHA-256, and (Windows) that any signature on it is intact.
        """
        self.progress(0.72, 'Conferindo o arquivo…')
        problem = ''
        size = Path(path).stat().st_size
        if self.asset_size and size != self.asset_size:
            problem = f'size {size} != {self.asset_size}'
        elif not looks_right(Path(path), self.kind):
            problem = f'not a {self.kind} file'
        else:
            digest = hashlib.sha256()
            with open(path, 'rb') as handle:
                for chunk in iter(lambda: handle.read(CHUNK), b''):
                    digest.update(chunk)
            if digest.hexdigest() != self.expected_checksum():
                problem = 'checksum mismatch'
            elif self.kind == 'windows' and authenticode(Path(path)) == 'tampered':
                problem = 'signature broken'
        if problem:
            Path(path).unlink(missing_ok=True)
            raise AppError('update_damaged', detail=problem)

    verify_checksum = verify  # the name used before 3.11

    # --- entry points -----------------------------------------------------------
    def location_problem(self) -> str | None:
        """The error kind when this copy sits where it can't be replaced (checked before downloading).

        A Mac app opened straight from Downloads runs from a hidden read-only copy ("translocation");
        an AppImage may sit in a folder only an administrator can write to.
        """
        if self.kind == 'macos':
            app = self.app_dir
            if 'AppTranslocation' in app.parts or not os.access(app.parent, os.W_OK):
                return 'update_mac_location'
        if self.kind == 'appimage' and not os.access(self.app_dir.parent, os.W_OK):
            return 'update_linux_location'
        return None

    def prepare(self) -> Path:
        """Everything up to (not including) installing. Returns what ``launch_apply`` needs."""
        problem = self.location_problem()
        if problem:
            raise AppError(problem, detail=str(self.app_dir))
        download = self.download()
        self.verify(download)
        self.progress(1.0, 'Tudo pronto. Vai abrir a janela de instalação: clique em Instalar.')
        return download

    def windows_arguments(self) -> list[str]:
        """The installer's update form (visible, she clicks Instalar), with its log in the update cache."""
        return [*WINDOWS_SWITCHES, f'/LOG={self.work / WINDOWS_LOG}']

    def launch_apply(self, prepared: Path) -> None:
        """Install the prepared update; the app closes right after this returns.

        Windows: the installer is opened normally and takes over (closes the app, installs,
        reopens it). macOS/Linux: the new version is put in place now, with rollback, and is
        started by the launcher once this copy has closed.
        """
        if self.kind == 'windows':
            shell_open(
                Path(prepared), subprocess.list2cmdline(self.windows_arguments()), Path(prepared).parent
            )
        elif self.kind == 'appimage':
            self._swap_appimage(Path(prepared))
        elif self.kind == 'macos':
            self._swap_mac_app(Path(prepared))
        else:
            raise AppError('update_failed', detail=f'no update method for {self.kind}')

    def _swap_appimage(self, new_file: Path) -> None:
        """Replace the AppImage file (the running one keeps working until it closes)."""
        target = self.app_dir
        staged = target.with_name(target.name + '.novo')
        backup = target.with_name(target.name + '.anterior')
        shutil.copy2(new_file, staged)
        staged.chmod(0o755)
        if target.exists():
            shutil.copy2(target, backup)
        os.replace(staged, target)
        PENDING_RELAUNCH[:] = [str(target)]

    def _swap_mac_app(self, dmg: Path, run: Callable[..., Any] = subprocess.run) -> None:
        """Copy the new .app out of the disk image and swap it in (the old one is the rollback)."""
        app = self.app_dir
        mount = self.work / 'montagem'
        mount.mkdir(parents=True, exist_ok=True)
        quiet: dict[str, Any] = {'capture_output': True, 'check': False, 'timeout': 300}
        run(['hdiutil', 'detach', str(mount), '-quiet'], **quiet)  # left over from an interrupted try
        if run(
            ['hdiutil', 'attach', '-nobrowse', '-readonly', '-mountpoint', str(mount), str(dmg)], **quiet
        ).returncode:
            raise AppError('update_failed', detail='could not open the disk image')
        staged = app.with_name(app.name + '.novo')
        backup = app.with_name(app.name + '.anterior')
        try:
            shutil.rmtree(staged, ignore_errors=True)
            if run(['ditto', str(mount / app.name), str(staged)], **quiet).returncode:
                raise AppError('update_failed', detail='could not copy the new app')
            shutil.rmtree(backup, ignore_errors=True)
            os.replace(app, backup)
            try:
                os.replace(staged, app)
            except OSError:
                os.replace(backup, app)  # put the old one back: never leave her without the program
                raise
        finally:
            run(['hdiutil', 'detach', str(mount), '-quiet'], **quiet)
        PENDING_RELAUNCH[:] = ['open', '-n', str(app)]


def __getattr__(name: str) -> Any:
    """``module.requests`` still works (tests reach it so); the library itself loads lazily."""
    if name == 'requests':
        import requests

        return requests
    raise AttributeError(name)
