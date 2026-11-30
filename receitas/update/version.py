"""Version numbers like 3.1.0 (an optional leading "v" is ignored)."""

import re

_VERSION = re.compile(r'^v?(\d+)\.(\d+)(?:\.(\d+))?$')


def parse(text):
    match = _VERSION.match(str(text).strip())
    if not match:
        raise ValueError(f'not a version: {text!r}')
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch or 0)


def is_newer(candidate, current):
    """True when ``candidate`` is a strictly newer version than ``current``."""
    try:
        return parse(candidate) > parse(current)
    except ValueError:
        return False
