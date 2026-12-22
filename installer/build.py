"""Build the native installers. Used by GitHub Actions; runs on the matching OS.

  python installer/build.py app        # PyInstaller --onedir app (dist/Esquematizador[.app])
  python installer/build.py smoke      # start the built app with --check
  python installer/build.py bootloader-check   # Windows: PyInstaller's starter was compiled here
  python installer/build.py windows    # Inno Setup → dist/Esquematizador-Instalador-Windows.exe
  python installer/build.py macos      # dist/Esquematizador-Instalador-macOS.dmg
  python installer/build.py linux      # dist/Esquematizador-Linux.AppImage
  python installer/build.py checksums FILE...   # write dist/SHA256SUMS.txt

Release artifacts are only ever built by CI from the tagged source (see
.github/workflows/package.yml); locally built files are for testing only.
"""

import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / 'dist'
BUILD = ROOT / 'build'
APP_NAME = 'Esquematizador'

WINDOWS_INSTALLER = 'Esquematizador-Instalador-Windows.exe'
MACOS_INSTALLER = 'Esquematizador-Instalador-macOS.dmg'
LINUX_APPIMAGE = 'Esquematizador-Linux.AppImage'

# Pinned tools, verified by SHA-256 before use (digests published by GitHub for these assets).
APPIMAGETOOL = (
    'https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage',
    'ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0',
)
APPIMAGE_RUNTIME = (
    'https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64',
    '2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d',
)
ISCC_DEFAULT = Path(r'C:\Program Files (x86)\Inno Setup 6\ISCC.exe')


def version():
    text = (ROOT / 'receitas' / '__init__.py').read_text(encoding='utf-8')
    return re.search(r"__version__\s*=\s*'([^']+)'", text).group(1)


def run(args, **kwargs):
    print('+', ' '.join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args], check=True, **kwargs)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_pinned(url, expected, target):
    """Download a build tool and refuse it unless the SHA-256 matches the pinned value."""
    target = Path(target)
    if not target.exists() or sha256(target) != expected:
        target.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as response, open(target, 'wb') as out:
            shutil.copyfileobj(response, out)
    actual = sha256(target)
    if actual != expected:
        target.unlink(missing_ok=True)
        raise SystemExit(f'checksum mismatch for {url}: {actual}')
    target.chmod(target.stat().st_mode | stat.S_IXUSR)
    return target


