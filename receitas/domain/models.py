"""Curated Groq models that support strict structured answers, and reasoning effort per profile."""

from __future__ import annotations

from typing import Any

MODELS = {
    'openai/gpt-oss-120b': (
        'GPT-OSS 120B (recomendado)',
        'O mais caprichoso: acerta mais nas descrições difíceis.',
    ),
    'openai/gpt-oss-20b': (
        'GPT-OSS 20B (recomendado para a segunda leitura)',
        'Rápido e cuidadoso com descrições escritas. A fala dos vídeos é conferida pelo Qwen.',
    ),
    'qwen/qwen3.8-27b': (
        'Qwen 3.8 27B (mais lento no plano gratuito)',
        'Confere bem a fala dos vídeos, mas no plano gratuito da Groq responde poucas vezes por minuto.',
    ),
    'meta-models/muse-spark-open': (
        'Muse Spark Open (alternativa)',
        'Outra opção. Pode não estar disponível em todas as contas.',
    ),
}


EFFORTS = {'balanced': 'Equilibrado (recomendado)', 'fast': 'Mais rápido', 'careful': 'Mais cuidadoso'}


# Written descriptions: GPT-OSS 20B is as accurate as Qwen on real recipes and about five times
# faster on Groq's free plan (Qwen is capped at 1,000 output tokens per minute there).
DEFAULT_SECOND = 'openai/gpt-oss-20b'


# Speech (captions + transcription): Qwen recovers more of what was said; these are rare.
SPEECH_SECOND = 'qwen/qwen3.8-27b'


OLD_DEFAULT_SECOND = 'openai/gpt-oss-20b'  # the 3.x default (moved to Qwen by config v4)


QWEN_DEFAULT_SECOND = 'qwen/qwen3.8-27b'  # the 3.4 default (moved back to 20B by config v5)


# Groq lists Qwen as "Preview" (it can be removed at short notice): the second reading then
# falls back to this model by itself, so documents keep coming.
SECOND_FALLBACK = {'qwen/qwen3.8-27b': 'openai/gpt-oss-20b'}


# When a model has used up its daily allowance (Groq's free plan: 200,000 tokens a day per model),
# the reading goes to another model at once instead of waiting until tomorrow.
DAILY_FALLBACK = {
    'openai/gpt-oss-20b': 'openai/gpt-oss-120b',
    'openai/gpt-oss-120b': 'openai/gpt-oss-20b',
    'qwen/qwen3.8-27b': 'openai/gpt-oss-20b',
    'meta-models/muse-spark-open': 'openai/gpt-oss-20b',
}


def family(model: str) -> str:
    """The model family (gpt-oss, qwen…) that decides which request options apply."""
    if model.startswith('openai/gpt-oss'):
        return 'gpt-oss'
    if model.startswith('qwen/'):
        return 'qwen'
    return 'other'


# Qwen with thinking off: on the free plan every thinking token counts against its small
# per-minute output allowance, and checking an existing list doesn't need it.
_QWEN_EFFORT = {'fast': 'none', 'balanced': 'none', 'careful': 'low'}


def request_options(model: str, profile: str, second: bool) -> dict[Any, Any]:
    """Extra request fields per model family (Groq accepts different ones for each)."""
    kind = family(model)
    if kind == 'qwen':
        # JSON answers need the reasoning hidden ("raw" would be rejected with JSON mode).
        return {'reasoning_effort': _QWEN_EFFORT.get(profile, 'low'), 'reasoning_format': 'hidden'}
    reasoning = effort(model, profile, second)
    if kind == 'gpt-oss':
        return {'reasoning_effort': reasoning, 'include_reasoning': False}
    return {'reasoning_effort': reasoning} if reasoning else {}


def effort(model: str, profile: str, second: bool) -> str | None:
    """The reasoning effort to ask for (by speed profile), or None when the model has none."""
    if model not in MODELS:
        return None
    if profile == 'fast':
        return 'low'
    if profile == 'careful':
        return 'high' if second else 'medium'
    return 'medium' if second else 'low'
