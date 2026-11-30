"""Curated strict-schema models and explicit latency controls (Groq docs, 2026-11-25)."""

MODELS = {
    'openai/gpt-oss-120b': (
        'GPT-OSS 120B — recomendado',
        'Prioriza a qualidade da extração. É o modelo já usado pelo aplicativo.',
    ),
    'openai/gpt-oss-20b': (
        'GPT-OSS 20B — rápido',
        'Menor latência e custo; confira especialmente descrições ambíguas.',
    ),
    'qwen/qwen3.8-27b': (
        'Qwen 3.8 27B — alternativa',
        'Alternativa multilíngue com JSON Schema estrito; disponibilidade depende da conta.',
    ),
    'meta-models/muse-spark-open': (
        'Muse Spark Open — alternativa',
        'Modelo com JSON Schema estrito; disponibilidade depende da conta.',
    ),
}


EFFORTS = {'balanced': 'Equilibrado (recomendado)', 'fast': 'Rápido', 'careful': 'Cuidadoso'}


def effort(model, profile, second):
    if model not in MODELS:
        return None
    if profile == 'fast':
        return 'low'
    if profile == 'careful':
        return 'high' if second else 'medium'
    return 'medium' if second else 'low'
