"""Verify migration on a COPY of a backup, without importing application config."""
import argparse
import json
import sqlite3
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ui'))
from recipe_library import initialize

parser = argparse.ArgumentParser()
parser.add_argument('--source', required=True)
parser.add_argument('--destination', required=True)
parser.add_argument('--mealie-archive')
args = parser.parse_args()
destination = Path(args.destination)
if destination.exists():
    raise SystemExit('Destination already exists; choose a new file.')
destination.parent.mkdir(parents=True, exist_ok=True)
with sqlite3.connect(Path(args.source).resolve().as_uri() + '?mode=ro', uri=True) as source:
    with sqlite3.connect(destination) as conn:
        source.backup(conn)
        conn.row_factory = sqlite3.Row
        initialize(conn)
        initialize(conn)
        history = conn.execute("SELECT id,recipe_data FROM recipe_history WHERE status='success'").fetchall()
        saved = {r['history_id']: json.loads(r['recipe_data']) for r in conn.execute('SELECT * FROM saved_recipes')}
        report = {'integrity': conn.execute('PRAGMA integrity_check').fetchone()[0],
                  'successful_history': len(history), 'saved_recipes': len(saved),
                  'identical_recipe_json': sum(saved.get(r['id']) == json.loads(r['recipe_data']) for r in history)}
        if args.mealie_archive:
            with tarfile.open(args.mealie_archive) as archive:
                payload = archive.extractfile('mealie-data/mealie.db').read()
            with sqlite3.connect(':memory:') as mealie:
                mealie.deserialize(payload)
                recipes = mealie.execute('SELECT org_url,name FROM recipes').fetchall()
            by_url = {r.get('url'): r for r in saved.values()}
            report.update(mealie_recipes=len(recipes),
                          mealie_source_url_matches=sum(url in by_url for url, _ in recipes),
                          mealie_name_differences=sum(url in by_url and by_url[url].get('name') != name for url, name in recipes))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        assert report['integrity'] == 'ok'
        assert report['successful_history'] == report['saved_recipes'] == report['identical_recipe_json']
