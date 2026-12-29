"""Publish only the two MakeMKV displays to the private JellyPlex runtime directory."""
import json, os, re, runpy, time, traceback
from pathlib import Path
from threading import Thread

BIN = Path(__file__).resolve().parent/'bin'
os.environ.update(COLUMNS='94', LINES='1000')
samples = {}
automatic = runpy.run_path(str(BIN/'makemkv-automatic'))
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
        events.append(dict(id=str(time.monotonic_ns()), at=time.monotonic(),
                           title=title, result='Failed' if failed else 'Done'))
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

def drives():
    workers = list(processes('makemkv-automatic'))
    if not any(b'--watch' not in args for _,args in workers):
        samples.clear()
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
    record_results(states)
    return automatic['dashboard'](states,samples,True)

def transfers():
    global progress
    if not (Path.home()/'Videos/JellyPlex').is_dir():
        progress = None
        return 'Not running'
    if progress is None or progress['cfg']['selection']()!=progress['cfg']['selected']:
        progress = runpy.run_path(str(BIN/'makemkv-progress'))
    return progress['draw']()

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
    Thread(target=publish,args=('transfers',transfers),daemon=True).start()
    publish('automatic',drives)
