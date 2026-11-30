"""Curated Groq models that support strict structured answers, and reasoning effort per profile."""

MODELS = {
    'openai/gpt-oss-120b': (
        'GPT-OSS 120B (recomendado)',
        'O mais caprichoso: acerta mais nas descrições difíceis.',
    ),
    'qwen/qwen3.8-27b': (
        'Qwen 3.8 27B (recomendado para a segunda leitura)',
        'Lê bem português e confere a primeira leitura com outro olhar. '
        'Se um dia sair do ar, o programa usa o GPT-OSS 20B sozinho.',
    ),
    'openai/gpt-oss-20b': (
        'GPT-OSS 20B (alternativa rápida)',
        'Mais rápido e econômico. Vale conferir com mais atenção as descrições confusas.',
    ),
    'meta-models/muse-spark-open': (
        'Muse Spark Open (alternativa)',
        'Outra opção. Pode não estar disponível em todas as contas.',
    ),
}


EFFORTS = {'balanced': 'Equilibrado (recomendado)', 'fast': 'Mais rápido', 'careful': 'Mais cuidadoso'}


DEFAULT_PRIMARY = 'openai/gpt-oss-120b'


DEFAULT_SECOND = 'qwen/qwen3.8-27b'


OLD_DEFAULT_SECOND = 'openai/gpt-oss-20b'


# Groq lists Qwen as "Preview" (it can be removed at short notice): the second reading then
# falls back to this model by itself, so documents keep coming.
SECOND_FALLBACK = {'qwen/qwen3.8-27b': 'openai/gpt-oss-20b'}


def family(model):
    if model.startswith('openai/gpt-oss'):
        return 'gpt-oss'
    if model.startswith('qwen/'):
        return 'qwen'
    return 'other'


# Qwen thinks less for the same profile: it only checks a list that already exists.
_QWEN_EFFORT = {'fast': 'none', 'balanced': 'low', 'careful': 'medium'}


def request_options(model, profile, second):
    """Extra request fields per model family (Groq accepts different ones for each)."""
    kind = family(model)
    if kind == 'qwen':
        # JSON answers need the reasoning hidden ("raw" would be rejected with JSON mode).
        return {'reasoning_effort': _QWEN_EFFORT.get(profile, 'low'), 'reasoning_format': 'hidden'}
    reasoning = effort(model, profile, second)
    if kind == 'gpt-oss':
        return {'reasoning_effort': reasoning, 'include_reasoning': False}
    return {'reasoning_effort': reasoning} if reasoning else {}


def effort(model, profile, second):
    if model not in MODELS:
        return None
    if profile == 'fast':
        return 'low'
    if profile == 'careful':
        return 'high' if second else 'medium'
    return 'medium' if second else 'low'
