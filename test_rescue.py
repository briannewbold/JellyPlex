import runpy
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

g = runpy.run_path('bin/makemkv-automatic')['rescue'].__globals__
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    device = root/'sample'
    device.write_bytes(b'x'*65536)
    g.update(ROOT=root, DEV=str(device), drive_status=lambda:4, disc_bytes=lambda:65536,
             finish=Mock(), ARCHIVE=root/'logs', report=Mock())
    mode = g['mode']
    mode['read'].__globals__['PATH'] = root/'mode'
    mode['read_rerip'].__globals__['RERIP'] = root/'rerip'
    for value in ('disabled', 'enabled'):
        mode['save_recovery'](value)
        direct, image, prompt, failure = Mock(), Mock(), Mock(), Mock()
        image.side_effect = RuntimeError('ISO failed')
        with patch.dict(g, rip=direct, rescue=image, failed=failure, ask_rescue=prompt), \
             patch('time.sleep'), patch.object(Path, 'exists', side_effect=[True, False]):
            g['watch'](True)
        if value == 'enabled':
            image.assert_called_once_with(g['DiscPlan']('movies','disabled','enabled'))
            failure.assert_called_once()
            direct.assert_not_called()
            prompt.assert_not_called()
        else:
            direct.assert_called_once_with(plan=g['DiscPlan']('movies','disabled','disabled'))
            image.assert_not_called()
    def respond(delay):
        token = mode['pending_rescues']()[0]['token']
        mode['rescue_state'](token, choice)
    for choice in ('yes','no'):
        with patch('time.sleep', respond):
            assert g['ask_rescue']('error') == (choice=='yes')
        assert not mode['pending_rescues']()
    with patch.dict(mode['read'].__globals__, RESCUE_SECONDS=0):
        assert not g['ask_rescue']('error')

    def run(args, log):
        assert args[1].startswith('iso:')
        assert Path(args[1][4:]).read_bytes()==device.read_bytes()
        if args[0]=='info':
            return ['CINFO:2,0,"Demo"', 'TINFO:0,11,0,"100"', 'TINFO:0,9,0,"0:30:00"']
        (Path(args[-1])/'copy.mkv').write_bytes(b'video')
        return ['MSG:5036,']
    g['run'] = run
    with patch('subprocess.check_output',return_value=b'1800'):
        g['rescue']()
    g['reservation'].close()
    assert (root/'Demo/Demo.mkv').exists()
    assert not list(root.rglob('*.iso'))
    g['run'] = Mock(side_effect=RuntimeError('scan failed'))
    try:
        g['rescue']()
    except RuntimeError as error:
        assert str(error)=='scan failed'
    else:
        raise AssertionError('Expected scan failure')
    assert not list(root.glob('.incomplete-rescue-*'))
print('Recovery tests passed')

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)/'disc.map'
    path.write_text('# test\n0x00 ? 1\n0x00 0x100 +\n0x100 0x100 -\n0x200 0x200 ?\n')
    with patch('time.monotonic', return_value=110):
        progress = g['iso_progress'](path, 1024, start=100)
        assert progress['fraction'] == .25 and progress['written'] == 256
        assert 'First pass ETA 0:00:10' in progress['isoDetail']
        assert 'ETA unknown' in g['iso_progress'](path, 1024, True, 100)['isoDetail']
        state = dict(stage='Recovering disc', message='Creating temporary ISO', **progress)
        screen = g['dashboard']({'sr0':state}, {}, True, terminal=True)
        assert '25.0%' in screen and 'GB written' in screen and 'ETA' in screen
    assert not g['iso_progress'](path, 2048)

# Virtual clocks test phase and overall deadlines without touching a drive or sleeping.
def timed_image(samples):
    now = [0]
    ticks = iter(samples)
    processes = []
    class Copier:
        def __init__(self,cmd):
            self.cmd=cmd
            self.code=None
            processes.append(self)
        def __enter__(self): return self
        def __exit__(self,*_): pass
        def poll(self): return self.code
        def wait(self,timeout):
            if self.code is None:
                now[0],self.code,self.written,*self.remaining=next(ticks)
                if self.code is None:
                    raise g['sp'].TimeoutExpired(self.cmd,timeout)
            return self.code
        def terminate(self): self.code=-15
    def progress(*args):
        return dict(written=processes[-1].written,untried=(processes[-1].remaining or [100])[0],isoDetail='1 MB unread')
    with patch.dict(g, iso_progress=progress), patch('subprocess.Popen',Copier), patch('time.monotonic',lambda:now[0]):
        reason=g['image_disc']('out.iso','out.map',100)
    assert '1M' in processes[0].cmd and '1MiB,32MiB' in processes[0].cmd
    assert all('--cpass=0' in proc.cmd for proc in processes[1:])
    assert all(proc.code is not None for proc in processes)
    if len(processes)==5:
        assert '-r1' in processes[4].cmd and '-n' in processes[4].cmd
    return reason,len(processes)

