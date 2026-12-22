# PyInstaller spec — run through installer/build.py, which passes the version info.
#
# Always --onedir (a folder of files), never --onefile, and never UPX: self-extracting
# or packed executables are what antivirus heuristics flag.
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 (defined by PyInstaller)
sys.path.insert(0, str(ROOT))

NAME = 'Esquematizador'
ICON_ICO = ROOT / 'receitas' / 'Receitas.ico'
ICON_PNG = ROOT / 'receitas' / 'icon.png'
ICON_ICNS = ROOT / 'installer' / 'macos' / 'Esquematizador.icns'  # every size of a sharp (retina) screen
VERSION_FILE = os.environ.get('ESQ_VERSION_FILE')  # Windows file properties (generated)
VERSION = os.environ.get('ESQ_VERSION', '0.0.0')

datas = [
    (str(ICON_ICO), 'receitas'),
]
datas += collect_data_files('docx')  # python-docx default document template
# Only the Drive discovery document is needed (the app calls build('drive', 'v3')).
datas += collect_data_files('googleapiclient', includes=['discovery_cache/documents/drive.v3.json'])

a = Analysis(
    [str(ROOT / '__main__.py')],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=collect_submodules('receitas') + ['PIL._tkinter_finder'],
    excludes=['pytest', 'ruff', 'unittest.mock'],
    noarchive=False,
)
# The standard googleapiclient hook bundles every Google API description (~110 MB);
# the app only uses Drive v3, so keep just that one.
a.datas = [
    entry
    for entry in a.datas
    if 'discovery_cache/documents' not in entry[0].replace('\\', '/') or entry[0].endswith('drive.v3.json')
]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    console=False,
    upx=False,
    icon=str(ICON_ICO if sys.platform == 'win32' else ICON_PNG),
    version=VERSION_FILE if sys.platform == 'win32' else None,
    # DPI aware (sharp at 125 %/150 %), common controls v6, long paths: see the manifest file.
    manifest=str(ROOT / 'installer' / 'windows' / 'esquematizador.manifest') if sys.platform == 'win32' else None,
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name=NAME)

if sys.platform == 'darwin':
    app = BUNDLE(
        coll,
        name=f'{NAME}.app',
        icon=str(ICON_ICNS),
        bundle_identifier='io.github.lkotlarenko.esquematizador',
        version=VERSION,
        info_plist={
            'CFBundleDisplayName': 'Esquematizador de Receitas',
            'CFBundleShortVersionString': VERSION,
            'CFBundleVersion': VERSION,
            'NSHighResolutionCapable': True,
            'LSApplicationCategoryType': 'public.app-category.productivity',
            'NSHumanReadableCopyright': 'MIT License — Elly (lkotlarenko)',
        },
    )
