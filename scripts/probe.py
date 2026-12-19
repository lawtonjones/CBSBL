"""Read-only samples for building the stats readers."""
import os, urllib.request, urllib.error
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
os.makedirs('../probe', exist_ok=True)
for k, u in {
  'sa_ucsb': 'https://ucsbgauchos.com/sports/baseball/stats/2026',
  'sa_ou': 'https://soonersports.com/sports/baseball/stats/2026',
  'sa_box': 'https://soonersports.com/sports/baseball/stats/2026/alabama/boxscore/15392',
  'espn_sum': 'https://site.api.espn.com/apis/site/v2/sports/baseball/college-baseball/summary?event=401869556',
  'espn_sum2': 'https://site.api.espn.com/apis/site/v2/sports/baseball/college-baseball/summary?event=401873832',
}.items():
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=30) as r:
            st, h = r.status, r.read(9_000_000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: st, h = e.code, ''
    except Exception as e: st, h = 0, str(e)
    open(f'../probe/{k}.html', 'w').write(f'<!-- {st} {u} -->\n' + h)
