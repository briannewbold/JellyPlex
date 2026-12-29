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

def _read_switch(path):
    try:
        value = path.read_text().strip()
    except FileNotFoundError:
        return 'disabled'
    if value not in RERIP_MODES:
        raise ValueError('Invalid switch setting')
    return value

def _save_switch(path, value):
    if value not in RERIP_MODES:
        raise ValueError('Invalid switch setting')
    with NamedTemporaryFile('w', dir=path.parent, delete=False) as tmp:
        tmp.write(value + '\n')
    Path(tmp.name).replace(path)

def read_rerip():
    return _read_switch(RERIP)

def save_rerip(value):
    _save_switch(RERIP, value)

def read_recovery():
    return _read_switch(PATH.with_name('recovery-mode'))

def save_recovery(value):
    _save_switch(PATH.with_name('recovery-mode'), value)

# A unique request per failure lets local and remote answers race safely.
import fcntl
import json
import re
import secrets
import time
from contextlib import contextmanager

RESCUE_SECONDS = 45

@contextmanager
def rescue_request(drive, name):
    token = secrets.token_hex(16)
    path = PATH.with_name('rescue-' + token)
    deadline = time.monotonic() + RESCUE_SECONDS
    with path.open('x+') as stream:
        try:
            print(json.dumps(dict(token=token, drive=drive, name=name,
                                  deadline=deadline)), file=stream, flush=True)
            yield token, deadline
        finally:
            path.unlink(missing_ok=True)

def rescue_state(token, answer=None):
    if not isinstance(token, str) or not re.fullmatch('[0-9a-f]{32}', token):
        return None
    try:
        with PATH.with_name('rescue-' + token).open('r+') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            request = json.loads(stream.readline())
            choice = stream.readline().strip()
            remaining = request.pop('deadline') - time.monotonic()
            if answer is not None:
                if choice or remaining <= 0 or answer not in ('yes','no'):
                    return None
                stream.seek(0, 2)
                print(answer, file=stream, flush=True)
                choice = answer
            return dict(request, remaining=remaining, choice=choice)
    except (FileNotFoundError, ValueError, KeyError):
        return None

def pending_rescues():
    return [item for path in PATH.parent.glob('rescue-*')
            if (item := rescue_state(path.name[7:])) and
            not item['choice'] and 0 < item['remaining'] <= RESCUE_SECONDS]
