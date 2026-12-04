"""Step 6: the everyday routine in four steps."""

from typing import Any


def build(wizard: Any) -> None:
    """Build this step into ``wizard.body``."""
    wizard.diagram(['Colar o e-mail', 'Buscar receitas', 'Conferir', 'Criar documentos'])
    wizard.step(1, 'Copie o e-mail com os links e clique em "Colar do e-mail".')
    wizard.step(2, 'Clique no botão grande, "Buscar receitas". As receitas vão aparecendo na lista.')
    wizard.step(3, 'Clique numa receita para conferir os ingredientes ao lado da descrição do vídeo.')
    wizard.step(4, 'Clique em "Conferi e aprovo" e, no final, em "Criar documentos".')
    wizard.text('O guia Como usar fica sempre no alto da janela.', 'Sub.TLabel')
