"""Two independent optical workers share defaults but retain their own job plan."""
import ipaddress
import json
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch,Mock

def worker(root,dev):
    g=runpy.run_path('bin/makemkv-automatic')['watch'].__globals__
    g.update(DEV=str(root/dev), ROOT=root, status=lambda:4, drive_status=lambda:4, panel=None)
    Path(g['DEV']).touch()
    m=g['mode']
    m['read'].__globals__.update(PATH=root/'rip-mode',RERIP=root/'rerip-mode')
    if 'touch' in g:
        g['touch']['AUTO']=root/'pause'
    return g

with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    a,b=worker(root,'sr0'),worker(root,'sr1')
    m=a['mode']
    m['save_recovery']('enabled')
    seen=[]
    def capture(plan):
        seen.append(plan)
        Path(b['DEV']).unlink()
    def image(plan):
        seen.append(plan)
        Path(a['DEV']).unlink()
        # Run the real scan and repeat decision after defaults have changed.
        with patch.dict(a, previously_ripped=lambda *_:True,ask_repeat=Mock(return_value=False),
                        run=lambda *_:['CINFO:2,0,"Test"', 'TINFO:0,11,0,"100"', 'TINFO:0,9,0,"0:30:00"'],
                        note=Mock()),patch('subprocess.run'):
            a['rip'](root/'disc.iso',plan)
            a['ask_repeat'].assert_called_once()
            assert a['snapshot']['scan_mode']=='movies' and a['snapshot']['rerip']=='disabled'
    def settle(delay):
        if delay==3 and not seen and m['read_recovery']()=='enabled':
            m['save_recovery']('disabled')
            m['save']('episodes')
            m['save_rerip']('enabled')
            b['watch'](True)
    a.update(rescue=image,failed=Mock())
    b.update(rip=capture,failed=Mock())
    with patch('time.sleep',settle):
        a['watch'](True)
    a['failed'].assert_not_called()
    b['failed'].assert_not_called()
    assert seen==[('episodes','enabled','disabled'),('movies','disabled','enabled')]

    # A direct read failure followed by a recovery request is still the same disc.
    c=worker(root,'sr2')
    def fail(plan):
        c['report']('Scanning',**plan._asdict())
        m['save']('movies')
        m['save_rerip']('disabled')
        raise RuntimeError('simulated read failure')
    def retry(plan):
        seen.append(plan)
        Path(c['DEV']).unlink()
    c.update(rip=fail,rescue=retry,ask_rescue=lambda _:True,failed=Mock())
    with patch('time.sleep'):
        c['watch'](True)
    c['failed'].assert_not_called()
    assert seen[-1]==('episodes','enabled','disabled')

    rows=[dict(addr_info=[dict(local=x) for x in ['127.0.0.1','192.168.1.5','10.0.0.5']])]
    with patch('subprocess.check_output',return_value=json.dumps(rows)):
        assert m['dashboard_urls']([ipaddress.ip_network('192.168.1.0/24')])==[
            'https://localhost:8443/','https://192.168.1.5:8443/']
        assert m['dashboard_urls']([])==['https://localhost:8443/']
print('Per-disc settings, recovery retry and address filtering passed')
