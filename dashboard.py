import re, subprocess
import asyncio, ipaddress, secrets, ssl, time
from collections import deque
from pathlib import Path
import runpy
mode = runpy.run_path(str(Path(__file__).with_name('bin')/'makemkv_mode.py'))
import hashlib, json
from aiohttp import web, ClientSession, UnixConnector, WSMsgType

import html, os, pwd

touch = runpy.run_path(str(Path(__file__).with_name('touch.py')))
settings = json.loads(Path('/etc/jellyplex/settings.json').read_text())
salt, digest = map(bytes.fromhex, Path('/etc/jellyplex/dashboard.hash').read_text().strip().split(':'))

def authenticate(password):
    candidate = hashlib.scrypt(password.encode(), salt=salt, n=65536, r=8, p=1, maxmem=128<<20)
    return secrets.compare_digest(candidate, digest)

user = pwd.getpwuid(os.getuid()).pw_name
page = Path(__file__).with_name('index.html').read_text()
head, rest = page.split('<!--LOGIN-->')
login, rest = rest.split('<!--HOME-->')
home, foot = rest.split('<!--END-->')
for name, local in [('plex', 'http://__HOST__:32400/web/'), ('jellyfin', 'http://__HOST__:8096/')]:
    marker = '__' + name.upper() + '_URL__'
    url = local if name in settings['servers'] else settings['links'].get(name)
    if url:
        home = home.replace(marker, html.escape(url, quote=True))
    else:
        home = ''.join(line for line in home.splitlines(True) if marker not in line)
if not settings['terminal']:
    home = ''.join(line for line in home.splitlines(True) if '<a href="/agent/"' not in line)
if '<a href=' not in home:
    home = home[home.index('<div class="cards">'):]
if not settings['power']:
    home = home[:home.index('<dialog')] + home[home.index('<footer>'):]
sessions = {}
attempts = deque()
networks = [ipaddress.ip_network('127.0.0.1/32')]
if settings['lan']:
    networks.append(ipaddress.ip_network(settings['lan']))
cookie = '__Host-jellyplex'
def allowed(ip):
    return any(ipaddress.ip_address(ip) in n for n in networks)

def valid(key, ip):
    addr, expiry = sessions.get(key, (None,0))
    return addr == ip and expiry > time.monotonic()

async def terminal(req, key):
    headers = {'Host':req.host}
    async with ClientSession(connector=UnixConnector(path='/run/jellyplex/terminal.sock')) as client:
        url = 'http://localhost'+req.path
        if req.path != '/agent/ws':
            async with client.get(url, headers=headers,allow_redirects=False) as response:
                return web.Response(status=response.status,body=await response.read(),
                    headers={'Content-Type':response.headers.get('Content-Type','application/octet-stream'),'Cache-Control':'no-store','X-Frame-Options':'DENY'})
        async with client.ws_connect(url, protocols=['tty'],headers=headers) as backend:
            browser = web.WebSocketResponse(protocols=['tty'])
            await browser.prepare(req)
            async def pump(src,dst):
                async for msg in src:
                    if not valid(key,req.remote): break
                    if msg.type == WSMsgType.BINARY: await dst.send_bytes(msg.data)
                    elif msg.type == WSMsgType.TEXT: await dst.send_str(msg.data)
                    else: break
            async def expiry():
                while valid(key,req.remote): await asyncio.sleep(2)
            jobs=[asyncio.create_task(x) for x in (pump(browser,backend),pump(backend,browser),expiry())]
            try:
                await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for job in jobs: job.cancel()
                await asyncio.gather(*jobs,return_exceptions=True)
                await browser.close()
            return browser

POWER = {'reboot': 'Reboot', 'shutdown': 'PowerOff'}

async def login_manager(method, *args):
    proc = await asyncio.create_subprocess_exec(
        '/usr/bin/busctl', '--timeout=8s', '--allow-interactive-authorization=no',
        'call', 'org.freedesktop.login1', '/org/freedesktop/login1',
        'org.freedesktop.login1.Manager', method, *args, stdout=asyncio.subprocess.PIPE)
    output, _ = await proc.communicate()
    return proc.returncode, output.strip()

async def check_power(app):
    for method in POWER.values():
        code, output = await login_manager('Can' + method)
        print('Can' + method, output.decode(), flush=True)

