"""Automatic updates from the project's GitHub Releases.

Only the program files in the installation folder are replaced. Settings, keys
and history live in the user-data folder and are never touched.
"""

REPOSITORY = 'lkotlarenko/esquematizador'
LATEST_RELEASE_API = f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
RELEASES_PAGE = f'https://github.com/{REPOSITORY}/releases/latest'
ASSET_PREFIX = 'Esquematizador_de_Receitas_'
CHECKSUMS_ASSET = 'SHA256SUMS.txt'
PROGRAM_FILE = 'esquematizador.pyz'
