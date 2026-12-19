"""Read-only test, public pages only: each school's season hitting page plus one full box score."""
import json, re, subprocess, urllib.request, urllib.error
from nuxt import load
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
def get(u, binary=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=30) as r:
            b = r.read(8_000_000); return r.status, (b if binary else b.decode('utf-8', 'replace'))
    except urllib.error.HTTPError as e: return e.code, b'' if binary else ''
    except Exception: return 0, b'' if binary else ''
S = json.load(open('school_sites.json'))
BASE = {'ark': '/sports/m-basebl', 'gt': '/sports/m-basebl', 'lsu': '/sports/bsb'}
IDS = ['aub','miz','tamu','van','ark','lsu','clem','mia','nd','stan','uva','vt','gt','iowa','neb','nu','psu','pur','ucla','asu','byu','cin','ucf',
       'lmu','sdsu','sjsu','utsa','wsu','odu','lr','sea','unm']
hd = lambda t: [c.get('title') or c.get('label') for c in t.get('head') or []]
out = {}
for tid in IDS:
    site, base = S[tid], BASE.get(tid, '/sports/baseball'); r = {}
    links = set()
    for p in ['/stats/season/2025-26', '/stats/season/2026', '/stats']:
        st, h = get(f'https://{site}{base}{p}')
        links |= set(re.findall(r'wmt\.games/([a-z0-9-]+)/stats/season/(\d+)', h.replace('\\u002F', '/')))
    for slug, sid in sorted(links, key=lambda x: -int(x[1])):
        st, h = get(f'https://wmt.games/{slug}/stats/season/{sid}')
        if st == 200 and 'MBA' in h[:3000] and '2025-26' in h[:3000]:
            try:
                ts = load(h)['data'][f'team-season-{sid}']; bat = ts['tabs'][0]['children'][0]['children'][0]['tables'][0]
                r['record'] = f"{ts['team']['wins']}-{ts['team']['losses']}"; r['hitters'] = len(bat['body']); r['hit_cols'] = len(hd(bat))
            except Exception as e: r['season_err'] = repr(e)[:120]
            break
    ids = []
    for p in ['/schedule/season/2025-26', '/schedule/season/2026', '/schedule/2026']:
        st, h = get(f'https://{site}{base}{p}')
        ids = sorted(set(re.findall(r'/boxscore/(\d+)', h)), key=int)
        if ids: r['box_links'] = len(ids); break
    for bid in ids[-3:][::-1]:
        st, h = get(f'https://{site}/boxscore/{bid}')
        m = re.search(r'wmt\.games/([a-z0-9-]+)/stats/match/(?:full/)?(\d+)', h.replace('\\u002F', '/'))
        if not m: continue
        st, h = get(f'https://wmt.games/{m.group(1)}/stats/match/full/{m.group(2)}')
        try:
            D = load(h); k = [x for x in D['data'] if x.startswith('match-full')][0]; t = D['data'][k]['tabs'][0]['tables']
            pit = [x for x in t if hd(x)[:2] == ['Player', 'IP']]; hit = [x for x in t if hd(x)[:3] == ['Pos', 'Player', 'AB']]
            r['box_pitchers'] = sum(len(x['body']) for x in pit); r['box_hitters'] = sum(len(x['body']) for x in hit)
            r['sample'] = [c.get('value') for c in pit[0]['body'][0]][:6] if pit else None
            break
        except Exception as e: r['box_err'] = repr(e)[:120]
    out[tid] = r
# South Carolina: one game PDF, as text
subprocess.run(['sudo', 'apt-get', 'install', '-y', '-qq', 'poppler-utils'], capture_output=True)
st, h = get('https://gamecocksonline.com/sports/baseball/schedule/season/2026/')
pdfs = sorted(set(re.findall(r'https://storage\.googleapis\.com/[^"\'\s<>]+/2026/0[3-5]/[^"\'\s<>]+sc-\d+\.pdf', h.replace('\\/', '/'))))
if pdfs:
    st, b = get(pdfs[-1], True); open('/tmp/x.pdf', 'wb').write(b)
    out['sc'] = {'pdfs': len(pdfs), 'url': pdfs[-1], 'text': subprocess.run(['pdftotext', '-layout', '/tmp/x.pdf', '-'], capture_output=True, text=True).stdout[:5000]}
json.dump(out, open('../probe/test2.json', 'w'), indent=1)
