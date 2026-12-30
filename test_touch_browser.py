"""Run a copy of the file-only simulation in a fresh headless Chromium profile."""
from pathlib import Path
import re, shutil, subprocess, tempfile

browser = next((shutil.which(name) for name in ('chromium','google-chrome-stable','google-chrome') if shutil.which(name)),None)
if not browser:
    raise SystemExit('Install Chromium or Google Chrome for the Touch viewport tests')
checks = """
<script>
function check(v,msg){if(!v)throw Error(msg)}
const tap=k=>document.querySelector('[data-go="'+k+'"]').click()
function fits(){
 for(const e of [document.documentElement,main,...document.querySelectorAll('.drive,.tiles button')]){
  check(e.scrollHeight<=e.clientHeight+1&&e.scrollWidth<=e.clientWidth+1,'overflow '+e.tagName+' '+e.className+' '+e.scrollHeight+' vs '+e.clientHeight)
 }
 for(const b of document.querySelectorAll('main button,nav button'))check(b.offsetHeight>=48,'small '+b.textContent)
}
try{
 check(innerWidth===WIDTH&&innerHeight===HEIGHT,'size '+innerWidth+' x '+innerHeight)
 check(sim&&document.body.innerText.includes('SIMULATION'),'simulation')
 fits()
 tap('cancel:0');check(modal.open,'confirmation');$('#back').click()
 check(data.drives[0].stage==='Ripping','back')
 tap('cancel:0');$('#confirm').click();check(data.drives[0].error,'cancel')
 tap('Rip');tap('retry:0');$('#confirm').click();check(data.drives[0].fraction===.01,'retry')
 tap('Queue');check(main.innerText.includes('Dusk.mkv'),'queue')
 tap('Library');tap('refresh:plex');$('#confirm').click();check(main.innerText.includes('Library scan'),'refresh')
 tap('Settings');tap('blank');check(!sleep.hidden,'sleep');sleep.click();check(sleep.hidden,'wake')
 tap('Home');data.drives[1].name='<img src=x>';render();check(!main.querySelector('img'),'escaped')
 data.drives[0].name='Long title '.repeat(25)
 data.drives[1].message='Creating temporary ISO'
 data.drives[1].isoDetail='Avg 18.75 MB/s   •   First pass ETA 0:45:57'
 render();fits()
 data.drives=[];data.running=false;render();fits()
 document.body.dataset.test='passed'
}catch(e){document.body.dataset.error=e.message}
</script>
"""
with tempfile.TemporaryDirectory() as folder:
    file = Path(folder)/'test.html'
    for width,height in ((1024,600),(1280,800)):
        file.write_text(Path('touch.html').read_text().replace('</html>',checks.replace('WIDTH',str(width)).replace('HEIGHT',str(height))+'</html>'))
        w,h = width,height
        for attempt in range(2):
            result = subprocess.run([browser,'--headless','--disable-gpu','--no-first-run','--disable-background-networking',
                '--user-data-dir='+folder+'/chrome',f'--window-size={w},{h}','--dump-dom',file.as_uri()],
                timeout=35,capture_output=True,text=True)
            size = re.search(r'data-error="size (\d+) x (\d+)"',result.stdout)
            if not size:
                break
            w += width-int(size[1])
            h += height-int(size[2])
        assert 'data-test="passed"' in result.stdout, (result.stdout.partition('<body')[2][:400],result.stderr[-700:])
        login = '''<script>
try{
 const key = value=>[...keys.querySelectorAll('button')].find(b=>b.textContent===value).click()
 key('a');key('Shift');key('B');key('Space');key('Delete')
 if(field.value==='aB'&&document.documentElement.scrollHeight<=innerHeight) document.body.dataset.test='passed'
}catch(e){document.body.dataset.error=e.message}
</script>'''
        file.write_text(Path('touch-login.html').read_text().replace('__ERROR__','<p>Sign-in failed.</p>').replace('</html>',login+'</html>'))
        login_result = subprocess.run(result.args,timeout=35,capture_output=True,text=True)
        assert 'data-test="passed"' in login_result.stdout,login_result.stdout.partition('<body')[2][:350]
        print('Touch passed',width,height)
