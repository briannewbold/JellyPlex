"""Validate installation settings before making system changes."""
import ipaddress
import json
import os
from pathlib import Path
import re
import sys

def settings(path, smb, lan, terminal, power):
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
    return dict(movies=str(movies), managed=not path, mount=str(mount),
                smb=smb, lan=lan, terminal=terminal=='yes', power=power=='yes')

if __name__ == '__main__':
    try:
        print(json.dumps(settings(*sys.argv[1:]), indent=2))
    except ValueError as error:
        sys.exit(str(error))
