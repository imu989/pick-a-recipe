"""Copy existing /tmp/<video-id> artifacts to the shared persistent volume.

Run in the OLD container before adding the /tmp volume mount. Never removes
source files. Only direct, non-symlink video cache directories are considered.
"""
from pathlib import Path
import os
import shutil

source = Path('/tmp').resolve()
destination = Path('/app/data').resolve()
if os.path.samefile(source, destination):
    print('Analysis cache already persistent')
else:
    copied = 0
    for entry in source.iterdir():
        if entry.is_symlink() or not entry.is_dir():
            continue
        if not (entry / f'{entry.name}.mp4').is_file():
            continue
        target = destination / entry.name
        if target.resolve().parent != destination:
            raise RuntimeError('Cache target is outside the data directory')
        if any(path.is_symlink() for path in entry.rglob('*')):
            raise RuntimeError('Refusing a cache containing symlinks')
        shutil.copytree(entry, target, dirs_exist_ok=True)
        for path in entry.rglob('*'):
            if path.is_file():
                assert (target / path.relative_to(entry)).stat().st_size == path.stat().st_size
        copied += 1
    print('Verified persistent video caches:', copied)
