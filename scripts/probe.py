import os, urllib.request, urllib.error, re
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
U = {
 'wmt_matchfull': 'https://wmt.games/auburn/stats/match/full/6493984',
 'wmt_match': 'https://wmt.games/auburn/stats/match/6493984',
 'wmt_js': 'https://wmt.games/new-wmt-games/Cmc0q-yN.js',
 'wmt_pitch1': 'https://wmt.games/mutigers/stats/season/614669/individual/overall/pitching',
 'wmt_pitch2': 'https://wmt.games/mutigers/stats/season/614669?tab=pitching',
}
os.makedirs('probe', exist_ok=True)
for k, u in U.items():
    try:
        req = urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': 'text/html,application/json'})
        with urllib.request.urlopen(req, timeout=30) as r:
            h = r.read(6_000_000).decode('utf-8', 'replace'); st = r.status; fin = r.geturl()
    except urllib.error.HTTPError as e: h, st, fin = '', e.code, u
    except Exception as e: h, st, fin = str(e), 0, u
    open(f'probe/{k}.html', 'w').write(f'<!-- {st} {fin} -->\n' + h)
