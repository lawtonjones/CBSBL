"""One-off check: can the update job read each school's baseball stats page?

Visits https://<site>/sports/baseball/stats/2026 once per school, slowly, and
records what happened. It never tries to get past a block or a bot check.
Writes scripts/sitecheck.json.
"""
import json, re, time, urllib.request, urllib.error, concurrent.futures as cf

SITES = json.load(open('scripts/school_sites.json'))
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
BLOCK = re.compile(r'just a moment|cf-chl|challenge-platform|access denied|captcha|incapsula|request unsuccessful|attention required|bot detection|perimeterx|px-captcha|datadome', re.I)

def check(tid, site):
    url = f'https://{site}/sports/baseball/stats/2026'
    r = {'id': tid, 'site': site, 'url': url}
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html'})
        with urllib.request.urlopen(req, timeout=25) as res:
            html = res.read(3_000_000).decode('utf-8', 'replace')
            r['status'] = res.status
            r['final'] = res.geturl()
    except urllib.error.HTTPError as e:
        r['status'] = e.code
        try: html = e.read(200_000).decode('utf-8', 'replace')
        except Exception: html = ''
    except Exception as e:
        r['status'] = 0; r['error'] = type(e).__name__ + ': ' + str(e)[:160]; html = ''
    low = html.lower()
    r['size'] = len(html)
    r['platform'] = ('sidearm' if 'sidearm' in low else 'presto' if 'presto' in low else
                     'wmt' if 'wmt' in low else 'other' if html else '')
    r['batting'] = bool(re.search(r'individual[-_ ]?overall[-_ ]?batting|>\s*AB\s*<', html))
    r['pitching'] = bool(re.search(r'individual[-_ ]?overall[-_ ]?pitching|>\s*ERA\s*<', html))
    r['boxscores'] = len(set(re.findall(r'/boxscore/\d+', html)))
    blocked = r['status'] in (401, 403, 429, 503) or (BLOCK.search(html[:20000]) and not r['batting'])
    if r['status'] == 0 and 'Name or service' in r.get('error', ''): verdict = 'wrong address'
    elif r['status'] == 0: verdict = 'no answer'
    elif blocked: verdict = 'blocked'
    elif r['status'] == 404: verdict = 'page not found'
    elif r['status'] == 200 and r['batting']: verdict = 'readable'
    elif r['status'] == 200: verdict = 'loads, no stats found'
    else: verdict = f"error {r['status']}"
    r['verdict'] = verdict
    return r

out = []
with cf.ThreadPoolExecutor(6) as ex:
    futs = []
    for tid, site in SITES.items():
        futs.append(ex.submit(check, tid, site)); time.sleep(0.3)
    for f in futs: out.append(f.result())
out.sort(key=lambda r: (r['verdict'], r['id']))
json.dump(out, open('scripts/sitecheck.json', 'w'), indent=1)
from collections import Counter
print(Counter(r['verdict'] for r in out))
