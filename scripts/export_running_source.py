"""Export container source without runtime data, credentials or active deploy jobs.

Copy into the running container and run with --root /app --output /tmp/....tar.
Only paths and file hashes are reported; credential values never leave here.
"""
import argparse
import fnmatch
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import tarfile

parser = argparse.ArgumentParser()
parser.add_argument('--root', default='/app')
parser.add_argument('--output', required=True)
parser.add_argument('--image-id', required=True)
args = parser.parse_args()
root = Path(args.root).resolve()
excluded_directories = {'data', 'backups', '.git', '__pycache__', 'node_modules', '.venv',
                        'venv', 'model-cache', '.cache', 'tmp', 'logs'}
excluded_names = ['*.db', '*.db-*', '*.sqlite*', '*.log', '*.pyc', '*.pyo', '*.pem', '*.key',
                  '*.p12', '*.pfx', '*.jks', '*.keystore', '*.tar', '*.tar.gz', '*.zip',
                  '*cookies*', '*secret_key*', 'key.properties', 'local.properties', 'stack.env*']

secrets = set()
database = root / 'data/pick-a-recipe.db'
if database.exists():
    with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as conn:
        for name, value in conn.execute('SELECT key,value FROM config'):
            if re.search(r'(api_key|secret|password|token|private_key)$', name, re.I) and len(value or '') >= 8:
                secrets.add(value.encode())
            if name == 'ai_providers':
                for provider in json.loads(value or '[]'):
                    value = provider.get('api_key') or ''
                    if len(value) >= 8:
                        secrets.add(value.encode())
        for (value,) in conn.execute('SELECT password_hash FROM users WHERE password_hash IS NOT NULL'):
            if value:
                secrets.add(value.encode())
for path in (root / 'ui/.flask_secret_key', root / 'data/.flask_secret_key'):
    if path.exists():
        value = path.read_bytes().strip()
        if len(value) >= 8:
            secrets.add(value)

files = []
excluded = []
blocked = []
for path in sorted(root.rglob('*')):
    relative = path.relative_to(root)
    if any(part in excluded_directories for part in relative.parts):
        continue
    if path.is_symlink() or not path.is_file():
        continue
    name = path.name.lower()
    if ((name.startswith('.env') and not name.endswith('.example')) or
            any(fnmatch.fnmatch(name, pattern) for pattern in excluded_names)):
        excluded.append(str(relative))
        continue
    content = path.read_bytes()
    if any(value in content for value in secrets):
        blocked.append(str(relative))
        continue
    files.append((path, relative, content))
if blocked:
    raise SystemExit('Export blocked: configured credentials found in files: ' + ', '.join(blocked))

manifest = {'image_id': args.image_id, 'source': 'running pick-a-recipe:/app',
            'excluded_runtime_names': excluded,
            'files': [{'path': str(relative).replace('\\', '/'), 'sha256': hashlib.sha256(content).hexdigest(),
                       'bytes': len(content)} for _, relative, content in files]}
with tarfile.open(args.output, 'w') as archive:
    for path, relative, _ in files:
        archive.add(path, arcname=str(relative), recursive=False)
    payload = json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8')
    info = tarfile.TarInfo('CONTAINER-SOURCE-MANIFEST.json')
    info.size = len(payload)
    archive.addfile(info, io.BytesIO(payload))
print(json.dumps({'exported_files': len(files), 'excluded_files': len(excluded), 'configured_secret_matches': 0}))
