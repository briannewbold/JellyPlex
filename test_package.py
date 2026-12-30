import asyncio
import json
import os
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from configure import settings, dashboard_hash
import secrets

password = secrets.token_urlsafe()
with patch('getpass.getpass', return_value=password):
    credential = dashboard_hash()
    assert password not in credential and dashboard_hash() != credential

def load(script, cfg):
    read = Path.read_text
    def redirected(p, *args, **kwargs):
        if str(p) == '/etc/jellyplex/settings.json':
            return json.dumps(cfg)
        if str(p) == '/etc/jellyplex/dashboard.hash':
            return credential
        return read(p, *args, **kwargs)
    with patch.object(Path, 'read_text', redirected):
        return runpy.run_path(script)

async def dashboard(cfg):
    app = load('dashboard.py', cfg)
    assert app['authenticate'](password) and not app['authenticate'](password + 'x')
    assert app['allowed']('127.0.0.1')
    assert app['allowed']('192.168.1.3') == bool(cfg['lan'])
    app['sessions']['test'] = ('127.0.0.1', float('inf'))
    req = make_mocked_request('GET','/',headers={'Host':'localhost:8443','Cookie':'__Host-jellyplex=test'})
    req._cache['remote'] = '127.0.0.1'
    app['touch']['read'].__globals__['ROOT'] = Path.home()/'isolated-monitor'
    app['touch']['read'].__globals__['ROOT'].mkdir(exist_ok=True)
    app['touch']['write']('touch-drives',dict(running=False,drives=[]))
    post = make_mocked_request('POST','/eject',headers={
        'Host':'localhost:8443','Origin':'https://localhost:8443','Cookie':'__Host-jellyplex=test'})
    post._cache['remote'] = '127.0.0.1'
    with patch('asyncio.to_thread', side_effect=lambda fn,*args,**kwargs: fn(*args,**kwargs)), patch.object(Path,'is_block_device',return_value=True), patch('subprocess.run') as run:
        post._post = {'drive':'/dev/sda'}
        try:
            await app['handle'](post)
        except web.HTTPBadRequest:
            pass
        else:
            raise AssertionError('Accepted a non-optical drive')
        run.assert_not_called()
        post._post = {'drive':'/dev/sr3'}
        assert (await app['handle'](post)).status == 204
        run.assert_called_once_with(['/usr/bin/eject','/dev/sr3'],check=True,timeout=20)
    page = (await app['handle'](req)).text
    assert ('href="/agent/"' in page) == cfg['terminal']
    assert ('id="system"' in page) == cfg['power']
    for name, port in [('plex', '32400'), ('jellyfin', '8096')]:
        assert (f'http://localhost:{port}/' in page) == (name in cfg['servers'])
        if name in cfg['links']:
            assert cfg['links'][name] in page
        assert (f'<b>{name.title()}</b>' in page) == (name in cfg['servers'] or name in cfg['links'])
    assert ('<nav>' in page) == bool(cfg['servers'] or cfg['links'] or cfg['terminal'])
    assert 'MakeMKV Automatic' in page

with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,HOME=folder):
    library = Path(folder)/'Library'
    library.mkdir()
    for options in [('no','no'), ('no','yes','https://plex.example/web/'),
                    ('yes','no','','https://media.example/')]:
        asyncio.run(dashboard(settings(str(library),'','','no','no',*options)))
    for url in ['javascript:alert(1)', 'https://user@host/', 'https://host/?token=x']:
        try:
            settings('','','','no','no','no','no',url)
        except ValueError:
            continue
        raise AssertionError('Unsafe URL accepted')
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
    transfer['preference'].parent.mkdir(parents=True,exist_ok=True)
    transfer['preference'].write_text('smb')
    assert load('bin/makemkv-transfer',cfg)['remote'].name == 'smb-share:server=server,share=share,user=user'
    # Test both destinations without opening an SMB connection.
    share = Path(folder)/'share'
    share.mkdir()
    both = load('bin/makemkv-transfer',cfg)
    g = both['transfer'].__globals__
    from types import SimpleNamespace
    space = SimpleNamespace(free=5_000_000_000)
    with patch.dict(g, remote=share, progress=lambda:None, notify=lambda msg:None), patch('shutil.disk_usage',return_value=space):
        for number in (1,2):
            name = f'Show{number}'
            job = both['root']/name
            job.mkdir()
            (job/'rip.log').write_text(f'MakeMKV Automatic mode=episodes\nCINFO:2,0,"{name}"\nMSG:5036,\nAutomatic re-rip=1\nAutomatic verified title=0\n')
            src=job/(name+'.mkv')
            src.write_bytes(b'new')
            for parent in (both['episodes'],share/'Episodes'):
                parent.mkdir(exist_ok=True)
                (parent/src.name).write_bytes(b'old')
            both['transfer'](src)
            assert not src.exists()
            assert (both['episodes']/src.name).read_bytes()==b'new'
            assert (share/'Episodes'/src.name).read_bytes()==(b'new' if number==1 else b'old')
            space.free-=1
    # A switch after local verification must keep the original for the added SMB copy.
    both['preference'].write_text('movies')
    switch=load('bin/makemkv-transfer',cfg)['transfer'].__globals__
    src=switch['root']/'Change.mkv'
    src.write_bytes(b'keep me')
    def change(*args,**kwargs):
        both['preference'].write_text('smb')
        return SimpleNamespace(returncode=1)
    with patch.dict(switch,progress=lambda:None,identified_destination=lambda p:(library/p.name,'')), patch('subprocess.run',side_effect=change):
        try:
            switch['transfer'](src)
        except switch['DestinationChanged']:
            pass
        else:
            raise AssertionError('Destination changed before cleanup')
    assert src.read_bytes()==b'keep me'
    assert (library/src.name).read_bytes()==b'keep me'
    # Complete the retry against the new destination without a network connection.
    space.free=6_000_000_000
    with patch.dict(g,remote=share,progress=lambda:None,notify=lambda msg:None), patch('shutil.disk_usage',return_value=space):
        both['transfer'](src)
    assert (share/src.name).read_bytes()==b'keep me' and not src.exists()
    importer=load('copy-missing-rips',cfg)
    (share/'Another.mkv').write_bytes(b'another title')
    assert importer['sync'](share,True)==1  # Conflicting Show2 stays untouched.
    assert (both['episodes']/'Show2.mkv').read_bytes()==b'new'
    assert (library/'Another.mkv').read_bytes()==b'another title'
    assert (share/'Another.mkv').is_file()
    for uri, cidr in [(f'smb://user:{secrets.token_hex()}@host/share',''), ('','0.0.0.0/0')]:
        try:
            settings('',uri,cidr,'no','no')
        except ValueError:
            continue
        raise AssertionError('Unsafe configuration accepted')
