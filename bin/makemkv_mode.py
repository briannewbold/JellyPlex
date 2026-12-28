"""Persistent title selection shared by the dashboard and all optical drives."""
from pathlib import Path
from tempfile import NamedTemporaryFile

PATH = Path('/var/lib/jellyplex/rip-mode')
MODES = ('movies', 'episodes')

def read():
    try:
        mode = PATH.read_text().strip()
    except FileNotFoundError:
        return 'movies'
    if mode not in MODES:
        raise ValueError('Invalid rip mode')
    return mode

def save(mode):
    if mode not in MODES:
        raise ValueError('Invalid rip mode')
    with NamedTemporaryFile('w', dir=PATH.parent, delete=False) as tmp:
        tmp.write(mode + '\n')
    Path(tmp.name).replace(PATH)
