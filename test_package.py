import asyncio
import json
import os
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch
from aiohttp.test_utils import make_mocked_request
from configure import settings

def load(script, cfg):
    read = Path.read_text
    def redirected(p, *args, **kwargs):
        if str(p) == '/etc/jellyplex/settings.json':
            return json.dumps(cfg)
        return read(p, *args, **kwargs)
    with patch.object(Path, 'read_text', redirected):
        return runpy.run_path(script)

async def dashboard(cfg):
    app = load('dashboard.py', cfg)
    assert app['allowed']('127.0.0.1')
    assert app['allowed']('192.168.1.3') == bool(cfg['lan'])
    app['sessions']['test'] = ('127.0.0.1', float('inf'))
    req = make_mocked_request('GET','/',headers={'Host':'localhost:8443','Cookie':'__Host-jellyplex=test'})
    req._cache['remote'] = '127.0.0.1'
    page = (await app['handle'](req)).text
    assert ('href="/agent/"' in page) == cfg['terminal']
    assert ('id="system"' in page) == cfg['power']
    assert 'MakeMKV Automatic' in page

with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,HOME=folder):
    library = Path(folder)/'Library'
    library.mkdir()
    cfg = settings(str(library),'','','no','no')
    asyncio.run(dashboard(cfg))
    cfg = settings(str(library),'smb://user@server/share','192.168.1.0/24','yes','yes')
    asyncio.run(dashboard(cfg))
    transfer = load('bin/makemkv-transfer', cfg)
    transfer['staging'].mkdir()
    transfer['root'].mkdir(parents=True)
    assert transfer['available']()
    src = transfer['root']/'Example.mkv'
    src.write_bytes(b'sample')
    funcs = transfer['transfer'].__globals__
    with patch.dict(funcs, progress=lambda: None, notify=lambda msg:None,
                    identified_destination=lambda p:(library/p.name,'')):
        transfer['transfer'](src)
        assert not src.exists() and (library/src.name).read_bytes() == b'sample'
        src.write_bytes(b'change')
        try:
            transfer['transfer'](src)
        except ValueError:
            assert src.exists()
        else:
            raise AssertionError('Conflict did not retain original')
    transfer['preference'].parent.mkdir(parents=True)
    transfer['preference'].write_text('smb')
    assert load('bin/makemkv-transfer',cfg)['remote'].name == 'smb-share:server=server,share=share,user=user'
    for uri, cidr in [('smb://user:secret@host/share',''), ('','0.0.0.0/0')]:
        try:
            settings('',uri,cidr,'no','no')
        except ValueError:
            continue
        raise AssertionError('Unsafe configuration accepted')
