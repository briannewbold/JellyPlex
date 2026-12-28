import base64, json, os, re, subprocess, urllib.parse, urllib.request
from pathlib import Path

home = Path.home()
state = home/'.local/state/jellyplex'
cache = state/'approved-titles.json'
def clean(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' - ', s).strip(' .')

def tmdb(query, minutes):
    def get(route):
        req = urllib.request.Request('https://api.themoviedb.org/3/'+route,
            headers={'Authorization':'Bearer '+os.environ['TMDB_TOKEN']})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)
    hits = get('search/movie?'+urllib.parse.urlencode({'query':query}))['results']
    matches = []
    for hit in hits[:4]:
        year = hit.get('release_date','')[:4]
        if year and abs((get('movie/'+str(hit['id'])).get('runtime') or 0)-minutes)<=3:
            matches.append(clean(hit['title'])+' ('+year+')')
    if len(matches)==1:
        return matches[0]
    if matches:
        print('  Ambiguous:', ', '.join(matches))

def vision(path, minutes, model):
    images = []
    for fraction in (.04,.35,.96):
        data = subprocess.check_output(['ffmpeg','-nostdin','-v','error','-ss',
            str(minutes*60*fraction),'-i',str(path),'-frames:v','1','-vf','scale=640:-2',
            '-f','image2pipe','-vcodec','mjpeg','-'],timeout=40)
        if data:
            images.append(base64.b64encode(data).decode())
    if not images:
        return ''
    body = dict(model=model, images=images, stream=False,
        prompt='Identify the film from these frames. Reply only with its English title without year, or UNKNOWN.')
    req = urllib.request.Request('http://127.0.0.1:11434/api/generate',
        json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=180) as r:
        title = json.load(r)['response'].strip()
    return title if len(title)<120 and 'unknown' not in title.lower() else ''

def transfer_title(src, fallback):
    """Resolve a single feature. Never use an unconfirmed filename hint alone."""
    info = json.loads(subprocess.check_output([
        'ffprobe','-v','error','-show_entries','format=duration:format_tags=title',
        '-of','json',str(src)],timeout=30))['format']
    minutes = float(info['duration'])/60
    embedded = info.get('tags',{}).get('title','').strip()
    key = fallback.stem.casefold()
    if re.search(r' \(\d{4}\)$',key):
        return fallback.stem,'already dated'
    approved = json.loads(cache.read_text()) if cache.exists() else {}
    prior = approved.get(key)
    if prior and not re.fullmatch(r'(?:title|s\d+_t|t)\d+',key):
        if abs(prior[1]-minutes)<1:
            return prior[0], 'approved title and runtime'
        return '', 'runtime differs from approved copy'
    if os.getenv('TMDB_TOKEN'):
        query = embedded or fallback.stem.replace('_',' ')
        match = tmdb(query, minutes)
        if match:
            normalize = lambda s: re.sub(r'[\W_]+','',s.casefold())
            if normalize(match[:-7]) == normalize(query):
                return match,'TMDB title and runtime'
            return '', 'check possible match '+match
    model = os.getenv('MAKEMKV_VISION_MODEL')
    if model:
        guess = vision(src,minutes,model)
        if guess:
            return '', 'check visual suggestion '+clean(guess)
    return '', 'unconfirmed title'
