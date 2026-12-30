"""Publish desktop worker snapshots and handle allowlisted user service requests."""
import subprocess
import json, os, re, runpy, time, traceback
from pathlib import Path
from collections import deque
from threading import Thread

BIN = Path(__file__).resolve().parent/'bin'
os.environ.update(COLUMNS='94', LINES='1000')
samples = {}
automatic = runpy.run_path(str(BIN/'makemkv-automatic'))
touch = automatic['touch']
progress = None
events = []
finished = {}

def record_results(states):
    for dev, state in states.items():
        stage = state.get('stage')
        job = state.get('work')
        if not job or stage not in ('Saved', 'Failed', 'Waiting for next disc'):
            continue
        previous = finished.get(dev)
        finished[dev] = job
        if previous == job or state.get('updated', started) < started:
            continue
        failed = stage == 'Failed' or state.get('message','').startswith('Rip failed:')
        title = state.get('name') or f'Unknown disc ({dev})'
        result = 'Failed' if failed else 'Partial' if state.get('partial') else 'Done'
        if result == 'Partial':
            title += ' · ' + state.get('outcome', 'Some data missing')
        events.append(dict(id=str(time.monotonic_ns()), at=time.monotonic(),
                           title=title, result=result))
        del events[:-32]

started = time.time()

def processes(name):
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            args = (proc/'cmdline').read_bytes().split(b'\0')
            if os.fsencode(BIN/name) in args[:3]:
                yield proc, args
        except OSError:
            continue

def live_iso(app, proc, dev):
    # Workers already imaging at upgrade time only publish the stage.
    if 'iso_progress' not in app:
        return {}
    try:
        children = (proc/'task'/proc.name/'children').read_text().split()
        for pid in children:
            args = (proc.parent/pid/'cmdline').read_bytes().rstrip(b'\0').split(b'\0')
            if len(args) >= 4 and args[0] == b'ddrescue' and args[-3] == os.fsencode(dev):
                size = int(Path('/sys/class/block', Path(dev).name, 'size').read_text()) * 512
                return app['iso_progress'](Path(os.fsdecode(args[-1])), size, b'-r2' in args)
    except (OSError, ValueError):
        pass
    return {}

def drive_row(dev, state):
    fields = ('stage','name','message','revision','media','error','fraction','size','position',
              'count','isoTotal','written','isoStats','isoDetail','isoRate','request','scan_mode','rerip','recovery')
    row = {key:state[key] for key in fields if key in state}
    row.setdefault('stage','Waiting for drive status')
    row.update(drive=dev, actions=touch['actions'](state))
    if row['stage'] in touch['IDLE']:
        row.pop('fraction', None)
    elif row['stage'] == 'Ripping':
        elapsed = max(0, time.monotonic()-state['start'])
        fraction = row.get('fraction',0)
        if fraction and elapsed > 2:
            row['eta'] = round(elapsed*(1-fraction)/fraction)
        try:
            row['written'] = sum(f.stat().st_size for f in Path(state['work']).glob('*.mkv'))
        except OSError:
            pass
    return row

def service_requests():
    next_check = 0
    while True:
        if time.monotonic() >= next_check:
            next_check = time.monotonic()+8
            try:
                status = subprocess.run(['systemctl','--user','is-active','makemkv-transfer.service',
                    'makemkv-transfer.timer'],capture_output=True,text=True,timeout=3)
                transfer,timer = status.stdout.splitlines()
                touch['write']('touch-units',dict(transfer=transfer,timer=timer))
            except (OSError,ValueError,subprocess.SubprocessError):
                pass
        action = touch['take']('touch-service')
        if action in ('watch','transfer'):
            cmd = ['systemctl','--user','start','--no-block','makemkv-transfer.service']
            if action == 'watch':
                cmd = ['systemd-run','--user','--collect','--unit=discport-ripper',
                       '--setenv=MKV_HEADLESS=1',str(BIN/'makemkv-automatic')]
            try:
                subprocess.run(cmd,check=True,timeout=8)
                result = action + ' requested'
            except (OSError,subprocess.SubprocessError):
                result = action + ' failed. Check the user service.'
            try:
                touch['write']('touch-result',result)
            except OSError:
                pass
        time.sleep(.5)

# Keep pre-upgrade workers running while the monitor samples their counters.
rate_history = {}
rate_file = Path('/run/jellyplex/iso-rates.json')

def legacy_rates(states):
    now = time.monotonic()
    rows = {}
    for dev, state in states.items():
        if (state.get('stage') != 'Recovering disc' or state.get('isoRate')
                or not state.get('isoTotal') or 'written' not in state):
            continue
        history = rate_history.setdefault(dev, deque())
        state['isoRate'] = automatic['recovery_rate'](history, state, now)
        rows[dev] = [state['isoTotal'], state['isoRate']]
    for dev in rate_history.keys() - rows.keys():
        del rate_history[dev]
    if rows:
        temp = rate_file.with_suffix('.tmp')
        temp.write_text(json.dumps([now, rows]))
        temp.replace(rate_file)

def drives():
    workers = list(processes('makemkv-automatic'))
    if not any(b'--watch' not in args for _,args in workers):
        samples.clear()
        touch['write']('touch-drives',dict(running=False,drives=[
            dict(drive=dev,stage='Watcher stopped',actions=[]) for dev in sorted(automatic['devices']())]))
        return 'Not running'
    states = {dev: {'stage':'Waiting for drive status'} for dev in sorted(automatic['devices']())}
    for proc,args in workers:
        if b'--watch' not in args:
            continue
        dev = os.fsdecode(args[args.index(b'--watch')+1])
        if dev not in states:
            continue
        try:
            env = (proc/'environ').read_bytes().split(b'\0')
            path = next(x[10:] for x in env if x.startswith(b'MKV_PANEL='))
            with Path(os.fsdecode(path)).open() as panel:
                state = json.load(panel)
                state['updated'] = os.fstat(panel.fileno()).st_mtime
                if state.get('stage') == 'Recovering disc' and not state.get('isoTotal'):
                    state.update(live_iso(automatic, proc, dev))
                states[dev] = state
        except (StopIteration,OSError,ValueError):
            continue
    legacy_rates(states)
    touch['write']('touch-drives',dict(running=True,drives=[
        drive_row(dev,state) for dev,state in states.items()]))
    record_results(states)
    return automatic['dashboard'](states,samples,True)

def transfers():
    global progress
    if not (Path.home()/'Videos/JellyPlex').is_dir():
        progress = None
        return 'Not running'
    if progress is None or progress['cfg']['selection']()!=progress['cfg']['selected']:
        progress = runpy.run_path(str(BIN/'makemkv-progress'))
    display = progress['draw']()
    data = progress['render'].__globals__['gui_status'].copy()
    data.pop('location',None)
    touch['write']('touch-queue',data)
    return display

def publish(name, render):
    path = Path('/run/jellyplex')/(name+'.json')
    while True:
        try:
            raw = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', render())
            lines = [line.strip() for line in raw.splitlines() if not line.strip().startswith('[D] Change destination')]
            if name == 'automatic':
                results = path.with_name('results.json')
                scratch = results.with_suffix('.tmp')
                scratch.write_text(json.dumps([time.monotonic(),events]))
                scratch.replace(results)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps([time.monotonic(),'\n'.join(lines).strip()]))
            tmp.replace(path)
        except Exception:
            traceback.print_exc()
        time.sleep(3)

if __name__ == '__main__':
    Thread(target=service_requests,daemon=True).start()
    Thread(target=publish,args=('transfers',transfers),daemon=True).start()
    publish('automatic',drives)
