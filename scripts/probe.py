import os, urllib.request, urllib.error, re
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
U = {
 'wmtgames_miz': 'https://wmt.games/mutigers/stats/season/614669',
 'box_aub': 'https://auburntigers.com/boxscore/30294',
 'stats_aub': 'https://auburntigers.com/sports/baseball/stats/season/2026',
 'ark_stats': 'https://arkansasrazorbacks.com/sport/m-basebl/stats/',
 'lsu_sched': 'https://lsusports.net/sports/bsb/schedule',
 'lsu_stats': 'https://lsusports.net/sports/bsb/stats',
 'gt_home': 'https://ramblinwreck.com/sports/m-basebl/',
 'gt_home2': 'https://ramblinwreck.com/sports/baseball/',
 'sc_box': 'https://gamecocksonline.com/boxscore/base-at-wofford-2-17-26/',
 'sc_sched': 'https://gamecocksonline.com/sports/baseball/schedule/season/2026',
 'uk_sched': 'https://ukathletics.com/sports/baseball/schedule/season/2026',
 'iowa_stats': 'https://hawkeyesports.com/sports/baseball/stats',
 'mia_stats': 'https://miamihurricanes.com/sports/baseball/stats',
 'uva_stats': 'https://virginiasports.com/sports/baseball/stats',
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
