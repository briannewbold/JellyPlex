"""No live service, drive, credentials, or shared job files required."""
import asyncio
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import time
from unittest.mock import AsyncMock, Mock, patch
from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from configure import settings
import monitor
import touch

async def expect(error, call):
    try:
        await call
    except error:
        return
    raise AssertionError('Expected '+error.__name__)

async def endpoints(root):
    cfg = settings('', '', '', 'no', 'no')
    real = Path.read_text
    def config(path,*args,**kwargs):
        if path.name=='settings.json':
            return json.dumps(cfg)
        if path.name=='dashboard.hash':
            return 'aa:bb'
        return real(path,*args,**kwargs)
    with patch.object(Path,'read_text',config):
        app = runpy.run_path('dashboard.py')
    api = app['touch']
    api['read'].__globals__['ROOT'] = root
    api['files']['AUTO'] = root/'pause'
    app['mode']['pending_rescues'].__globals__['PATH']=root/'mode'
    def request(path,method='GET',key='',origin='https://localhost',payload=None):
        r = make_mocked_request(method,path,headers={'Host':'localhost','Content-Type':'application/json',
            'Origin':origin,'Cookie':'__Host-jellyplex='+key})
        r._cache['remote']='127.0.0.1'
        r.json=AsyncMock(return_value=payload)
        return r
    handle=app['handle']
    assert 'Dashboard password' in (await handle(request('/touch'))).text
    for endpoint in ('status','library','control'):
        await expect(web.HTTPUnauthorized, handle(request('/api/touch/v1/'+endpoint,
            'POST' if endpoint=='control' else 'GET')))
    r=request('/touch','POST')
    r._post={'password':'test-only'}
    with patch.dict(handle.__globals__,authenticate=lambda pw:pw=='test-only'), patch('asyncio.to_thread',side_effect=lambda fn,*args:fn(*args)):
        try:
            await handle(r)
        except web.HTTPSeeOther as redirect:
            assert redirect.location=='/touch'
            cookie=redirect.cookies[app['cookie']]
            assert cookie['secure'] and cookie['httponly']
            key=cookie.value
        else:
            raise AssertionError('Sign in failed')
    page=await handle(request('/touch',key=key))
    assert 'JellyPlex Touch' in page.text and '__NONCE__' not in page.text
    assert 'no-store' in page.headers['Cache-Control']
    route='/api/touch/v1/control'
    await expect(web.HTTPForbidden,handle(request(route,'POST',key,'https://elsewhere')))
    async def post(**body):
        return await handle(request(route,'POST',key,payload=body))
    await expect(web.HTTPPreconditionFailed,post(action='watch'))
    await expect(web.HTTPBadRequest,post(action='shell',confirm=True))
    await expect(web.HTTPBadRequest,post(action='start',drive='/dev/sda',confirm=True))
    await expect(web.HTTPConflict,post(action='watch',confirm=True))
    row=dict(stage='Ripping',revision='job1',drive='/dev/sr0',fraction=.1,actions=['cancel'])
    api['write']('touch-drives',dict(running=True,drives=[row]))
    with patch('asyncio.to_thread',side_effect=lambda fn,*args:fn(*args)):
        data=json.loads((await handle(request('/api/touch/v1/status',key=key))).text)
    assert data['drives']==[row] and data['monitor']
    eject=request('/eject','POST',key)
    eject._post={'drive':row['drive']}
    with patch('subprocess.run') as command:
        await expect(web.HTTPConflict,handle(eject))
        command.assert_not_called()
    for action,revision in [('eject','job1'),('start','job1'),('cancel','previous')]:
        await expect(web.HTTPConflict,post(action=action,drive=row['drive'],revision=revision,confirm=True))
    assert (await post(action='cancel',drive=row['drive'],revision='job1',confirm=True)).status==202
    assert api['files']['command'](row['drive'],row)=='cancel'
    assert not api['files']['command'](row['drive'],row)
    api['write']('touch-drives',dict(running=False,drives=[]))
    assert (await post(action='watch',confirm=True)).status == 202
    assert api['files']['take']('touch-service')=='watch'
    assert (await post(action='transfer',confirm=True)).status == 202
    assert api['files']['take']('touch-service')=='transfer'
    await post(action='pause-auto',confirm=True)
    assert (root/'pause').exists()
    await post(action='enable-auto',confirm=True)
    assert not (root/'pause').exists()
    app['sessions'][key]=('127.0.0.1',0)
    await expect(web.HTTPUnauthorized,handle(request(route,'POST',key)))

