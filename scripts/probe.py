"""Test reading hitting and pitching for the big-conference schools on WMT, plus SC and UK PDFs."""
import json, re, io, subprocess, urllib.request, urllib.error, html as H
from nuxt import load
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
def get(u, binary=False):
    try:
        req = urllib.request.Request(u, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            b = r.read(8_000_000); return r.status, r.geturl(), (b if binary else b.decode('utf-8', 'replace'))
    except urllib.error.HTTPError as e: return e.code, u, b'' if binary else ''
    except Exception as e: return 0, u, b'' if binary else ''
S = json.load(open('school_sites.json'))
WMT = {'aub':0,'miz':0,'tamu':0,'van':0,'ark':'/sports/m-basebl','lsu':'/sports/bsb','clem':0,'mia':0,'nd':0,'stan':0,'uva':0,'vt':0,'gt':'/sports/m-basebl',
       'iowa':0,'neb':0,'nu':0,'psu':0,'pur':0,'ucla':0,'asu':0,'byu':0,'cin':0,'ucf':0}
out = {}
for tid, base in WMT.items():
    site = S[tid]; base = base or '/sports/baseball'; r = {'site': site}
    # 1) the 2025-26 baseball season on wmt.games, from the school's stats page
    links = set()
    for p in ['/stats/season/2026', '/stats']:
        st, fin, h = get(f'https://{site}{base}{p}')
        links |= set(re.findall(r'wmt\.games/([a-z0-9-]+)/stats/season/(\d+)', h.replace('\\u002F', '/')))
    season = None
    for slug, sid in sorted(links, key=lambda x: -int(x[1])):
        st, fin, h = get(f'https://wmt.games/{slug}/stats/season/{sid}')
        if st == 200 and 'MBA' in h[:3000] and '2025-26' in h[:3000]:
            season = (slug, sid, h); break
    if season:
        D = load(season[2]); ts = D['data'][f'team-season-{season[1]}']
        bat = ts['tabs'][0]['children'][0]['children'][0]['tables'][0]
        r['season'] = f'wmt.games/{season[0]}/stats/season/{season[1]}'; r['record'] = f"{ts['team']['wins']}-{ts['team']['losses']}"
        r['hitters'] = len(bat['body']); r['hit_cols'] = [c.get('title') for c in bat['head']]
    # 2) a box score: schedule page -> school box score -> wmt.games full box score
    box = None
    for p in ['/schedule/season/2026', '/schedule/2026', '/schedule']:
        st, fin, h = get(f'https://{site}{base}{p}')
        ids = re.findall(r'/boxscore/(\d+)', h)
        if ids: box = f'https://{site}/boxscore/{ids[-1]}'; r['games_listed'] = len(set(ids)); break
    if box:
        st, fin, h = get(box)
        m = re.search(r'wmt\.games(?:/|\\u002F)([a-z0-9-]+)(?:/|\\u002F)stats(?:/|\\u002F)match(?:/|\\u002F)(?:full(?:/|\\u002F))?(\d+)', h)
        if m:
            st, fin, h = get(f'https://wmt.games/{m.group(1)}/stats/match/full/{m.group(2)}')
            try:
                D = load(h); k = [x for x in D['data'] if x.startswith('match-full')][0]
                t = D['data'][k]['tabs'][0]['tables']
                r['box'] = f'wmt.games/{m.group(1)}/stats/match/full/{m.group(2)}'
                r['box_tables'] = [(x.get('title'), len(x.get('body') or [])) for x in t]
                pit = [x for x in t if [c.get('title') for c in x['head']][:2] == ['Player', 'IP']]
                r['pitchers_in_box'] = sum(len(x['body']) for x in pit)
                r['sample_pitcher'] = [c.get('value') for c in pit[0]['body'][0]][:7] if pit else None
                notes = [x for x in t if x.get('title') in ('',) and len(x.get('body') or []) < 8]
                r['notes_sample'] = [[c.get('value') for c in row] for row in (notes[0]['body'][:3] if notes else [])]
            except Exception as e: r['box_err'] = repr(e)[:200]
    out[tid] = r
# SC and UK: PDFs
subprocess.run(['sudo', 'apt-get', 'install', '-y', '-qq', 'poppler-utils'], capture_output=True)
for tid, page in [('sc', 'https://gamecocksonline.com/sports/baseball/schedule/season/2026/'), ('uk', 'https://ukathletics.com/sports/baseball/schedule/season/2026/')]:
    st, fin, h = get(page); pdfs = sorted(set(re.findall(r'https://storage\.googleapis\.com/[^"\'\s<>]+\.pdf', h.replace('\\/', '/'))))
    games = [u for u in pdfs if re.search(r'/2026/0[2-6]/', u) and re.search(r'box|sc-\d+|_g\d|-g\d|dh', u)]
    seas = [u for u in pdfs if 'seasonstats' in u]
    r = {'game_pdfs': len(games)}
    for label, u in [('game', games[-1] if games else None), ('season', seas[-1] if seas else None)]:
        if not u: continue
        st, fin, b = get(u, True); open('/tmp/x.pdf', 'wb').write(b)
        txt = subprocess.run(['pdftotext', '-layout', '/tmp/x.pdf', '-'], capture_output=True, text=True).stdout
        r[label] = {'url': u, 'status': st, 'chars': len(txt), 'has_IP': ' IP ' in txt or 'IP  ' in txt, 'has_AB': ' AB ' in txt, 'excerpt': txt[:1800]}
    out[tid] = r
json.dump(out, open('../probe/test.json', 'w'), indent=1)