# Traversing failed regions still counts as progress in bulk copying.
assert timed_image([(1,None,17,83),(91,None,17,82),(181,None,17,81),(185,0,100,0)]) == (None,1)
assert timed_image([(1,None,17,83),(91,None,17,82),(181,None,17,82)])[0].startswith('No recovery progress')
assert timed_image([(1,None,17,83),(10800,None,17,82)]) == ('Recovery time limit reached',1)
assert timed_image([(1,0,100)]) == (None,1)
assert timed_image([(1,None,25),(91,None,25)])[0].startswith('No recovery progress')
assert timed_image([(10790,0,25),(10800,None,30)]) == ('Recovery time limit reached',2)
assert timed_image([(10800,None,40)]) == ('Recovery time limit reached',1)
assert timed_image([(1,0,10),(2,0,20),(1202,None,30),(2402,None,40),(2403,0,50)]) == (None,5)
assert timed_image([(1,0,20),(301,None,21),(302,0,100)]) == (None,3)
assert timed_image([(1,0,20),(2,0,21),(3,0,22),(4,0,23),(10800,None,24)]) == ('Recovery time limit reached',5)
print('Balanced recovery, phase transitions, stall and clean-disc tests passed')

# Use real GNU ddrescue against a synthetic bad range, making it readable
# only for the final pass. All phases must reuse the same map and image.
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    (d/'source').write_bytes(b'x' * (8 << 20))
    (d/'faults').write_text('0x0 + 1\n0 1048576 +\n1048576 8192 -\n1056768 7331840 +\n')
    for _, _, options in g['PHASES']:
        errors = [] if '-r1' in options else ['-H', 'faults']
        g['sp'].run(['ddrescue','-q','-b','2048',*errors,*options,'source','disc.iso','disc.map'],
                    cwd=d, check=True)
        if '-r1' not in options:
            assert (d/'disc.iso').read_bytes() != (d/'source').read_bytes()
    assert (d/'disc.iso').read_bytes() == (d/'source').read_bytes()
print('Simulated damaged sectors recovered by final retry')

# A cancelled session must be usable on another drive. Never use size alone.
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    device = root/'second-drive'
    data = g['os'].urandom(65536)
    device.write_bytes(data)
    g.update(ROOT=root, DEV=str(device), disc_bytes=lambda:len(data), drive_status=lambda:4)
    mode['read'].__globals__['PATH'] = root/'mode'
    def interrupted(image, mapfile, size):
        image.write_bytes(data[:32768])
        mapfile.write_text('0 ? 1\n0 32768 +\n32768 32768 ?\n')
        raise KeyboardInterrupt
    with patch.dict(g, image_disc=interrupted):
        try:
            g['rescue']()
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError('Expected cancellation')
    key = mode['saved_recoveries']()[0]['id']
    folder = mode['recovery_root']()/key
    assert g['matches_disc'](folder,len(data))
    device.write_bytes(g['os'].urandom(len(data)))
    assert not g['matches_disc'](folder,len(data))
    device.write_bytes(data)
    with patch('time.monotonic',side_effect=[10,40]):
        assert g['ask_resume'](32768)
    with patch.dict(g, ask_resume=lambda *_:True):
        with g['recovery_folder'](len(data)) as resumed:
            assert (resumed/'disc.iso').read_bytes()==data[:32768]
            assert not mode['delete_recovery'](resumed.name)
            assert not mode['saved_recoveries']()
        assert not mode['delete_recovery'](key)
    def fresh(_):
        item, = mode['pending_rescues']()
        assert item['resume'] and 29 < item['remaining'] <= 30
        assert not mode['rescue_state'](item['token'], 'no')
        assert mode['rescue_state'](item['token'], 'fresh')
    with patch('time.sleep', fresh):
        with g['recovery_folder'](len(data)) as new:
            assert not resumed.exists() and not (new/'disc.map').exists()
    assert not mode['delete_recovery']('../mode')
    assert mode['delete_recovery'](new.name)
