"""Steps 3 and 4: the YouTube and Groq keys, each pasted and tested on its own page."""

from typing import Any

from receitas.config.store import KEY_NAMES


def build(wizard: Any, index: Any) -> None:
    """Build this step into ``wizard.body``."""
    wizard.key_page(KEY_NAMES[index - 2])
    wizard.key_buttons[index] = wizard.testbtn
    wizard.testbtn.configure(state='disabled' if wizard.pending else 'normal')
