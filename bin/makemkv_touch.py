"""Small, private, expiring mailboxes shared by dashboard and desktop processes."""
import json
import os
from pathlib import Path
import tempfile
import time

ROOT = Path('/run/jellyplex')
AUTO = Path('/var/lib/jellyplex/automatic-paused')
IDLE = ('Waiting for disc', 'Waiting for next disc')
COPY = ('Scanning', 'Ripping', 'Recovering disc')

def write(name, data):
    with tempfile.NamedTemporaryFile(dir=ROOT, mode='w', delete=False) as out:
        json.dump([time.monotonic(), data], out)
    Path(out.name).replace(ROOT/name)

def read(name, ttl=15):
    try:
        stamp, value = json.loads((ROOT/name).read_text())
        if 0 <= time.monotonic()-stamp < ttl:
            return value
    except (OSError, TypeError, ValueError):
        pass

def take(name):
    path = ROOT/name
    if not path.is_file():
        return
    claimed = path.with_suffix('.taking-' + str(os.getpid()))
    try:
        path.rename(claimed)
        return read(claimed.name, 10)
    except OSError:
        pass
    finally:
        claimed.unlink(missing_ok=True)

def actions(row):
    if not row.get('revision') or not row.get('stage'):
        return []
    if row['stage'] in COPY:
        return ['cancel']
    if row['stage'] not in IDLE:
        return []
    if row.get('media') != 4:
        return ['eject'] if row.get('media') == 1 else []
    return ['retry' if row.get('error') else 'start', 'eject']

def command(dev, state):
    msg = take('control-'+Path(dev).name)
    if isinstance(msg, dict) and msg.get('revision') == state.get('revision') and msg.get('action') in actions(state):
        return msg['action']
