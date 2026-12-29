"""Validate installation settings before making system changes."""
import getpass
import hashlib
import secrets
import warnings
from urllib.parse import urlsplit
import ipaddress
import json
import os
from pathlib import Path
import re
import sys

def dashboard_hash():
    warnings.simplefilter('error', getpass.GetPassWarning)
    password = getpass.getpass('New dashboard password (12+ characters, unique to JellyPlex): ')
    if not 12 <= len(password) <= 256 or not password.strip() or '\0' in password:
        raise ValueError('Use 12–256 characters for your dashboard password.')
    if password != getpass.getpass('Confirm dashboard password: '):
        raise ValueError('Passwords do not match.')
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=65536, r=8, p=1, maxmem=128<<20)
    return salt.hex() + ':' + digest.hex()

def settings(path, smb, lan, terminal, power, plex='yes', jellyfin='yes', plex_url='', jellyfin_url=''):
    servers = []
    links = {}
    for name, local, url in [('plex', plex, plex_url), ('jellyfin', jellyfin, jellyfin_url)]:
        if local == 'yes':
            if url:
                raise ValueError('Choose either a local server or an external URL.')
            servers.append(name)
        elif url:
            parts = urlsplit(url)
            if (parts.scheme not in ('http', 'https') or not parts.hostname or
                    parts.username is not None or parts.query or parts.fragment or
                    parts.port == 0 or '__' in url or re.search(r'[\s\x00-\x1f\x7f\\]', url)):
                raise ValueError('Use an HTTP(S) URL without credentials, query or fragment.')
            links[name] = url
    if smb and not re.fullmatch(r'smb://[\w.-]+@[a-zA-Z0-9.-]+/[\w.-]+', smb):
        raise ValueError('Use smb://username@server/share with a simple share name and no password.')
    if lan:
        net = ipaddress.IPv4Network(lan)
        if not any(net.subnet_of(ipaddress.ip_network(cidr)) for cidr in
                   ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8','100.64.0.0/10')):
            raise ValueError('Specify a private IPv4 network in CIDR notation.')
    movies = Path(path or '/srv/jellyplex/Movies').expanduser().resolve()
    queue = (Path.home()/'Videos/JellyPlex').resolve()
    if movies.is_relative_to(queue) or queue.is_relative_to(movies):
        raise ValueError('The transfer destination and rip queue must be separate.')
    if path and not (movies.is_dir() and os.access(movies, os.W_OK | os.X_OK)):
        raise ValueError('Mount the drive and specify an existing writable directory.')
    mount = next(p for p in (movies, *movies.parents) if p.is_mount())
    return dict(servers=servers, links=links, movies=str(movies), managed=not path, mount=str(mount),
                smb=smb, lan=lan, terminal=terminal=='yes', power=power=='yes')

if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['--password']:
            print(dashboard_hash())
            sys.exit()
        print(json.dumps(settings(*sys.argv[1:]), indent=2))
    except ValueError as error:
        sys.exit(str(error))
