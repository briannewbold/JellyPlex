import runpy, tempfile
from pathlib import Path
from unittest.mock import Mock, patch
import gi
gi.require_version("Gtk","3.0")
from gi.repository import Gtk, GLib

g=runpy.run_path("makemkv-automatic")["rip"].__globals__
g.update(DEV='/dev/mock',status=lambda:4,report=Mock(),note=Mock(),finish=Mock())
for response in (Gtk.ResponseType.YES,Gtk.ResponseType.NO,Gtk.ResponseType.DELETE_EVENT,None):
    dialog=Mock()
    timer=Mock()
    def run():
        if response is None:
            timer.set_callback.call_args.args[0]()
            return dialog.response.call_args.args[0]
        return response
    dialog.run.side_effect=run
    with patch.object(Gtk,'MessageDialog',return_value=dialog),patch.object(GLib,'timeout_source_new',return_value=timer) as create:
        assert g['ask_repeat']('Demo')==(response==Gtk.ResponseType.YES)
        create.assert_called_once_with(15000)
        dialog.set_default_response.assert_called_once_with(Gtk.ResponseType.NO)
        timer.destroy.assert_called_once()

scan=['CINFO:2,0,"Demo"','TINFO:0,11,0,"12345"','TINFO:0,9,0,"0:25:00"']
for mode in ('episodes','movies'):
    with tempfile.TemporaryDirectory() as tmp, patch('subprocess.run') as eject:
        root=Path(tmp)
        archive=root/'.archive'
        archive.mkdir()
        g.update(ROOT=root,ARCHIVE=archive,mode={'read_recovery':lambda:'disabled','read_rerip':lambda:'disabled','read':lambda:mode},run=lambda args,log:scan,
                 reserve=Mock(),copy_title=Mock(),ask_repeat=Mock(return_value=False))
        log=archive/'old.log'
        log.write_text('\n'.join(scan))
        assert not g['previously_ripped'](*g['scan_titles'](scan))
        log.write_text('\n'.join(scan+['MSG:5036,']))
        assert not g['previously_ripped'](*g['scan_titles'](scan[:-1]+['TINFO:0,9,0,"0:26:00"']))
        g['rip']()
        g['ask_repeat'].assert_called_once_with('Demo')
        eject.assert_called_once_with(['eject','/dev/mock'],timeout=20)
        g['reserve'].assert_not_called()
        g['copy_title'].assert_not_called()
        assert not list(root.glob('.incomplete-*'))
        g['ask_repeat'].side_effect=RuntimeError('no display')
        g['rip']()
        assert eject.call_count==2
        g['ask_repeat']=Mock(return_value=True)
        g['reserve']=lambda work,size:(work/'.reserved').touch()
        g['copy_title']=lambda work,*args:(work/'.verified-0').write_bytes(b'demo')
        g['rip']()
        assert (root/'Demo/Demo.mkv').exists()
        assert "Automatic re-rip=1" in (root/"Demo/rip.log").read_text()
        g["mode"]["read_rerip"]=lambda:"enabled"
        g["ask_repeat"]=Mock(side_effect=AssertionError("unexpected prompt"))
        g["rip"]()
        g["ask_repeat"].assert_not_called()
        assert (root/"Demo (2)/Demo.mkv").exists()
print('Repeat prompt and rip decisions passed')
