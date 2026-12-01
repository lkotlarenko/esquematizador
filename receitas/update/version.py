"""Version numbers like 3.1.0 (an optional leading "v" is ignored)."""

import re

_VERSION = re.compile(r'^v?(\d+)\.(\d+)(?:\.(\d+))?$')


def parse(text: str) -> tuple[int, int, int]:
    """A version string such as "3.9.0" (or "v3.9.0") as numbers; raises ValueError otherwise."""
    match = _VERSION.match(str(text).strip())
    if not match:
        raise ValueError(f'not a version: {text!r}')
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch or 0)


def is_newer(candidate: str, current: str) -> bool:
    """True when ``candidate`` is a strictly newer version than ``current``."""
    try:
        return parse(candidate) > parse(current)
    except ValueError:
        return False
