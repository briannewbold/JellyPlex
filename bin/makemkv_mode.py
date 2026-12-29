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

RERIP = PATH.with_name('rerip-mode')
RERIP_MODES = ('disabled','enabled')

def read_rerip():
    try:
        value = RERIP.read_text().strip()
    except FileNotFoundError:
        return 'disabled'
    if value not in RERIP_MODES:
        raise ValueError('Invalid re-rip mode')
    return value

def save_rerip(value):
    if value not in RERIP_MODES:
        raise ValueError('Invalid re-rip mode')
    with NamedTemporaryFile('w', dir=RERIP.parent, delete=False) as tmp:
        tmp.write(value + '\n')
    Path(tmp.name).replace(RERIP)
