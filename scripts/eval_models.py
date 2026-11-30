"""Compare second-reading models on made-up recipes with known answers (uses your Groq quota).

    GROQ_API_KEY=... python scripts/eval_models.py
    GROQ_API_KEY=... python scripts/eval_models.py --models qwen/qwen3.8-27b openai/gpt-oss-20b

For each model it reports recall (gold ingredients found), precision (found items that are
gold), invented items (not in the description at all) and time per recipe. Not run in CI.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from receitas.config.defaults import DEFAULTS  # noqa: E402
from receitas.services.groq import extract  # noqa: E402

FIXTURES = Path(__file__).resolve().parent.parent / 'tests' / 'fixtures' / 'eval_recipes.json'


def score(found, gold, description):
    found_set = {x.strip().lower() for x in found if x.strip()}
    gold_set = {x.strip().lower() for x in gold}
    text = description.lower()
    hits = len(found_set & gold_set)
    invented = sum(1 for x in found_set if x not in text)
    return hits, len(found_set), len(gold_set), invented


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--models', nargs='+', default=['qwen/qwen3.8-27b', 'openai/gpt-oss-20b'])
    args = parser.parse_args()
    key = os.environ.get('GROQ_API_KEY')
    if not key:
        raise SystemExit('Set GROQ_API_KEY first.')
    recipes = json.loads(FIXTURES.read_text(encoding='utf-8'))
    for model in args.models:
        settings = dict(DEFAULTS, cleanup_model=model, cleanup_pass=True, shuffle_ingredients=False)
        totals = [0, 0, 0, 0]
        seconds = 0.0
        for r in recipes:
            recipe = {
                'id': 'abcdefghijk',
                'name': r['name'],
                'video_title': r['name'],
                'description': r['description'],
            }
            start = time.monotonic()
            out = extract(recipe, settings, key)
            seconds += time.monotonic() - start
            found = out['ingredients'].splitlines()
            for i, value in enumerate(score(found, r['gold'], r['description'])):
                totals[i] += value
            time.sleep(2.5)  # stay under the free-tier requests per minute
        hits, found, gold, invented = totals
        print(
            f'{model}: recall {hits}/{gold} ({hits / max(gold, 1):.0%}), '
            f'precision {hits}/{found} ({hits / max(found, 1):.0%}), invented {invented}, '
            f'{seconds / len(recipes):.1f}s per recipe'
        )


if __name__ == '__main__':
    main()
