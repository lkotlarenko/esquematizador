"""Follow the operating system's light/dark preference (no extra libraries)."""

import os
import subprocess
import sys


def _windows_prefers_dark():
    import winreg

    key = r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
        value, _ = winreg.QueryValueEx(handle, 'AppsUseLightTheme')
    return value == 0


def _run(args):
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    result = subprocess.run(
        args, capture_output=True, text=True, timeout=1.5, creationflags=flags, check=False
    )
    return result.stdout.strip().lower()


def _mac_prefers_dark():
    return _run(['defaults', 'read', '-g', 'AppleInterfaceStyle']) == 'dark'


def _linux_prefers_dark():
    if ':dark' in os.environ.get('GTK_THEME', '').lower():
        return True
    scheme = _run(['gsettings', 'get', 'org.gnome.desktop.interface', 'color-scheme'])
    if 'dark' in scheme:
        return True
    return 'dark' in _run(['gsettings', 'get', 'org.gnome.desktop.interface', 'gtk-theme'])


def system_prefers_dark(platform=None):
    """True when the computer is set to dark mode. Any doubt means light."""
    platform = platform or sys.platform
    try:
        if platform.startswith('win'):
            return _windows_prefers_dark()
        if platform == 'darwin':
            return _mac_prefers_dark()
        return _linux_prefers_dark()
    except (OSError, ImportError, subprocess.SubprocessError, ValueError):
        return False


def resolve_dark(theme_setting, platform=None):
    """'auto' follows the computer; 'dark'/'light' are explicit choices."""
    if theme_setting == 'dark':
        return True
    if theme_setting == 'light':
        return False
    return system_prefers_dark(platform)
