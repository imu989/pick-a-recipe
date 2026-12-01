"""Consistent online SQLite backup; never prints configuration or recipe contents."""
import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--source', default='data/pick-a-recipe.db')
parser.add_argument('--destination', default='backups')
args = parser.parse_args()
destination = Path(args.destination) / datetime.now().strftime('%Y%m%d-%H%M%S')
destination.mkdir(parents=True, exist_ok=True)
with sqlite3.connect(Path(args.source).resolve().as_uri() + '?mode=ro', uri=True) as source:
    with sqlite3.connect(destination / 'pick-a-recipe.db') as backup:
        source.backup(backup)
        assert backup.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    for table in ('users', 'recipe_jobs', 'recipe_history', 'pending_uploads'):
        print(table, source.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0])
    print('history status / rows / JSON present:', source.execute(
        'SELECT status, COUNT(*), SUM(recipe_data IS NOT NULL) FROM recipe_history GROUP BY status'
    ).fetchall())
print('Verified backup:', destination / 'pick-a-recipe.db')
