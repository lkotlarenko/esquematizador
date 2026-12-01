"""Configurações: the Settings window and its pages.

* ``window``           – navigation, the window, saving (``SettingsMixin``)
* ``form``             – builders shared by the pages
* ``tabs_everyday``    – Rotina, Documentos, Aparência
* ``tabs_connections`` – Chaves, Google Drive, Atualizações
* ``tabs_ai``          – Inteligência artificial, Avançado
* ``tabs_about``       – Créditos
"""

from receitas.ui.settings.window import TAB_BUILDERS, TABS, SettingsMixin, SideNav

__all__ = ['TABS', 'TAB_BUILDERS', 'SettingsMixin', 'SideNav']
