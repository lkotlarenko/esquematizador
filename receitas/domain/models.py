"""Curated Groq models that support strict structured answers, and reasoning effort per profile."""

MODELS = {
    'openai/gpt-oss-120b': (
        'GPT-OSS 120B (recomendado)',
        'O mais caprichoso: acerta mais nas descrições difíceis.',
    ),
    'openai/gpt-oss-20b': (
        'GPT-OSS 20B (rápido)',
        'Mais rápido e econômico. Vale conferir com mais atenção as descrições confusas.',
    ),
    'qwen/qwen3.8-27b': (
        'Qwen 3.8 27B (alternativa)',
        'Outra opção boa com textos em vários idiomas. Pode não estar disponível em todas as contas.',
    ),
    'meta-models/muse-spark-open': (
        'Muse Spark Open (alternativa)',
        'Outra opção. Pode não estar disponível em todas as contas.',
    ),
}


EFFORTS = {'balanced': 'Equilibrado (recomendado)', 'fast': 'Mais rápido', 'careful': 'Mais cuidadoso'}


def effort(model, profile, second):
    if model not in MODELS:
        return None
    if profile == 'fast':
        return 'low'
    if profile == 'careful':
        return 'high' if second else 'medium'
    return 'medium' if second else 'low'
