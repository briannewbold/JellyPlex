"""Reproduce short-lived and restricted systemd transfer descriptors in isolation."""
import json
import os
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch

with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,HOME=tmp):
    base = Path(tmp)
    library = base/'Movies'
    library.mkdir()
    (library/'.makemkv-incoming').mkdir()
    real_read = Path.read_text
    def read(path,*a,**kw):
        if path == Path('/etc/jellyplex/settings.json'):
            return json.dumps(dict(movies=str(library),smb='',mount='/',managed=False,servers=[]))
        return real_read(path,*a,**kw)
    with patch.object(Path,'read_text',read):
        progress = runpy.run_path('bin/makemkv-progress')
    g = progress['draw'].__globals__
    g['done'] = {}
    queue = g['root']
    queue.mkdir(parents=True)
    src = queue/'Example.mkv'
    src.write_bytes(b'candidate')
    proc = base/'40611'
    (proc/'fd').mkdir(parents=True)
    (proc/'fdinfo').mkdir()
    link = proc/'fd'/'3'
    link.symlink_to(src)
    info = proc/'fdinfo'/'3'
    info.write_text('pos:\t4\nflags:\t0100000\n')
    position = g['descriptor_position']
    missing = ('Transfer progress unavailable',None,0)
    assert position(proc,library)==('Checking local file',src.name,4)
    with patch.object(Path,'iterdir',side_effect=PermissionError()):
        assert position(proc,library)==missing
    with patch.object(Path,'read_text',side_effect=PermissionError()):
        assert position(proc,library)==missing
    with patch.object(Path,'readlink',side_effect=PermissionError(13,'Permission denied','/proc/40611/fd/3')):
        with patch.dict(g,command=lambda *args:'',position=lambda remote,local:position(proc,remote)):
            screen=g['draw']()
            assert 'Transfer progress unavailable' in screen
            assert g['gui_status']['queue'][0]['name']==src.name
    (proc/'fd'/'9').symlink_to(library/'gone.mkv')
    assert position(proc,library)==('Checking local file',src.name,4)
    info.write_text('pos:')
    assert position(proc,library)==missing
    info.write_text('pos: 8\nflags: 0100000\n')
    assert position(proc,library)==('Checking local file',src.name,8)
    with patch.dict(g,command=lambda *a:''):
        assert g['position'](library,True)==('',None,0)
print('Transfer descriptor access, queue fallback and recovery passed')
