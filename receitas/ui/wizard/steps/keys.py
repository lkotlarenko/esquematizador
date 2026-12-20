"""Steps 3 and 4: the free YouTube and Groq access codes, each pasted and checked on its own page."""

from typing import Any

from receitas.config.store import KEY_NAMES


def build(wizard: Any, index: Any) -> None:
    """Build this step into ``wizard.body``."""
    wizard.key_page(KEY_NAMES[index - 2])