async def libraries():
    fixtures={'/status/sessions':{'Metadata':[dict(title='Demo',TranscodeSession={'progress':20})]},
              '/library/sections':{'Directory':[{}]},'/activities':{'Activity':[dict(title='Scan',progress=25)]},
              '/Sessions':[{'NowPlayingItem':{'Name':'Sample'}}],'/Items/Counts':{'MovieCount':2,'EpisodeCount':5},
              '/ScheduledTasks':[{'State':'Running','Name':'Library','CurrentProgressPercentage':50}]}
    calls=[]
    def reply(method,url,allow_redirects):
        assert not allow_redirects
        calls.append((method,url))
        path='/'+url.split('/',3)[-1]
        data=fixtures.get(path)
        res=AsyncMock()
        res.status=200
        res.json.return_value={'MediaContainer':data} if ':32400/' in url else data
        res.__aenter__.return_value=res
        return res
    cfg={'servers':['plex','jellyfin']}
    with patch.object(Path,'read_text',return_value='SECRET'), patch('touch.ClientSession') as session:
        session.return_value.__aenter__.return_value.request=Mock(side_effect=reply)
        response=await touch.library(cfg)
        data=json.loads(response.text)
        assert 'SECRET' not in response.text
        assert data['plex']['playing'][0]['percent']==20
        assert data['jellyfin']['streams']==1 and data['jellyfin']['scans'][0]['percent']==50
        for name in cfg['servers']:
            assert (await touch.media(name,cfg,True))['accepted']
        assert calls[-2:]==[('GET','http://127.0.0.1:32400/library/sections/all/refresh'),
                            ('POST','http://127.0.0.1:8096/Library/Refresh')]
        session.return_value.__aenter__.return_value.request.side_effect=TimeoutError
        assert (await touch.media('plex',cfg))['state']=='Unavailable'
        await expect(web.HTTPServiceUnavailable,touch.control(dict(action='refresh',server='plex',confirm=True),cfg))

def workers(root):
    g=monitor.automatic['watch'].__globals__
    files=g['touch']
    files['read'].__globals__['ROOT']=root
    files['AUTO']=root/'pause'
    dev=root/'sr0'
    dev.touch()
    g.update(panel=str(root/'panel'),DEV=str(dev),snapshot={})
    files['AUTO'].touch()
    ran=[]
    def status():
        ran.append(1)
        if len(ran)==2:
            assert 'Tap Start' in g['snapshot']['message']
            files['write']('control-sr0',dict(action='start',revision=g['snapshot']['revision']))
        if len(ran)==4:
            row=monitor.drive_row(str(dev),g['snapshot'])
            assert row['error'] and row['stage']=='Waiting for next disc'
            dev.unlink()
        return 4
    def cancelled(plan):
        g['report']('Ripping',start=time.monotonic()-10,work=str(root),fraction=.5)
        row=monitor.drive_row(str(dev),g['snapshot'])
        assert row['eta']==10 and row['actions']==['cancel']
        files['write']('control-sr0',dict(action='cancel',revision=row['revision']))
        with subprocess.Popen(['/usr/bin/sleep','5']) as child, g['cancellable'](child):
            child.wait(timeout=3)
    with patch.dict(g,status=status,rip=cancelled), patch.dict(g['mode'],read_recovery=lambda:'disabled'), patch('time.sleep'):
        g['watch'](True)
    assert len(ran)==4
    state=dict(stage='Waiting for next disc',error=True,media=4,revision='retry')
    assert files['actions'](state)==['retry','eject']
    files['write']('control-sr0',dict(action='retry',revision='retry'))
    assert files['command'](str(dev),state)=='retry'
    files['write']('control-sr0',dict(action='retry',revision='old'))
    assert not files['command'](str(dev),state)
    (root/'control-sr0').write_text(json.dumps([time.monotonic()-20,dict(action='retry',revision='retry')]))
    assert not files['command'](str(dev),state)

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    asyncio.run(asyncio.wait_for(endpoints(root), 3))
    asyncio.run(libraries())
    workers(root)
print('Touch API, media and worker tests passed')
