"""Third look: schools on the WMT system, and three with custom sites."""
import json, re, urllib.request, urllib.error
S = json.load(open('scripts/school_sites.json')); prev = json.load(open('scripts/sitecheck2.json'))
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
def get(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/json'})
        with urllib.request.urlopen(req, timeout=25) as res:
            return res.status, res.geturl(), res.read(4_000_000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, url, ''
    except Exception as e: return 0, url, ''
def look(h):
    return {'AB': bool(re.search(r'>\s*AB\s*<|"AB"|atBats|at_bats|"ab"', h)), 'ERA': bool(re.search(r'>\s*ERA\s*<|"ERA"|"era"', h)),
            'IP': bool(re.search(r'>\s*IP\s*<|"IP"|innings', h)), 'names': len(re.findall(r'player', h, re.I)),
            'api': sorted(set(re.findall(r'https?://api[a-z0-9.-]*\.[a-z]+/[^"\'\s<>\\]{0,90}', h)))[:8]}
out = {}
for tid, v in prev.items():
    if tid in ('ou', 'uwg', 'semo', 'ccsu'): continue
    site = S[tid]; r = {'site': site, 'tries': []}
    links = set(); box = None
    for t in v['tries']:
        for a in t.get('apis', []):
            if 'wmt.games/' in a and '/stats/season/' in a: links.add(a)
        for b in t.get('boxscore_links', []):
            if re.fullmatch(r'/boxscore/\d+', b) and not box: box = b
    urls = sorted(links)[:2]
    if box: urls.append(f'https://{site}{box}')
    if tid in ('ark', 'gt', 'lsu', 'iowa', 'mia', 'unm', 'uva', 'van'):
        urls += [f'https://{site}/sports/baseball/stats/season/2026-2026', f'https://{site}/sport/m-basebl/stats/', f'https://{site}/sports/m-basebl/stats/2025-26/', f'https://{site}/sports/baseball/schedule', f'https://{site}/sports/baseball/stats/season/2026/']
    for u in urls:
        st, fin, h = get(u); x = {'url': u, 'status': st, 'final': fin, 'size': len(h)}
        if st == 200:
            x.update(look(h))
            x['box'] = sorted(set(re.findall(r'/boxscore/\d+', h)))[:2]
        r['tries'].append(x)
    out[tid] = r
json.dump(out, open('scripts/sitecheck3.json', 'w'), indent=1)
