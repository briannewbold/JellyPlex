"""Authenticated Touch API helpers. User jobs live in the desktop monitor."""
import asyncio
import json
import re
import runpy
import shutil
import time
from pathlib import Path
from aiohttp import ClientSession, ClientTimeout, ClientError, web

files = runpy.run_path(str(Path(__file__).with_name('bin')/'makemkv_touch.py'))
read, write = files['read'], files['write']
last_cpu = None

def metrics(settings):
    global last_cpu
    result = {}
    try:
        ticks = list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
        total, idle = sum(ticks), sum(ticks[3:5])
        if last_cpu and total > last_cpu[0]:
            result['cpu'] = round(100*(1-(idle-last_cpu[1])/(total-last_cpu[0])))
        last_cpu = total,idle
    except (OSError,ValueError,IndexError):
        pass
    try:
        mem = {line.split(':')[0]:int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()}
        result['memory'] = round(100*(1-mem['MemAvailable']/mem['MemTotal']))
    except (OSError,ValueError,KeyError,ZeroDivisionError):
        pass
    for sensor in Path('/sys/class/hwmon').glob('hwmon*'):
        try:
            if (sensor/'name').read_text().strip() in ('k10temp','coretemp','zenpower'):
                result['temperature'] = round(int((sensor/'temp1_input').read_text())/1000)
                break
        except (OSError,ValueError):
            continue
    for zone in Path('/sys/class/thermal').glob('thermal_zone*'):
        try:
            if zone.joinpath('type').read_text().strip() in ('x86_pkg_temp','cpu-thermal','cpu_thermal'):
                result['temperature'] = round(int((zone/'temp').read_text())/1000)
                break
        except (OSError, ValueError):
            continue
    try:
        result['links'] = [n.name for n in Path('/sys/class/net').iterdir()
                           if n.name!='lo' and (n/'operstate').read_text().strip()=='up']
    except OSError:
        pass
    try:
        if Path(settings['mount']).is_mount():
            disk = shutil.disk_usage(settings['movies'])
            result.update(free=disk.free,total=disk.total)
    except OSError:
        pass
    # Read an optional SMART collector snapshot. Never elevate the web service.
    try:
        report = Path('/run/jellyplex-smart.json')
        if 0 <= time.time()-report.stat().st_mtime < 1800:
            passed = json.loads(report.read_text())['smart_status']['passed']
            if isinstance(passed,bool):
                result['smart'] = passed
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return result

PORTS = {'plex':32400,'jellyfin':8096}

async def media(name, settings, refresh=False):
    if name not in PORTS or name not in settings['servers']:
        return dict(state='External link only' if name in settings.get('links',{}) else 'Not configured')
    plex = name == 'plex'
    try:
        token = Path('/etc/jellyplex',name+'.token').read_text().strip()
    except OSError:
        token = ''
    headers = {'Accept':'application/json'}
    if token:
        headers['X-Plex-Token' if plex else 'X-Emby-Token'] = token
    info = dict(state='Unavailable')
    async with ClientSession(headers=headers,timeout=ClientTimeout(total=3)) as session:
        async def request(path, method='GET', expect=True):
            url = f'http://127.0.0.1:{PORTS[name]}'+path
            async with session.request(method,url,allow_redirects=False) as reply:
                if not 200 <= reply.status < 300:
                    raise ValueError()
                if expect:
                    data = await reply.json(content_type=None)
                    return data['MediaContainer'] if plex else data
        try:
            async with asyncio.timeout(6):
                if not token:
                    await request('/identity' if plex else '/System/Info/Public',expect=False)
                    return dict(state='Online · token needed')
                if refresh:
                    await request('/library/sections/all/refresh' if plex else '/Library/Refresh',
                                  'GET' if plex else 'POST',False)
                    return dict(accepted=True)
                if plex:
                    sessions = (await request('/status/sessions')).get('Metadata',[])
                    libraries = await request('/library/sections')
                    info.update(libraries=len(libraries.get('Directory',[])),
                                sections=[x.get('title','') for x in libraries.get('Directory',[])])
                else:
                    sessions = [s for s in await request('/Sessions') if s.get('NowPlayingItem')]
                    counts = await request('/Items/Counts')
                    info.update(movies=counts['MovieCount'],episodes=counts['EpisodeCount'])
                info.update(state='Online',streams=len(sessions),playing=[])
                for s in sessions:
                    trans = s.get('TranscodeSession' if plex else 'TranscodingInfo') or {}
                    info['playing'].append(dict(title=s.get('title') if plex else s['NowPlayingItem'].get('Name'),
                        transcode=bool(trans),percent=trans.get('progress' if plex else 'CompletionPercentage')))
                tasks = (await request('/activities')).get('Activity',[]) if plex else await request('/ScheduledTasks')
                info['scans'] = [dict(task=t.get('title' if plex else 'Name'),
                                      percent=t.get('progress' if plex else 'CurrentProgressPercentage'))
                                 for t in tasks if plex or t.get('State')=='Running']
        except (ClientError,TimeoutError,ValueError,KeyError,TypeError,AttributeError):
            pass
    return info

async def control(payload,settings):
    if not isinstance(payload,dict) or not isinstance(payload.get('action'),str):
        raise web.HTTPBadRequest()
    action = payload['action']
    if payload.get('confirm') is not True:
        raise web.HTTPPreconditionFailed()
    if action=='refresh':
        server = payload.get('server')
        if server not in ('plex','jellyfin'):
            raise web.HTTPBadRequest()
        if not (await media(server,settings,True)).get('accepted'):
            raise web.HTTPServiceUnavailable()
    elif action in ('watch','transfer'):
        current = read('touch-drives')
        if not current or (action=='watch' and current['running']):
            raise web.HTTPConflict()
        write('touch-service',action)
    elif action in ('pause-auto','enable-auto'):
        if action=='pause-auto':
            files['AUTO'].touch()
        else:
            files['AUTO'].unlink(missing_ok=True)
    elif action in ('start','retry','cancel','eject'):
        dev = payload.get('drive')
        if not isinstance(dev,str) or not re.fullmatch('/dev/sr[0-9]+',dev):
            raise web.HTTPBadRequest()
        for row in (read('touch-drives') or {}).get('drives',[]):
            if row['drive']==dev and row.get('revision')==payload.get('revision') and action in files['actions'](row):
                write('control-'+Path(dev).name,dict(action=action,revision=row['revision']))
                break
        else:
            raise web.HTTPConflict()
    else:
        raise web.HTTPBadRequest()
    return web.json_response(dict(accepted=True),status=202)

async def status(settings,mode):
    drives = read('touch-drives')
    flags = {}
    for name,fn in [('mode','read'),('rerip','read_rerip'),('recovery','read_recovery')]:
        try:
            flags[name] = mode[fn]()
        except (OSError,ValueError):
            flags[name] = None
    return web.json_response(dict(version=1, monitor=bool(drives),automatic=not files['AUTO'].is_file(),
        **(drives or dict(drives=[],running=None)),**flags,queue=read('touch-queue'),
        processing=read('touch-processing',3600),results=read('results.json') or [],
        services=read('touch-units'),last=read('touch-result'),system=await asyncio.to_thread(metrics,settings)),
        headers={'Cache-Control':'no-store'})

async def library(settings):
    services = await asyncio.gather(*(media(name,settings) for name in PORTS))
    return web.json_response(dict(zip(PORTS,services)),headers={'Cache-Control':'no-store'})
