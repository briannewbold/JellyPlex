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
