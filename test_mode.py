import asyncio
import json
import os
import pty
import runpy
import select
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

automatic = runpy.run_path('bin/makemkv-automatic')
choose = automatic['select']
rows = ['CINFO:2,0,"Show"']
for i, duration in enumerate(('0:13:59','0:14:00','0:14:01','0:25:00','0:50:00')):
    rows.extend([f'TINFO:{i},11,0,"100"', f'TINFO:{i},9,0,"{duration}"'])
with patch.dict(choose.__globals__, ask_all=lambda *_: False):
    assert choose(rows)[1] == [(4,100,'0:50:00')]
with patch.dict(choose.__globals__, ask_all=lambda *_: 1/0):
    assert [t[0] for t in choose(rows,'episodes')[1]] == [2,3,4]
    assert choose(rows[:5],'episodes')[1] == []

async def dashboard(path):
    read = Path.read_text
    def settings(p,*args,**kwargs):
        if str(p) == '/etc/jellyplex/dashboard.hash': return '00:00'
        if str(p) == '/etc/jellyplex/settings.json':
            return json.dumps(dict(terminal=False,power=False,lan='',movies='/movies',servers=[],links={}))
        return read(p,*args,**kwargs)
    with patch.object(Path,'read_text',settings):
        app = runpy.run_path('dashboard.py')
    app['mode']['read'].__globals__['PATH'] = path
    app['mode']['read_rerip'].__globals__['RERIP'] = path.with_name('rerip-mode')
    app['sessions']['ok'] = ('127.0.0.1',float('inf'))
    async def request(value=None, key='ok', origin='https://localhost', field='mode'):
        req = make_mocked_request('GET' if value is None else 'POST',
            '/status' if value is None else '/'+field,
            headers={'Host':'localhost','Origin':origin,'Cookie':app['cookie']+'='+key})
        req._cache['remote'] = '127.0.0.1'
        req.post = AsyncMock(return_value=value if isinstance(value,dict) else {field:value})
        try:
            return await app['handle'](req)
        except web.HTTPException as error:
            return error
    assert json.loads((await request()).text)['mode'] == 'movies'
    assert (await request('episodes',key='bad')).status == 401
    assert (await request('episodes',origin='https://other')).status == 403
    assert (await request('invalid')).status == 400
    assert json.loads((await request()).text)['rerip']=='disabled'
    assert (await request('enabled',field='rerip',key='bad')).status==401
    assert (await request('invalid',field='rerip')).status==400
    assert (await request('enabled',field='rerip')).status==200
    assert json.loads((await request()).text)['rerip']=='enabled'
    assert json.loads((await request()).text)['recovery']=='disabled'
    assert (await request('enabled',field='recovery',key='bad')).status==401
    assert (await request('invalid',field='recovery')).status==400
    assert (await request('enabled',field='recovery')).status==200
    assert json.loads((await request()).text)['recovery']=='enabled'
    assert (await request('disabled',field='recovery')).status==200
    cache = app['mode']['recovery_root']()
    item = cache / ('65536-' + 'a'*32)
    item.mkdir(parents=True)
    (item/'disc.iso').write_bytes(b'x'*2048)
    deletion = dict(confirm='delete', id=item.name)
    assert json.loads((await request()).text)['savedRecoveries'][0]['id'] == item.name
    assert (await request(deletion,field='delete-recovery',key='bad')).status == 401
    assert (await request(deletion,field='delete-recovery',origin='https://other')).status == 403
    assert (await request(dict(id=item.name),field='delete-recovery')).status == 400
    with app['mode']['locked_recovery'](item.name):
        assert (await request(deletion,field='delete-recovery')).status == 409
    assert (await request(deletion,field='delete-recovery')).status == 204
    assert not item.exists()
    with app['mode']['rescue_request']('/dev/sr0','Demo') as (token, deadline):
        prompt = json.loads((await request()).text)['rescues'][0]
        assert prompt['token']==token and 44 < prompt['remaining'] <= 45
        answer = dict(token=token,answer='yes')
        assert (await request(answer,field='rescue',key='bad')).status==401
        assert (await request(answer,field='rescue')).status==204
        assert (await request(dict(answer,answer='no'),field='rescue')).status==409
        assert app['mode']['rescue_state'](token)['choice']=='yes'
        assert not json.loads((await request()).text)['rescues']
    assert (await request(answer,field='rescue')).status==409
    assert not path.exists()
    assert (await request('episodes')).status == 200
    assert json.loads((await request()).text)['mode'] == 'episodes'

def terminal(path):
    master, slave = pty.openpty()
    # Run the actual supervisor without enumerating or opening hardware.
    program = """
import runpy,sys
from pathlib import Path
g=runpy.run_path('bin/makemkv-automatic')['main'].__globals__
g['mode']['read'].__globals__['PATH']=Path(sys.argv[1])
g['mode']['read_rerip'].__globals__['RERIP']=Path(sys.argv[1]).with_name('rerip-mode')
g.update(ROOT=Path(sys.argv[1]).parent, devices=set)
g['main']()
"""
    proc = subprocess.Popen(['python','-c',program,str(path)],stdin=slave,stdout=slave)
    try:
        def expect(text):
            data = b''
            end = time.monotonic()+5
            while text not in data:
                assert select.select([master],[],[],max(0,end-time.monotonic()))[0], data
                data += os.read(master,4096)
        expect(b'Mode:   Episodes')
        os.write(master,b'r')
        expect(b'[R] Enable re-rip')
        assert path.with_name('rerip-mode').read_text().strip() == 'disabled'
        os.write(master,b'm')
        expect(b'Mode:   Movies')
        assert path.read_text().strip() == 'movies'
        os.write(master,b'M')
        expect(b'Mode:   Episodes')
    finally:
        proc.terminate()
        proc.wait(timeout=5)
        os.close(master)
        os.close(slave)

with tempfile.TemporaryDirectory() as temp:
    path = Path(temp)/'rip-mode'
    async def inline(func, *args):
        return func(*args)
    with patch("asyncio.to_thread", inline):
        asyncio.run(dashboard(path))
    terminal(path)
    assert path.read_text().strip() == 'episodes'
