import json, os, re, urllib.request, urllib.error
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=30) as r:
            return r.status, r.geturl(), r.read(8_000_000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, u, ''
    except Exception as e: return 0, u, ''
os.makedirs('../probe', exist_ok=True)
def save(k, u):
    st, fin, h = get(u); open(f'../probe/{k}.html', 'w').write(f'<!-- {st} {fin} -->\n' + h); return h
save('js_season', 'https://wmt.games/new-wmt-games/E-ABnxhi.js')
for k, u in {
  'van_s1': 'https://vucommodores.com/sports/baseball/schedule', 'van_st': 'https://vucommodores.com/sports/baseball/stats/season/2025-26',
  'ark_s1': 'https://arkansasrazorbacks.com/sports/m-basebl/schedule', 'clem_s1': 'https://clemsontigers.com/sports/baseball/schedule/season/2026',
  'nd_s1': 'https://fightingirish.com/sports/baseball/schedule', 'mia_s1': 'https://miamihurricanes.com/sports/baseball/schedule',
  'mia_st': 'https://miamihurricanes.com/sports/baseball/stats/season/2025-26', 'uva_s1': 'https://virginiasports.com/sports/baseball/schedule',
  'uva_st': 'https://virginiasports.com/sports/baseball/stats/season/2025-26', 'gt_s1': 'https://ramblinwreck.com/sports/m-basebl/schedule',
  'gt_st': 'https://ramblinwreck.com/sports/m-basebl/stats', 'iowa_s1': 'https://hawkeyesports.com/sports/baseball/schedule',
  'iowa_st': 'https://hawkeyesports.com/sports/baseball/stats/season/2025-26', 'byu_box': 'https://byucougars.com/boxscore/24421',
}.items(): save(k, u)
