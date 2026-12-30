"""Exercise the installer's real prompt in an isolated terminal with stubbed commands."""
import os
from pathlib import Path
import pty
import subprocess
import tempfile

prompt = 'offer_star() {' + Path('install.sh').read_text().split('offer_star() {')[1]
script = '''
gh() { echo "gh $*"; return "$RESULT"; }
xdg-open() { echo "browser $*"; }
''' + prompt

with tempfile.TemporaryDirectory() as tmp:
    def run(state, answer, result=0, tty=True):
        env = dict(os.environ, XDG_STATE_HOME=tmp+'/'+state, RESULT=str(result))
        master, slave = pty.openpty()
        try:
            os.write(master, (answer+'\n').encode())
            return subprocess.check_output(['bash','-ec',script], env=env,
                    stdin=slave if tty else subprocess.DEVNULL, text=True, timeout=5)
        finally:
            os.close(master)
            os.close(slave)

    assert not run('skip','',tty=False)
    for answer in ('', 'n', 'maybe'):
        output = run('skip'+answer, answer)
        assert output.count('Mind giving the author a GitHub Star?') == 1
        assert 'gh api' not in output and 'browser' not in output
        assert not run('skip'+answer, 'yes')
    output = run('accept','Yes')
    assert output.count('gh api --hostname github.com --method PUT user/starred/briannewbold/JellyPlex') == 1
    assert 'browser' not in output and not run('accept','y')
    assert 'browser https://github.com/briannewbold/JellyPlex' in run('fallback','y',1)
