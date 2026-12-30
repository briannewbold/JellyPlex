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
def rescue_request(drive, name, resume=False):
    token = secrets.token_hex(16)
    path = PATH.with_name('rescue-' + token)
    deadline = time.monotonic() + (30 if resume else RESCUE_SECONDS)
    with path.open('x+') as stream:
        try:
            print(json.dumps(dict(token=token, drive=drive, name=name,
                                  deadline=deadline, resume=resume)), file=stream, flush=True)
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
                negative = 'fresh' if request.get('resume') else 'no'
                if choice or remaining <= 0 or answer not in ('yes', negative):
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

# Only show assigned IPv4 addresses covered by the dashboard's network rules.
def dashboard_urls(networks=None):
    import ipaddress
    import subprocess
    urls = ['https://localhost:8443/']
    try:
        if networks is None:
            lan = json.loads(Path('/etc/jellyplex/settings.json').read_text()).get('lan')
            networks = [ipaddress.ip_network(lan)] if lan else []
        if not any(not net.is_loopback for net in networks):
            return urls
        rows = subprocess.check_output(['/usr/bin/ip','-j','-4','addr','show','up'],
                                      timeout=2,stderr=subprocess.DEVNULL)
        for interface in json.loads(rows):
            for address in interface.get('addr_info',[]):
                ip = ipaddress.IPv4Address(address['local'])
                if not ip.is_loopback and any(ip in net for net in networks):
                    urls.append(f'https://{ip}:8443/')
    except (OSError,ValueError,KeyError,subprocess.SubprocessError):
        pass
    return list(dict.fromkeys(urls))

# Private state is visible to both the user worker and ProtectHome dashboard.
import os
import shutil

def recovery_root():
    return PATH.with_name('recoveries')

@contextmanager
def locked_recovery(key, create=False):
    """Only accept opaque cache IDs. Recheck identity after taking the lock."""
    if not isinstance(key, str) or not re.fullmatch(r'[1-9][0-9]{0,14}-[0-9a-f]{32}', key):
        yield None
        return
    folder = recovery_root() / key
    if create:
        folder.mkdir(mode=0o700, parents=True)
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except (FileNotFoundError, NotADirectoryError):
        yield None
        return
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            ready = os.path.samestat(os.fstat(fd), folder.lstat())
        except (BlockingIOError, FileNotFoundError):
            ready = False
        yield folder if ready else None
    finally:
        os.close(fd)

def saved_recoveries():
    rows = []
    for entry in recovery_root().glob('*'):
        with locked_recovery(entry.name) as folder:
            if folder:
                files = [p.lstat() for p in folder.iterdir()]
                rows.append(dict(id=entry.name, size=int(entry.name.split('-')[0]),
                                 allocated=sum(st.st_blocks * 512 for st in files),
                                 updated=int(max((st.st_mtime for st in files), default=folder.stat().st_mtime))))
    return sorted(rows, key=lambda row: row['updated'], reverse=True)

def delete_recovery(key):
    with locked_recovery(key) as folder:
        if not folder:
            return False
        shutil.rmtree(folder)
        return True
