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
