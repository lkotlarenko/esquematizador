"""Step 1: what the guide will do, and that nothing is saved before the end."""


def build(wizard):
    """Build this step into ``wizard.body``."""
    wizard.text('Que bom ter você aqui ♡', 'Section.TLabel')
    wizard.text(
        'Vamos deixar tudo pronto juntos, em poucos minutos. Você vai precisar de uma conta Google '
        '(a do Gmail serve), de uma conta na Groq e de uma pasta para guardar os documentos.'
    )
    wizard.diagram(['Seu nome', 'As duas chaves', 'Sua pasta'])
    wizard.text(
        'Pode voltar a qualquer passo. Nada é salvo antes do final, e nenhuma receita sua é apagada. '
        'Se quiser rever este guia depois, ele fica em Como usar.',
        'Sub.TLabel',
    )
