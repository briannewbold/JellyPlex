import re

TITLES = {}

def movie_name(folder):
    base, suffix = re.fullmatch(r"(.+?)( \(\d+\))?", folder).groups()
    words = base.replace("_", " ").split()
    for i, word in enumerate(words):
        if not word.isupper() or any(c.isdigit() for c in word):
            continue
        if word in {"DVD", "HD", "UHD", "IMAX", "USA", "UK", "TV"} or re.fullmatch("[IVX]+", word):
            continue
        if i and i < len(words)-1 and word in {"A","AN","THE","AND","OR","OF","IN","ON","TO","FOR","AT","BY","WITH"}:
            words[i] = word.lower()
        else:
            words[i] = word.capitalize()
    title = TITLES.get(base, " ".join(words).strip(" .") or "Disc")
    return title + (suffix or "") + ".mkv"
