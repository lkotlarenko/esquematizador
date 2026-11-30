"""Build the distributable zipapp and the Windows-friendly ZIP.

Usage (from the repository root):  python scripts/build.py
Outputs: dist/esquematizador.pyz and dist/Esquematizador_de_Receitas_<version>.zip
"""

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / 'dist'
PACKAGE = 'receitas'
LAUNCHERS = [
    'Abrir.bat',
    'Instalar.bat',
    'Criar atalho.bat',
    'Diagnostico.bat',
    'run.sh',
    'Receitas.ico',
    'requirements.txt',
    'requirements-transcricao.txt',
    'README.md',
]


def version():
    text = (ROOT / PACKAGE / '__init__.py').read_text(encoding='utf-8')
    return re.search(r"__version__\s*=\s*'([^']+)'", text).group(1)


def build_pyz(target):
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.write(ROOT / '__main__.py', '__main__.py')
        for path in sorted((ROOT / PACKAGE).rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                zf.write(path, path.relative_to(ROOT).as_posix())


def main():
    DIST.mkdir(exist_ok=True)
    pyz = DIST / 'esquematizador.pyz'
    build_pyz(pyz)
    bundle = DIST / f'Esquematizador_de_Receitas_{version()}.zip'
    with zipfile.ZipFile(bundle, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.write(pyz, pyz.name)
        for name in LAUNCHERS:
            zf.write(ROOT / name, name)
    print(f'Built {pyz.relative_to(ROOT)} and {bundle.relative_to(ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
