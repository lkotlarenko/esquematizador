"""Modelos de documento: the template editor window and the app methods around it.

* ``editor``  – ``TemplateEditor`` (the window object)
* ``layout``  – building and arranging the window
* ``state``   – the open template, edits, undo/redo, saving, preview
* ``actions`` – use, duplicate, rename, delete, share, starters, Ver no Word, close
* ``mixin``   – ``TemplatesMixin`` (mixed into ``App``)
"""

from receitas.ui.templates.editor import TemplateEditor
from receitas.ui.templates.mixin import TemplatesMixin
from receitas.ui.templates.state import section_title

__all__ = ['TemplateEditor', 'TemplatesMixin', 'section_title']
