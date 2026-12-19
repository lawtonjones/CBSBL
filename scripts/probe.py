"""Read-only follow-up: find last season's schedule page (box score links) for Clemson and Notre Dame."""
import json, re, urllib.request, urllib.error
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=30) as r:
            return r.status, r.geturl(), r.read(8_000_000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, u, ''
    except Exception: return 0, u, ''
out = {}
for site in ['clemsontigers.com', 'fightingirish.com']:
    res = []
    for p in ['/sports/baseball/schedule/season/2025-26/', '/sports/baseball/schedule/season/2025-2026', '/sports/baseball/schedule/season/2025',
              '/sports/baseball/schedule/2025-26', '/sports/baseball/schedule/2026', '/sports/baseball/schedule?season=2025-26',
              '/sports/baseball/stats/season/2025-26', '/sports/baseball/schedule/season/2026-baseball', '/sports/baseball/schedule/season/2026/']:
        st, fin, h = get(f'https://{site}{p}'); hh = h.replace('\\u002F', '/')
        res.append({'path': p, 'status': st, 'final': fin, 'title': (re.findall(r'<title>([^<]{0,80})', h) or [''])[0],
                    'box': sorted(set(re.findall(r'/boxscore/\d+', hh)))[:3], 'match': sorted(set(re.findall(r'wmt\.games/[a-z0-9-]+/stats/match/(?:full/)?\d+', hh)))[:3],
                    'seasons': sorted(set(re.findall(r'schedule/season/[a-z0-9-]+', hh)))[:8]})
    out[site] = res
json.dump(out, open('../probe/test3.json', 'w'), indent=1)
