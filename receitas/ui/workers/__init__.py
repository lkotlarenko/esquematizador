"""Background jobs (fetch, create documents, upload, update) and their bridge to the window.

Workers never touch Tk: they put events on a queue that ``poll`` reads every 80 ms.
Each finished recipe is saved to the day's history immediately.

* ``batch``     – start / save each finished recipe / pause / notices
* ``search``    – "Buscar receitas" (the reading itself is ``services/pipeline.py``)
* ``documents`` – create and update Word documents
* ``uploads``   – Google Drive
* ``events``    – the event pump that turns worker events into card updates
"""

from receitas.ui.workers.batch import STAGE_TITLES, BatchMixin
from receitas.ui.workers.documents import DocumentsMixin
from receitas.ui.workers.events import EventsMixin
from receitas.ui.workers.search import SearchMixin
from receitas.ui.workers.uploads import UploadsMixin


class WorkersMixin(BatchMixin, SearchMixin, DocumentsMixin, UploadsMixin, EventsMixin):
    """All background work of the main window; mixed into ``App``."""


__all__ = ['STAGE_TITLES', 'WorkersMixin']
