"""Short texts shown in several places, kept in one spot so they always say the same thing."""


def on_site(label: str) -> str:
    """Text exactly as another website or the computer itself shows it (a button, a page, a folder).

    Kept word for word, even in English, so she can find it there; the plain-language test lets
    these through and checks everything around them."""
    return label


AI_TITLE = 'O que a inteligência artificial faz (e o que não faz)'


AI_NOTICE = (
    'O Esquematizador nunca inventa nem escreve receitas: isso não é o que ele faz. '
    'A inteligência artificial só lê os vídeos e links que você colou e organiza a lista de ingredientes '
    'exatamente como está neles. Quando algo não aparece no vídeo, o programa avisa em vez de completar.'
)

CREDIT = 'Criado com 💜 pela Elly'