print('Cancellation, cross-drive identity, resume timeout, fresh start and locked cleanup passed')

# Use a second synthetic drive containing the missing ranges. The first
# drive's completed blocks must survive; only unreadable ranges become '?'.
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    source = root/'sr1'
    content = g['os'].urandom(65536)
    source.write_bytes(content)
    g.update(ROOT=root, DEV=str(source), disc_bytes=lambda:len(content))
    mode['read'].__globals__['PATH'] = root/'mode'
    with g['recovery_folder'](65536) as folder:
        (folder/'disc.iso').write_bytes(content[:32768])
        (folder/'disc.map').write_text('# Command line: ddrescue /dev/sr0 disc.iso disc.map\n'
            '32768 - 1\n0 32768 +\n32768 8192 -\n40960 8192 *\n49152 16384 /\n')
    with patch.dict(g, ask_resume=Mock(return_value=True)) as state:
        with g['recovery_folder'](65536) as resumed:
            g['ask_resume'].assert_called_once_with(32768,'/dev/sr0')
            out, mapping = resumed/'disc.iso', resumed/'disc.map'
            assert g['iso_progress'](mapping,65536)['written']==32768
            assert mapping.read_text().strip().endswith('?')
            # If the second pass reads a completed block, the result will differ.
            source.write_bytes(bytes(32768)+content[32768:])
            g['sp'].run(['ddrescue','-q','-b','2048',*g['PHASES'][0][2],source,out,mapping],check=True)
            assert out.read_bytes()==content

    settings = root/'.MakeMKV/settings.conf'
    settings.parent.mkdir()
    settings.write_text('io_ErrorRetryCount = "15"\nexample = "kept"\n')
    with patch.object(Path,'home',return_value=root):
        with g['read_settings']('dev:/dev/sr0') as env:
            private = Path(env['HOME'])/'.MakeMKV/settings.conf'
            assert private.read_text().splitlines()==['example = "kept"','','io_ErrorRetryCount = "1"']
        assert not private.exists() and '"15"' in settings.read_text()
        with g['read_settings']('iso:sample') as env:
            assert env is None

# Simulate a bad first and last episode with one valid episode between them.
with tempfile.TemporaryDirectory() as tmp:
    g=runpy.run_path('bin/makemkv-automatic')['rip'].__globals__
    root=Path(tmp)
    g.update(ROOT=root,DEV='/dev/mock',status=lambda:4,finish=Mock(),ARCHIVE=root/'archive')
    g['mode']['read'].__globals__['PATH']=root/'mode'
    def episode_run(args, log):
        if args[0]=='info':
            return ['CINFO:2,0,"Demo"']+[f'TINFO:{i},{field},0,"{value}"'
                for i in range(3) for field,value in [(11,100),(9,'0:30:00')]]
        (Path(args[-1])/'copy.mkv').write_bytes(b'episode')
        if args[2]=='0':
            raise RuntimeError('unreadable')
        return ['MSG:5036,']
    g['run']=episode_run
    with patch('subprocess.check_output',side_effect=[b'1800',b'12']):
        assert g['rip'](plan=g['DiscPlan']('episodes','disabled','disabled')) is False
    g['reservation'].close()
    assert [p.name for p in (root/'Demo').glob('*.mkv')]==['Demo - Title 01.mkv']
    assert g['snapshot']['partial'] and '1/3 verified' in g['snapshot']['outcome']
    assert 'Failed title IDs 0, 2' in g['snapshot']['outcome']
    g['finish'].assert_called_once()
print('Cross-drive copying, isolated direct retries and episode salvage passed')

# A saved image is a baseline, not a burst of reads. Failed probes can
# increase coverage while the useful recovery rate stays at zero.
history = g['deque']()
def rate(now, gained, checked):
    return g['recovery_rate'](history, dict(written=1_500_000_000+gained,
                                          untried=2_000_000_000-checked), now)
assert 'Measuring' in rate(0,0,0)
assert rate(2,0,40000)=='0 B/s recovered · 20.0 kB/s checked'
assert rate(10,2048,100000)=='205 B/s recovered · 10.0 kB/s checked'
assert rate(30,30000000,60000000)=='1.00 MB/s recovered · 2.00 MB/s checked'
rate(45,30000000,60000000)
assert rate(60,30000000,60000000)=='0 B/s recovered · 0 B/s checked'
assert 'Measuring' in rate(61,0,0)
assert 'Measuring' in rate(95,0,0)
print('Rolling recovery and checked rates passed')
