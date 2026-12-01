"""Automatic updates from the project's GitHub Releases.

The native installer (Windows), the .app (macOS) or the AppImage (Linux) is replaced. Settings, keys
and history live in the user-data folder and are never touched.
"""

REPOSITORY = 'lkotlarenko/esquematizador'
LATEST_RELEASE_API = f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
RELEASES_PAGE = f'https://github.com/{REPOSITORY}/releases/latest'
CHECKSUMS_ASSET = 'SHA256SUMS.txt'


def user_agent() -> str:
    """How the app introduces itself to GitHub when it checks for and downloads updates."""
    from receitas import __version__

    return f'Esquematizador/{__version__} (+https://github.com/{REPOSITORY})'
