"""Measure a real extraction using a DB COPY; never upload or change user recipes.

Run inside a disposable container with a consistent SQLite backup and the
existing cookies mounted if needed. This uses the configured external AI APIs.
"""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

parser = argparse.ArgumentParser()
parser.add_argument('--database', required=True, help='Consistent SQLite backup')
parser.add_argument('--local-only', action='store_true', help='Refuse non-local AI endpoints')
args = parser.parse_args()

with tempfile.TemporaryDirectory(prefix='recipe-benchmark-') as directory:
    # The source must be a backup, not a live WAL database.
    with sqlite3.connect(Path(args.database).resolve().as_uri() + '?mode=ro&immutable=1', uri=True) as source:
        row = source.execute('''SELECT url FROM recipe_jobs WHERE timings_json IS NOT NULL
                                ORDER BY created_at DESC LIMIT 1''').fetchone()
        if row is None:
            raise SystemExit('No previously measured recipe found')
        with sqlite3.connect(Path(directory) / 'pick-a-recipe.db') as destination:
            source.backup(destination)
    os.environ['DATA_DIR'] = directory
    os.environ['PICK_A_RECIPE_STANDALONE'] = 'true'
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pipeline import run_extraction_pipeline, PreviewWaiter
    from processing_metrics import current_metrics
    if args.local_only:
        from ai_providers import selected_provider, transcription_provider
        from config import config
        from urllib.parse import urlsplit
        providers = [selected_provider()]
        if config.TRANSCRIPTION_MODE == 'provider':
            providers.append(transcription_provider())
        for provider in providers:
            if provider and (provider.api_type != 'openai-compatible' or
                    urlsplit(provider.base_url).hostname not in ('host.docker.internal', 'localhost', '127.0.0.1', '::1')):
                raise SystemExit('Local-only benchmark refused a non-local AI endpoint')

    class Reporter:
        def is_cancelled(self):
            return False

        def update(self, stage, message, percent, video_title=None):
            # Only stable labels and elapsed seconds; no URLs, titles, or inputs.
            print(json.dumps({'stage': stage, 'elapsed_seconds': round(time.perf_counter() - started, 2)}), flush=True)

    metrics = {}
    token = current_metrics.set(metrics)
    started = time.perf_counter()
    try:
        result = run_extraction_pipeline(row[0], Reporter(),
            preview=PreviewWaiter('benchmark', 'Pick-a-Recipe', lambda _: None,
                                  lambda **_: 'benchmark-only', lambda: False),
            skip_upload=True)
    finally:
        current_metrics.reset(token)
    print('BENCHMARK_RESULT=' + json.dumps({
        'wall_seconds': round(time.perf_counter() - started, 3),
        'has_error': bool(result.error), 'has_recipe': bool(result.recipe_data),
        'needs_review': result.awaiting_approval, 'metrics': metrics,
    }), flush=True)