def windows_version_info(ver):
    """PyInstaller version resource: product name and version must match on every build."""
    major, minor, patch = (int(x) for x in ver.split('.'))
    numbers = f'({major}, {minor}, {patch}, 0)'
    fields = {
        'CompanyName': 'Elly (lkotlarenko)',
        'FileDescription': 'Esquematizador de Receitas',
        'FileVersion': ver,
        'InternalName': APP_NAME,
        'LegalCopyright': 'MIT License - Elly (lkotlarenko)',
        'OriginalFilename': f'{APP_NAME}.exe',
        'ProductName': APP_NAME,
        'ProductVersion': ver,
    }
    strings = ',\n'.join(f"          StringStruct('{k}', '{v}')" for k, v in fields.items())
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([
      StringTable('041604B0', [
{strings}
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])])
  ]
)
"""


def build_app():
    ver = version()
    env = dict(os.environ, ESQ_VERSION=ver, PYTHONHASHSEED='0')
    if sys.platform == 'win32':
        info = BUILD / 'version_info.txt'
        info.parent.mkdir(parents=True, exist_ok=True)
        info.write_text(windows_version_info(ver), encoding='utf-8')
        env['ESQ_VERSION_FILE'] = str(info)
    run(
        [
            sys.executable,
            '-m',
            'PyInstaller',
            '--noconfirm',
            '--clean',
            '--distpath',
            DIST,
            '--workpath',
            BUILD / 'pyinstaller',
            HERE / 'esquematizador.spec',
        ],
        env=env,
    )


def app_executable():
    if sys.platform == 'win32':
        return DIST / APP_NAME / f'{APP_NAME}.exe'
    if sys.platform == 'darwin':
        return DIST / f'{APP_NAME}.app' / 'Contents' / 'MacOS' / APP_NAME
    return DIST / APP_NAME / APP_NAME


def bootloader_check(max_age_hours=6):
    """Windows: refuse to build with PyInstaller's prebuilt starter program.

    The release workflow compiles it from source right before building (see package.yml); a starter
    older than a few hours means the stock prebuilt one, shared by countless other programs, is
    still in place.
    """
    import time

    import PyInstaller

    folder = Path(PyInstaller.__file__).parent / 'bootloader' / 'Windows-64bit-intel'
    starters = [folder / name for name in ('run.exe', 'runw.exe')]
    missing = [p.name for p in starters if not p.is_file()]
    if missing:
        raise SystemExit(f'PyInstaller starter missing: {missing}')
    for path in starters:
        age = (time.time() - path.stat().st_mtime) / 3600
        print(f'{path.name}: sha256 {sha256(path)} built {age:.1f} h ago', flush=True)
        if age > max_age_hours:
            raise SystemExit(f'{path.name} was not compiled in this build (prebuilt starter still in place)')


def smoke():
    """The packaged app must start and import everything (no window is opened)."""
    run([app_executable(), '--check'])


def build_windows():
    iscc = Path(os.environ.get('ISCC', ISCC_DEFAULT))
    if not iscc.is_file():
        raise SystemExit(f'Inno Setup compiler not found at {iscc} (set ISCC)')
    sys.path.insert(0, str(ROOT / 'scripts'))
    import make_icon

    pictures = make_icon.write_wizard(BUILD / 'wizard')
    run(
        [
            iscc,
            f'/DAppVersion={version()}',
            f'/DWizardPictures={pictures}',
            f'/DSourceDir={DIST / APP_NAME}',
            f'/DOutputDir={DIST}',
            HERE / 'windows' / 'esquematizador.iss',
        ]
    )
    return DIST / WINDOWS_INSTALLER


def build_macos():
    app = DIST / f'{APP_NAME}.app'
    stage = BUILD / 'dmg'
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    run(['ditto', app, stage / app.name])
    (stage / 'Applications').symlink_to('/Applications')
    target = DIST / MACOS_INSTALLER
    target.unlink(missing_ok=True)
    command = [
        'hdiutil',
        'create',
        '-volname',
        'Esquematizador',
        '-srcfolder',
        stage,
        '-ov',
        '-format',
        'UDZO',
        target,
    ]
    retry(lambda: run(command), tries=4, wait=15)  # hdiutil often says "Resource busy" on build machines
    return target


def retry(action, tries=3, wait=10.0, sleep=None):
    """Run ``action``; a failed command is tried again a few times after a pause."""
    import time

    pause = sleep or time.sleep
    for attempt in range(1, tries + 1):
        try:
            return action()
        except subprocess.CalledProcessError:
            if attempt == tries:
                raise
            print(f'(tentando de novo em {wait:.0f} s)', flush=True)
            pause(wait)
    return None


def build_linux():
    appdir = BUILD / f'{APP_NAME}.AppDir'
    shutil.rmtree(appdir, ignore_errors=True)
    (appdir / 'usr').mkdir(parents=True)
    shutil.copytree(DIST / APP_NAME, appdir / 'usr' / 'bin')
    shutil.copy2(HERE / 'linux' / 'AppRun', appdir / 'AppRun')
    (appdir / 'AppRun').chmod(0o755)
    shutil.copy2(HERE / 'linux' / 'esquematizador.desktop', appdir / 'esquematizador.desktop')
    shutil.copy2(ROOT / 'receitas' / 'icon.png', appdir / 'esquematizador.png')
    tool = fetch_pinned(*APPIMAGETOOL, BUILD / 'tools' / 'appimagetool-x86_64.AppImage')
    runtime = fetch_pinned(*APPIMAGE_RUNTIME, BUILD / 'tools' / 'runtime-x86_64')
    target = DIST / LINUX_APPIMAGE
    target.unlink(missing_ok=True)
    env = dict(os.environ, ARCH='x86_64', APPIMAGE_EXTRACT_AND_RUN='1', VERSION=version())
    run([tool, '--no-appstream', '--runtime-file', runtime, appdir, target], env=env)
    return target


def write_checksums(files):
    lines = [f'{sha256(f)}  {Path(f).name}' for f in sorted(files, key=lambda p: Path(p).name)]
    (DIST / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    command = argv[1]
    DIST.mkdir(exist_ok=True)
    actions = {
        'app': build_app,
        'smoke': smoke,
        'bootloader-check': bootloader_check,
        'windows': build_windows,
        'macos': build_macos,
        'linux': build_linux,
    }
    if command == 'checksums':
        write_checksums(argv[2:])
    elif command in actions:
        actions[command]()
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
