"""Release helpers used by the GitHub Actions release workflow.

python scripts/release.py check v3.1.0   # tag matches receitas/__init__.py and CHANGELOG has the entry
python scripts/release.py notes 3.1.0    # print the Portuguese notes for that version
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / 'CHANGELOG.md'


def current_version():
    text = (ROOT / 'receitas' / '__init__.py').read_text(encoding='utf-8')
    return re.search(r"__version__\s*=\s*'([^']+)'", text).group(1)


def notes_for(version, changelog=None):
    """The changelog section for ``version`` (without its heading), or None."""
    text = (changelog or CHANGELOG).read_text(encoding='utf-8')
    # A section ends at the next version or at the link list at the bottom ("[3.0.0]: https://…").
    pattern = re.compile(
        rf'^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)', re.M | re.S
    )
    match = pattern.search(text)
    return match.group(1).strip() if match else None


def check(tag):
    version = tag.removeprefix('v')
    problems = []
    if version != current_version():
        problems.append(f'tag {tag} does not match receitas/__init__.py ({current_version()})')
    if not notes_for(version):
        problems.append(f'CHANGELOG.md has no "## [{version}]" section')
    for problem in problems:
        print(f'::error::{problem}')
    return 0 if not problems else 1


def main(argv):
    if len(argv) != 3 or argv[1] not in ('check', 'notes'):
        print(__doc__)
        return 2
    if argv[1] == 'check':
        return check(argv[2])
    notes = notes_for(argv[2].removeprefix('v'))
    if not notes:
        print(f'no notes for {argv[2]}', file=sys.stderr)
        return 1
    print(notes)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