async def handle(req):
    ip=req.remote
    if not allowed(ip): raise web.HTTPForbidden()
    host=req.host.split(':')[0].lower()
    if host not in ('localhost',req.transport.get_extra_info('sockname')[0]):
        raise web.HTTPForbidden()
    if req.method=='POST' or req.path=='/agent/ws':
        if req.headers.get('Origin') != 'https://'+req.host: raise web.HTTPForbidden()
    key=req.cookies.get(cookie,'')
    now=time.monotonic()
    for old,(_,end) in list(sessions.items()):
        if end<=now: sessions.pop(old,None)
    error=''
    touch_enabled = not Path('/etc/jellyplex/touch-disabled').is_file()
    if not touch_enabled and (req.path=='/touch' or req.path.startswith('/api/touch/')):
        raise web.HTTPNotFound()
    if req.path.startswith('/api/touch/'):
        if not valid(key,ip): raise web.HTTPUnauthorized()
        if req.method=='GET' and req.path=='/api/touch/v1/status':
            return await touch['status'](settings,mode)
        if req.method=='GET' and req.path=='/api/touch/v1/library':
            return await touch['library'](settings)
        if req.method=='POST' and req.path=='/api/touch/v1/control':
            if req.content_type != 'application/json': raise web.HTTPBadRequest()
            try:
                return await touch['control'](await req.json(),settings)
            except ValueError:
                raise web.HTTPBadRequest()
            except OSError:
                raise web.HTTPServiceUnavailable()
        raise web.HTTPNotFound()
    if req.method=='POST':
        if req.path == '/delete-recovery':
            if not valid(key, ip): raise web.HTTPUnauthorized()
            form = await req.post()
            if form.get('confirm') != 'delete': raise web.HTTPBadRequest()
            if not await asyncio.to_thread(mode['delete_recovery'], form.get('id')):
                raise web.HTTPConflict()
            return web.Response(status=204)
        if req.path == '/rescue':
            if not valid(key, ip): raise web.HTTPUnauthorized()
            form = await req.post()
            answer = form.get('answer')
            if answer not in ('yes', 'no', 'fresh'): raise web.HTTPBadRequest()
            if not mode['rescue_state'](form.get('token'), answer):
                raise web.HTTPConflict()
            return web.Response(status=204)
        if req.path == '/eject':
            if not valid(key, ip): raise web.HTTPUnauthorized()
            drive = (await req.post()).get('drive')
            if not isinstance(drive, str) or not re.fullmatch(r'/dev/sr[0-9]+', drive):
                raise web.HTTPBadRequest()
            snapshot = touch['read']('touch-drives')
            if snapshot is None:
                raise web.HTTPServiceUnavailable()
            if snapshot.get('running'):
                row = next((d for d in snapshot['drives'] if d['drive']==drive),None)
                if not row or 'eject' not in row.get('actions',[]): raise web.HTTPConflict()
                return await touch['control'](dict(action='eject',drive=drive,revision=row['revision'],confirm=True),settings)
            if not Path(drive).is_block_device():
                raise web.HTTPNotFound()
            try:
                await asyncio.to_thread(subprocess.run, ['/usr/bin/eject', drive], check=True, timeout=20)
            except (OSError, subprocess.SubprocessError):
                raise web.HTTPServiceUnavailable()
            return web.Response(status=204)
        if req.path in ('/mode','/rerip','/recovery'):
            if not valid(key, ip): raise web.HTTPUnauthorized()
            field = req.path[1:]
            options, save = {
                'mode': (mode['MODES'], mode['save']),
                'rerip': (mode['RERIP_MODES'], mode['save_rerip']),
                'recovery': (mode['RERIP_MODES'], mode['save_recovery']),
            }[field]
            selected = (await req.post()).get(field)
            if selected not in options: raise web.HTTPBadRequest()
            try:
                save(selected)
            except OSError:
                raise web.HTTPServiceUnavailable()
            return web.json_response({field: selected})
        if req.path == '/power' and settings['power']:
            if not valid(key, ip): raise web.HTTPUnauthorized()
            action = (await req.post()).get('action')
            if not isinstance(action, str) or action not in POWER:
                raise web.HTTPBadRequest()
            code, _ = await login_manager(POWER[action], 'b', 'false')
            if code: raise web.HTTPServiceUnavailable()
            return web.Response(status=202)
        if req.path=='/logout':
            sessions.pop(key,None)
            response=web.HTTPSeeOther('/')
            response.del_cookie(cookie,path='/',secure=True)
            raise response
        if req.path not in ('/login','/touch'): raise web.HTTPNotFound()
        while attempts and attempts[0]<now-60: attempts.popleft()
        if len(attempts)>=5: raise web.HTTPTooManyRequests(text='Wait a minute and try again.')
        attempts.append(now)
        password=(await req.post()).get('password','')
        if isinstance(password,str) and password and '\0' not in password and await asyncio.to_thread(authenticate,password):
            sessions.pop(key,None)
            key=secrets.token_urlsafe(32)
            sessions[key]=(ip,now+3600)
            response=web.HTTPSeeOther('/touch' if req.path=='/touch' else '/')
            response.set_cookie(cookie,key,secure=True,httponly=True,samesite='Strict',max_age=3600)
            raise response
        error='<p>Sign-in failed.</p>'
    elif req.method!='GET': raise web.HTTPMethodNotAllowed(req.method,['GET','POST'])
    signed=valid(key,ip)
    if req.path == '/status':
        if not signed: raise web.HTTPUnauthorized()
        result = {'rescues': mode['pending_rescues'](), 'savedRecoveries': mode['saved_recoveries']()}
        try:
            result['mode'] = mode['read']()
        except (OSError, ValueError):
            result['mode'] = None
        try:
            result['rerip'] = mode['read_rerip']()
        except (OSError, ValueError):
            result['rerip'] = None
        try:
            result['recovery'] = mode['read_recovery']()
        except (OSError, ValueError):
            result['recovery'] = None
        for name in ('automatic', 'transfers', 'results'):
            path = Path('/run/jellyplex') / (name + '.json')
            try:
                stamp, display = json.loads(path.read_text())
                if 0 <= time.monotonic() - stamp < 15:
                    result[name] = display
            except (OSError, ValueError, TypeError):
                pass
        return web.json_response(result, headers={'Cache-Control':'no-store'})
    if settings['terminal'] and req.path in ('/agent/','/agent/token','/agent/ws'):
        if not signed: raise web.HTTPUnauthorized(text='Sign in at the dashboard first.')
        return await terminal(req,key)
    if req.path=='/touch':
        nonce=secrets.token_urlsafe(24)
        file='touch.html' if signed else 'touch-login.html'
        body=Path(__file__).with_name(file).read_text().replace('__NONCE__',nonce).replace('__ERROR__',error)
        return web.Response(text=body, content_type='text/html',headers={
            'Cache-Control':'no-store','Referrer-Policy':'no-referrer',
            'Content-Security-Policy':f"default-src 'none'; connect-src 'self'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"})
    if req.path not in ('/','/login'): raise web.HTTPNotFound()
    account='<button id="system">System</button><form method="post" action="/logout"><button>Sign out</button></form>' if signed else ''
    if signed and touch_enabled:
        account = '<a class="touch-link" href="/touch">Touch</a>' + account
    if not settings['power']:
        account = account.replace('<button id="system">System</button>', '')
    body=head.replace('__ACCOUNT__',account)+(home if signed else login)+foot
    if signed:
        urls = mode['dashboard_urls'](networks)
        links = ''.join(f'<a href="{url}">{url}</a>' for url in urls)
        body = body.replace('__DASHBOARD_URLS__',links)
    nonce=secrets.token_urlsafe(24)
    return web.Response(text=body.replace("__USER__",html.escape(user)).replace("__MOVIES__",html.escape(settings["movies"])).replace("__NONCE__",nonce).replace("__OPENED__",str(now)).replace('__HOST__',host).replace('__ERROR__',error),content_type='text/html',
        headers={'Cache-Control':'no-store','Referrer-Policy':'same-origin','Content-Security-Policy':f"default-src 'none'; connect-src 'self'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"})

if __name__=='__main__':
    app=web.Application(client_max_size=4096)
    if settings["power"]: app.on_startup.append(check_power)
    app.router.add_route('*','/{path:.*}',handle)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain('/etc/jellyplex/server.crt','/etc/jellyplex/server.key')
    web.run_app(app,host='0.0.0.0' if settings['lan'] else '127.0.0.1',port=8443,ssl_context=ctx,access_log=None)
