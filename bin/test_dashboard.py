import io, json, runpy, tempfile
from pathlib import Path
from unittest.mock import patch

g = runpy.run_path("makemkv-automatic")["dashboard"].__globals__
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    panel = root/"sr0"
    g.update(ROOT=root, panel=str(panel), DEV="/dev/sr0")
    g["report"]("Scanning", start=0, work=tmp)
    g["report"]("Ripping", start=0, name="Sample", title=2, duration="1:30:00", size=400000000)
    log = io.StringIO()
    with patch("subprocess.Popen") as popen:
        proc = popen.return_value.__enter__.return_value
        proc.stdout = ["PRGV:1,25,100\n","MSG:5036,\n"]
        proc.wait.return_value = 0
        assert list(g["run"](["mkv"],log)) == ["MSG:5036,\n"]
    states = {"/dev/sr0":json.loads(panel.read_text()), "/dev/sr1":{"stage":"Waiting for disc"}}
    samples = {}
    with patch("time.monotonic",side_effect=[0,10]):
        g["dashboard"](states,samples,True)
        with (root/"sample.mkv").open("wb") as f:
            f.truncate(100000000)
        screen = g["dashboard"](states,samples,True)
    print(screen)
    for label in ["25.0%", "10.0 MB/s", "0:00:30", "/dev/sr1", "━", "Sample"]:
        assert label in screen
    assert 'Ripping 1/1' in screen
    first=states['/dev/sr0']
    first.update(title=17,position=5,count=8)
    states['/dev/sr1']=dict(stage='Checking duration',message='Copy 1 of 4',start=0)
    screen=g['dashboard'](states,{},True)
    assert 'Ripping 5/8' in screen and 'Checking duration 1/4' in screen
    assert 'Copy 1 of 4' not in screen and 'Title 5/8' in screen and 'Title ID 17' in screen
    print('Per-drive counters passed')
    terminal=g['dashboard'](states,{},True,terminal=True)
    assert terminal.count('5/8')==1 and 'Title 5/8' in terminal and 'Title ID 17' in terminal
    for current,other,rerip,action in [('episodes','Movies','enabled','Disable'),('movies','Episodes','disabled','Enable')]:
        with patch.dict(g['mode'],read=lambda:current,read_rerip=lambda:rerip):
            screen=g['dashboard'](states,{},True,terminal=True)
            assert f'[M] Switch to {other} for new scans' in screen
            assert f'[R] {action} re-rip for new scans' in screen
            assert f'Re-rip: {rerip.title()}' in screen
            print(*screen.splitlines()[1:3],sep='\n')
