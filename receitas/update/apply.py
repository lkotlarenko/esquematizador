"""Swap in a prepared version once the running app has closed, with automatic rollback.

Runs in its own small process (started from the *new* version's archive):

1. wait for the old app to exit;
2. back up every file that will be replaced;
3. copy the new files in (each one atomically);
4. if anything fails, put the backed-up files back;
5. reopen the app.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from receitas.update import PROGRAM_FILE


def wait_for_exit(pid, timeout=120):
    """Wait until process ``pid`` has finished (or the timeout passes)."""
    deadline = time.monotonic() + timeout
    if os.name == 'nt':
        import ctypes

        synchronize = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(synchronize, False, int(pid))
        if not handle:
            return True
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(handle, int(timeout * 1000)) == 0
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    while time.monotonic() < deadline:
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            pass
        time.sleep(0.2)
    return False


def _log(app_dir, data):
    try:
        folder = Path(app_dir) / '.update'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'last-update.json').write_text(
            json.dumps(dict(data, at=datetime.now().isoformat(timespec='seconds')), indent=2),
            encoding='utf-8',
        )
    except OSError:
        pass


def replace_files(staging, app_dir):
    """Copy staged files over the installation; on any failure, restore and re-raise."""
    staging, app_dir = Path(staging), Path(app_dir)
    backup = app_dir / '.update' / 'backup'
    shutil.rmtree(backup, ignore_errors=True)
    backup.mkdir(parents=True)
    names = sorted(p.name for p in staging.iterdir() if p.is_file())
    replaced, created = [], []
    try:
        for name in names:
            target = app_dir / name
            if target.exists():
                shutil.copy2(target, backup / name)
            temp = app_dir / (name + '.novo')
            shutil.copy2(staging / name, temp)
            os.replace(temp, target)
            (replaced if (backup / name).exists() else created).append(name)
    except BaseException:
        for name in replaced:
            try:
                os.replace(backup / name, app_dir / name)
            except OSError:
                pass
        for name in created:
            (app_dir / name).unlink(missing_ok=True)
        for name in names:
            (app_dir / (name + '.novo')).unlink(missing_ok=True)
        raise
    return names


def relaunch(app_dir, executable=None):
    exe = Path(executable or sys.executable)
    if os.name == 'nt' and exe.with_name('pythonw.exe').is_file():
        exe = exe.with_name('pythonw.exe')
    kwargs = {
        'cwd': str(app_dir),
        'stdin': subprocess.DEVNULL,
        'stdout': subprocess.DEVNULL,
        'stderr': subprocess.DEVNULL,
    }
    if os.name == 'nt':
        kwargs['creationflags'] = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(
            subprocess, 'CREATE_NEW_PROCESS_GROUP', 0
        )
    else:
        kwargs['start_new_session'] = True
    return subprocess.Popen([str(exe), str(Path(app_dir) / PROGRAM_FILE)], **kwargs)


def apply_update(staging, app_dir, pid, reopen=True, wait=wait_for_exit, launcher=relaunch):
    """Entry point for ``--apply-update``. Returns True when the new version is in place."""
    if not wait(pid):
        _log(app_dir, {'ok': False, 'reason': 'old app did not close'})
        return False
    try:
        names = replace_files(staging, app_dir)
    except Exception as exc:
        _log(app_dir, {'ok': False, 'reason': type(exc).__name__})
        if reopen:
            launcher(app_dir)
        return False
    _log(app_dir, {'ok': True, 'files': names})
    if reopen:
        launcher(app_dir)
    return True


def clean_old_work(app_dir, min_age=3600):
    """Remove leftovers from earlier updates (called at normal startup).

    Recent entries are kept: the swap process may still be finishing from its staging folder.
    """
    work = Path(app_dir) / '.update'
    if not work.is_dir():
        return
    now = time.time()
    for entry in work.iterdir():
        try:
            old = now - entry.stat().st_mtime > min_age
        except OSError:
            continue
        if old and (entry.name.startswith('staging-') or entry.suffix in ('.zip', '.part')):
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
