"""Second look at the schools the first check could not read: other page layouts."""
import json, re, urllib.request, urllib.error
S = json.load(open('scripts/school_sites.json')); IDS = json.load(open('scripts/recheck_ids.json'))
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
def get(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/json'})
        with urllib.request.urlopen(req, timeout=25) as res:
            return res.status, res.geturl(), res.read(4_000_000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, url, ''
    except Exception as e: return 0, url, type(e).__name__ + ' ' + str(e)[:120]
out = {}
for tid in IDS:
    site = S[tid]; tries = []
    for path in ['/sports/baseball/stats/2026', '/sports/baseball/stats/season/2026', '/sports/baseball/stats', '/sports/baseball/schedule/2026', '/sports/baseball/schedule/season/2026']:
        st, fin, h = get(f'https://{site}{path}')
        info = {'path': path, 'status': st, 'final': fin, 'size': len(h)}
        if st == 200:
            info['apis'] = sorted(set(re.findall(r'https?://[a-z0-9.-]*(?:wmt|statbroadcast|sidearmstats|presto)[a-z0-9.-]*\.[a-z]+[^"\'\s<>]{0,80}', h)))[:12]
            info['boxscore_links'] = sorted(set(re.findall(r'[^"\'\s<>]*box[-_]?score[^"\'\s<>]{0,60}', h)))[:6]
            info['has_era'] = bool(re.search(r'\bERA\b', h)); info['has_ab'] = bool(re.search(r'>\s*AB\s*<|"ab"|atBats|at_bats', h))
            info['json_keys'] = sorted(set(re.findall(r'"(at_bats|atBats|earned_runs|earnedRuns|innings_pitched|inningsPitched|batting_average|player_stats|statistics)"', h)))
        if st == 0: info['err'] = h
        tries.append(info)
    out[tid] = {'site': site, 'tries': tries}
json.dump(out, open('scripts/sitecheck2.json', 'w'), indent=1)
