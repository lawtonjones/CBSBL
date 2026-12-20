"""CBSBL overnight official stats (runs on GitHub Actions once a night).

For every team it reads the school's own public season stats page and saves the
official season totals for each player on the roster:
  - most schools: the season stats page on the school site (two page layouts)
  - schools on the WMT stats site: season hitting from their wmt.games season page,
    pitching added up from each game's public full box score
Then it rebuilds each player's displayed totals (official totals plus any ESPN
games played since) with combine() in live_stats.py.

Usage: python scripts/official.py [--force] [team ids...]
"""
import json, re, sys, time
from datetime import datetime, timedelta, timezone
from html import unescape
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
from stats_lib import *
from nuxt import load as nuxt_load
from bs4 import BeautifulSoup

BASE = {'ark': '/sports/m-basebl', 'gt': '/sports/m-basebl', 'lsu': '/sports/bsb'}
PAUSE = 1.0
def wait(): time.sleep(PAUSE)
def today_pt(): return datetime.now(timezone(timedelta(hours=-8))).date().isoformat()
def label(season): return f'{season - 1}-{str(season)[2:]}'          # 2027 -> "2026-27"
def mdy(s):
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s or '')
    return f'{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}' if m else None

# ---------- school site, newer layout (data inside the page) ----------
def sidearm_new(html):
    D = nuxt_load(html)
    try: cs = D['pinia']['statsSeason']['cumulativeStats']
    except Exception: return None
    if not cs: return None
    C = list(cs.values())[0]
    ind = (C.get('overallIndividualStats') or {}).get('individualStats') or {}
    bat, pit = [], []
    for r in ind.get('individualHittingStats') or []:
        if r.get('isAFooterStat') or not r.get('playerName'): continue
        sba = n(r.get('stolenBasesAttemps')); sb = n(r.get('stolenBases'))
        bat.append((r['playerName'], r.get('playerUniform'), {'G': n(r.get('gamesPlayed')), 'GS': n(r.get('gamesStarted')), 'AB': n(r.get('atBats')),
            'R': n(r.get('runs')), 'H': n(r.get('hits')), '2B': n(r.get('doubles')), '3B': n(r.get('triples')), 'HR': n(r.get('homeRuns')),
            'RBI': n(r.get('runsBattedIn')), 'BB': n(r.get('walks')), 'K': n(r.get('strikeouts')), 'HBP': n(r.get('hitByPitch')),
            'SB': sb, 'CS': n(r.get('caughtStealing')) or max(sba - sb, 0), 'SF': n(r.get('sacrificeFlies')), 'SH': n(r.get('sacrificeHits'))}))
    for r in ind.get('individualPitchingStats') or []:
        if r.get('isAFooterStat') or not r.get('playerName'): continue
        pit.append((r['playerName'], r.get('playerUniform'), {'APP': n(r.get('appearances')), 'GS': n(r.get('gamesStarted')), 'W': n(r.get('wins')),
            'L': n(r.get('losses')), 'SV': n(r.get('saves')), 'outs': ip_outs(r.get('inningsPitched')), 'H': n(r.get('hitsAllowed')),
            'R': n(r.get('runsAllowed')), 'ER': n(r.get('earnedRunsAllowed')), 'BB': n(r.get('walksAllowed')), 'K': n(r.get('strikeouts')),
            'HR': n(r.get('homeRunsAllowed')), 'HBP': n(r.get('hitBatters')), 'WP': n(r.get('wildPitches'))}))
    games = [g for g in ((C.get('gameByGameStats') or {}).get('ourGameByGameStats') or []) if not g.get('isAFooterStat') and g.get('date')]
    last = max((mdy(g['date']) for g in games if mdy(g['date'])), default=None)
    return {'bat': bat, 'pit': pit, 'games': len(games), 'last': last, 'kind': 'school'}

# ---------- school site, older layout (HTML tables) ----------
def cells(tr): return [c.get_text(' ', strip=True) for c in tr.find_all(['td', 'th'])]
def table(soup, sid):
    sec = soup.find(id=sid)
    t = sec and sec.find('table')
    if not t or not t.find('thead') or not t.find('tbody'): return None, []
    return [th.get_text(' ', strip=True) for th in t.find('thead').find_all('th')], [cells(tr) for tr in t.find('tbody').find_all('tr')]
def sidearm_old(html):
    s = BeautifulSoup(html, 'html.parser')
    hd, rows = table(s, 'individual-overall-batting')
    if not hd: return None
    def nm(x):  # "Kelly, Rowan 3 Kelly, Rowan" -> "Kelly, Rowan"
        m = re.match(r'(.+?)\s+\d+\s+\1$', x); return m.group(1) if m else x
    bat, pit = [], []
    for r in rows:
        c = dict(zip(hd, r))
        if not c.get('Player') or c.get('#', '').lower().startswith('total') or 'Totals' in c.get('Player', ''): continue
        gp, _, gs = (c.get('GP-GS') or '0-0').partition('-'); sb, _, att = (c.get('SB-ATT') or '0-0').partition('-')
        bat.append((nm(c['Player']), c.get('#'), {'G': n(gp), 'GS': n(gs), 'AB': n(c.get('AB')), 'R': n(c.get('R')), 'H': n(c.get('H')),
            '2B': n(c.get('2B')), '3B': n(c.get('3B')), 'HR': n(c.get('HR')), 'RBI': n(c.get('RBI')), 'BB': n(c.get('BB')), 'K': n(c.get('SO')),
            'HBP': n(c.get('HBP')), 'SB': n(sb), 'CS': max(n(att) - n(sb), 0), 'SF': n(c.get('SF')), 'SH': n(c.get('SH'))}))
    hd, rows = table(s, 'individual-overall-pitching')
    for r in rows if hd else []:
        c = dict(zip(hd, r))
        if not c.get('Player') or 'Totals' in c.get('Player', ''): continue
        w, _, l = (c.get('W-L') or '0-0').partition('-'); app, _, gs = (c.get('APP-GS') or '0-0').partition('-')
        pit.append((nm(c['Player']), c.get('#'), {'APP': n(app), 'GS': n(gs), 'W': n(w), 'L': n(l), 'SV': n(c.get('SV')),
            'outs': ip_outs(c.get('IP')), 'H': n(c.get('H')), 'R': n(c.get('R')), 'ER': n(c.get('ER')), 'BB': n(c.get('BB')),
            'K': n(c.get('SO')), 'HR': n(c.get('HR')), 'HBP': n(c.get('HBP')), 'WP': n(c.get('WP'))}))
    hd, rows = table(s, 'game-batting')
    dates = [mdy(r[0]) for r in rows if r and mdy(r[0])] if hd else []
    return {'bat': bat, 'pit': pit, 'games': len(dates), 'last': max(dates, default=None), 'kind': 'school'}

# ---------- any other page with plain stats tables ----------
def plain_tables(html):
    soup = BeautifulSoup(html, 'html.parser')
    bat_t = pit_t = None
    for t in soup.find_all('table'):
        hd = [th.get_text(' ', strip=True) for th in (t.find('thead') or t).find_all('th')][:30]
        if not bat_t and 'AB' in hd and 'AVG' in hd and any(h in hd for h in ('Player', 'Name')): bat_t = (t, hd)
        if not pit_t and 'IP' in hd and 'ERA' in hd and any(h in hd for h in ('Player', 'Name')): pit_t = (t, hd)
    if not bat_t: return None
    fake = '<div id="individual-overall-batting">' + str(bat_t[0]) + '</div>' + ('<div id="individual-overall-pitching">' + str(pit_t[0]) + '</div>' if pit_t else '')
    r = sidearm_old(fake.replace('>Name<', '>Player<'))
    return r

# ---------- season stats PDF (schools whose site has no stats page, like South Carolina) ----------
NUM = r'(\.\d{3}|\d\.\d{3})'
BAT_RE = re.compile(r'^\s*(\d+)?\s*([A-Za-z][A-Za-z .\'\-,]+?)\s+' + NUM + r'\s+(\d+)-(\d+)\s+' + r'(\d+)\s+' * 8 + NUM + r'\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+' + NUM + r'\s+(\d+)\s+(\d+)\s+(\d+)-(\d+)')
PIT_RE = re.compile(r'^\s*(\d+)?\s*([A-Za-z][A-Za-z .\'\-,]+?)\s+(\d+\.\d{2}|-+|INF)\s+(\d+)-(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)(?:/(\d+))?\s+(\d+)\s+(\d+\.\d)\s+' + r'(\d+)\s+' * 8 + NUM + r'\s+(\d+)\s+(\d+)')
def season_pdf(site, base, season):
    import subprocess, tempfile, urllib.request
    pdfs = []
    for p in [f'/schedule/season/{season}/', f'/schedule/season/{season}', '/schedule', '/stats']:
        st, h = get(f'https://{site}{base}{p}'); wait()
        pdfs += re.findall(r'https://[^"\'\s<>]+seasonstats[^"\'\s<>]*\.pdf', h.replace('\\/', '/'))
        if pdfs: break
    pdfs = sorted(set(u for u in pdfs if f'/{season}/' in u))
    if not pdfs: return None
    url = pdfs[-1]
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=60) as r: data = r.read(20_000_000)
    except Exception: return None
    f = tempfile.NamedTemporaryFile(suffix='.pdf', delete=False); f.write(data); f.close()
    txt = subprocess.run(['pdftotext', '-layout', f.name, '-'], capture_output=True, text=True).stdout
    # the first batting and pitching tables are the overall ones
    bi = txt.find(' avg '); pi = txt.find(' era ')
    if bi < 0: return None
    bat_txt = txt[bi:pi if pi > bi else None]; pit_txt = txt[pi:] if pi > 0 else ''
    nxt = pit_txt.find(' avg ', 10)
    if nxt > 0: pit_txt = pit_txt[:nxt]
    bat, pit = [], []
    for line in bat_txt.splitlines():
        m = BAT_RE.match(line)
        if not m or m.group(2).strip().lower().startswith(('totals', 'opponents')): continue
        g = m.groups()
        bat.append((g[1].strip(), g[0], {'G': n(g[3]), 'GS': n(g[4]), 'AB': n(g[5]), 'R': n(g[6]), 'H': n(g[7]), '2B': n(g[8]), '3B': n(g[9]),
                    'HR': n(g[10]), 'RBI': n(g[11]), 'BB': n(g[14]), 'HBP': n(g[15]), 'K': n(g[16]), 'SF': n(g[19]), 'SH': n(g[20]),
                    'SB': n(g[21]), 'CS': max(n(g[22]) - n(g[21]), 0)}))
    for line in pit_txt.splitlines():
        m = PIT_RE.match(line)
        if not m or m.group(2).strip().lower().startswith(('totals', 'opponents')): continue
        g = m.groups()
        pit.append((g[1].strip(), g[0], {'W': n(g[3]), 'L': n(g[4]), 'APP': n(g[5]), 'GS': n(g[6]), 'SV': n(g[10]), 'outs': ip_outs(g[11]),
                    'H': n(g[12]), 'R': n(g[13]), 'ER': n(g[14]), 'BB': n(g[15]), 'K': n(g[16]), 'HR': n(g[19]), 'WP': n(g[21]), 'HBP': n(g[22])}))
    rec = re.search(r'[Oo]verall[^0-9]{0,40}(\d+)-(\d+)', txt) or re.search(r'Record:\s*(\d+)-(\d+)', txt)
    asof = re.search(r'as of ([A-Z][a-z]+ \d{1,2}, \d{4})', txt)
    last = None
    if asof:
        try: last = datetime.strptime(asof.group(1), '%B %d, %Y').date().isoformat()
        except Exception: pass
    if not bat: return None
    return {'bat': bat, 'pit': pit, 'games': (n(rec.group(1)) + n(rec.group(2))) if rec else 0, 'last': last, 'kind': 'pdf'}

# ---------- last resort: add up the season's ESPN box scores ----------
def espn_season(tid, season):
    """Totals from every ESPN box score of the team's season (no triples, sac flies or caught stealing per player)."""
    from live_stats import parse_summary, SUM_URL
    E = load(P('scripts', 'espn_ids.json')); eid = E.get(tid)
    if not eid: return None
    st, txt = get(f'https://site.api.espn.com/apis/site/v2/sports/baseball/college-baseball/teams/{eid}/schedule?season={season}', accept='application/json')
    if st != 200: return None
    evs = [e for e in json.loads(txt).get('events', []) if (((e.get('competitions') or [{}])[0].get('status') or {}).get('type') or {}).get('completed')]
    T = load(P('teams.json')); T = {t['id']: t for t in (T if isinstance(T, list) else list(T.values()))}
    E2O = {str(v): k for k, v in E.items()}
    logs = {}
    for e in evs:
        st, s = get(SUM_URL.format(e['id']), accept='application/json'); time.sleep(0.4)
        if st != 200: continue
        g = parse_summary(json.loads(s), E2O, T).get(tid)
        if g: g['season'] = season; logs[g['ev']] = g
    if not logs: return None
    bat, pit = {}, {}
    for g in logs.values():
        for k, line in g['b'].items(): add(bat.setdefault(k, {}), line, BAT)
        for k, line in g['p'].items(): add(pit.setdefault(k, {}), line, PIT)
    return {'batKeyed': bat, 'pitKeyed': pit, 'games': len(logs), 'last': max(g['d'] for g in logs.values()), 'kind': 'espn', 'log': logs}

# ---------- WMT stats site ----------
def heads(t): return [c.get('title') or c.get('label') for c in t.get('head') or []]
def val(cell): v = cell.get('value'); return '' if v is None else str(v)
def wmt_season(site, base, season):
    links = set()
    for p in [f'/stats/season/{label(season)}', f'/stats/season/{season}', '/stats']:
        st, h = get(f'https://{site}{base}{p}'); wait()
        links |= set(re.findall(r'wmt\.games/([a-z0-9-]+)/stats/season/(\d+)', h.replace('\\u002F', '/')))
    for slug, sid in sorted(links, key=lambda x: -int(x[1]))[:30]:
        st, h = get(f'https://wmt.games/{slug}/stats/season/{sid}'); wait()
        if st != 200 or 'MBA' not in h[:4000] or label(season) not in h[:4000]: continue
        D = nuxt_load(h); ts = D and D['data'].get(f'team-season-{sid}')
        if not ts: continue
        bat = []
        try: t = ts['tabs'][0]['children'][0]['children'][0]['tables'][0]
        except Exception: t = None
        if t:
            hd = heads(t)
            for row in t.get('body') or []:
                c = dict(zip(hd, [val(x) for x in row]))
                name = c.get('Name') or c.get('Player')
                if not name or name.lower() in ('totals', 'total', 'opponents'): continue
                sb, _, att = (c.get('SB-ATT') or '0-0').partition('-')
                bat.append((name, c.get('#'), {'G': n(c.get('GP')), 'GS': n(c.get('GS')), 'AB': n(c.get('AB')), 'R': n(c.get('R')), 'H': n(c.get('H')),
                    '2B': n(c.get('2B')), '3B': n(c.get('3B')), 'HR': n(c.get('HR')), 'RBI': n(c.get('RBI')), 'BB': n(c.get('BB')), 'K': n(c.get('K')),
                    'HBP': n(c.get('HBP')), 'SB': n(sb), 'CS': max(n(att) - n(sb), 0), 'SF': n(c.get('SF')), 'SH': n(c.get('SH'))}))
        tm = ts.get('team') or {}
        return {'slug': slug, 'sid': sid, 'bat': bat, 'games': n(tm.get('wins')) + n(tm.get('losses')) + n(tm.get('ties'))}
    return None

def wmt_boxes(site, base, season, done, roster, limit=80):
    """New full box scores for this team -> {matchId: {d, opp, ha, res, b: {key: line}, p: {key: line}}}"""
    ids = []
    for p in [f'/schedule/season/{label(season)}', f'/schedule/season/{season}', f'/schedule/{season}', '/schedule']:
        st, h = get(f'https://{site}{base}{p}'); wait()
        ids = sorted(set(re.findall(r'/boxscore/(\d+)', h)), key=int)
        if ids: break
    out = {}
    for bid in ids:
        if bid in done or len(out) >= limit: continue
        st, h = get(f'https://{site}/boxscore/{bid}'); wait()
        hh = h.replace('\\u002F', '/')
        m = re.search(r'wmt\.games/([a-z0-9-]+)/stats/match/(?:full/)?(\d+)', hh)
        title = unescape((re.findall(r'<title>([^<]*)', h) or [''])[0])
        tm = re.match(r'Baseball (vs\.?|at) (.+?) (\d{1,2}/\d{1,2}/\d{4})', title)
        if not m:
            if tm and mdy(tm.group(3)) and mdy(tm.group(3)) < today_pt(): done[bid] = None   # played, no stats-site box: don't ask again
            continue
        st, h2 = get(f'https://wmt.games/{m.group(1)}/stats/match/full/{m.group(2)}'); wait()
        D = nuxt_load(h2)
        try:
            k = [x for x in D['data'] if x.startswith('match-full')][0]; tabs = D['data'][k]['tabs'][0]['tables']
        except Exception: continue
        hit = [t for t in tabs if heads(t)[:3] == ['Pos', 'Player', 'AB']]
        pit = [t for t in tabs if heads(t)[:2] == ['Player', 'IP']]
        def ours(ts):  # the table whose names match our roster
            best, sc = None, -1
            for t in ts:
                s = sum(1 for row in t.get('body') or [] if roster.match(re.sub(r'\s*\(.*\)$', '', val(row[1] if heads(t)[0] == 'Pos' else row[0]).strip())))
                if s > sc: best, sc = t, s
            return best if sc > 0 else None
        th, tp = ours(hit), ours(pit)
        g = {'d': mdy(tm.group(3)) if tm else None, 'opp': tm.group(2) if tm else '', 'ha': ('at' if tm and tm.group(1) == 'at' else 'vs'), 'b': {}, 'p': {}}
        if th:
            hd = heads(th)
            for row in th.get('body') or []:
                c = dict(zip(hd, [val(x) for x in row])); kk = roster.match(c.get('Player', '').strip())
                if kk: g['b'][kk] = {'AB': n(c.get('AB')), 'R': n(c.get('R')), 'H': n(c.get('H')), 'RBI': n(c.get('RBI')), 'BB': n(c.get('BB')), 'K': n(c.get('K'))}
        if tp:
            hd = heads(tp)
            for row in tp.get('body') or []:
                c = dict(zip(hd, [val(x) for x in row])); raw = c.get('Player', '').strip()
                dec = re.search(r'\((W|L|S)\b', raw); kk = roster.match(re.sub(r'\s*\(.*\)$', '', raw))
                if kk: g['p'][kk] = {'APP': 1, 'GS': 1 if not g['p'] else 0, 'outs': ip_outs(c.get('IP')), 'H': n(c.get('H')), 'R': n(c.get('R')),
                    'ER': n(c.get('ER')), 'BB': n(c.get('BB')), 'K': n(c.get('SO')), 'HBP': n(c.get('HB')), 'WP': n(c.get('WP')),
                    'BF': n(c.get('BF')), 'NP': n(c.get('NP')), 'W': int(bool(dec and dec.group(1) == 'W')), 'L': int(bool(dec and dec.group(1) == 'L')),
                    'SV': int(bool(dec and dec.group(1) == 'S'))}
        out[bid] = g
    return out

# ---------- one team ----------
def read_team(t, site, season, state):
    base = BASE.get(t['id'], '/sports/baseball')
    roster = Roster(t['players'])
    res = None
    st, h = get(f'https://{site}{base}/stats/{season}'); wait()
    if st == 200 and h:
        res = sidearm_new(h) if '__NUXT_DATA__' in h and 'statsSeason' in h else None
        if not res and 'individual-overall-batting' in h: res = sidearm_old(h)
        if not res and '<table' in h:
            try: res = plain_tables(h)
            except Exception: res = None
        if res and not res['bat'] and not res['pit']: res = None
    if not res:
        try: res = season_pdf(site, base, season)
        except Exception: res = None
    if not res:
        w = wmt_season(site, base, season)
        if w:
            done = state.setdefault('wmtBox', {}).setdefault(t['id'], {})
            new = wmt_boxes(site, base, season, done, roster)
            done.update(new)
            boxes = {k: v for k, v in done.items() if v}
            pit = {}
            for g in boxes.values():
                for kk, line in g['p'].items(): add(pit.setdefault(kk, {}), line, PIT)
            if not boxes and season < SEASON:      # no box scores on the school site (Clemson, Notre Dame): pitching from ESPN's
                try:
                    e = espn_season(t['id'], season)
                    if e: pit = e['pitKeyed']
                except Exception as ex: print('espn pitching failed', t['id'], ex)
            res = {'bat': w['bat'], 'pitKeyed': pit, 'games': w['games'], 'kind': 'wmt',
                   'last': max((g['d'] for g in boxes.values() if g.get('d')), default=None), 'boxes': boxes}
    if not res and season < SEASON:
        try: res = espn_season(t['id'], season)
        except Exception as e: print('espn season failed', t['id'], e); res = None
    if not res:
        return None, st
    off, unmatched = {}, []
    for name, num, line in res.get('bat', []):
        k = roster.match(name, num)
        if k: off.setdefault(k, {})['bat'] = line
        else: unmatched.append(name)
    for name, num, line in res.get('pit', []):
        k = roster.match(name, num)
        if k: off.setdefault(k, {})['pit'] = line
        else: unmatched.append(name)
    for k, line in (res.get('pitKeyed') or {}).items(): off.setdefault(k, {})['pit'] = line
    for k, line in (res.get('batKeyed') or {}).items(): off.setdefault(k, {})['bat'] = line
    return {'off': off, 'teamGames': res['games'], 'last': res.get('last'), 'kind': res['kind'], 'unmatched': sorted(set(unmatched)),
            'boxes': res.get('boxes'), 'log': res.get('log')}, st

def season_for(tid, G):
    """This season once the team has played in it, else last season (preseason pages show last year's totals)"""
    today = today_pt()
    for d, gs in G.items():
        if d.startswith(str(SEASON)) and d <= today:
            for g in gs:
                if tid in (g[0], g[2]) and g[7] not in (None, '') and g[8] not in (None, ''): return SEASON
    return SEASON - 1

def main(argv):
    force = '--force' in argv; only = [a for a in argv if not a.startswith('--')]
    T = load(P('teams.json')); T = T if isinstance(T, list) else list(T.values())
    SITES = load(P('scripts', 'school_sites.json'))
    G = load(P('games.json'))['days']
    state = load(P('stats', '_state.json'), {})
    report = {'read': 0, 'skipped': 0, 'failed': [], 'unmatched': {}}
    from live_stats import combine
    for t in T:
        tid = t['id']
        if only and tid not in only: continue
        site = SITES.get(tid)
        season = season_for(tid, G)
        cur = load(P('stats', f'{tid}.json'), {}) or {}
        if cur.get('season') != season: archive(tid, cur); cur = {'season': season}
        if not force and season < SEASON and cur.get('official') and cur.get('rosterN') == len(t['players']):
            report['skipped'] += 1; continue          # last season's totals don't change; read again only when the roster changes
        if not site: report['failed'].append([tid, 'no site']); continue
        r, st = read_team(t, site, season, state)
        if not r:
            report['failed'].append([tid, st]); cur.setdefault('official', None)
        else:
            cur.update({'season': season, 'rosterN': len(t['players']), 'off': r['off'], 'teamGames': r['teamGames'], 'offLast': r['last'],
                        'official': {'asof': datetime.now(timezone.utc).isoformat(timespec='minutes'), 'src': t['name'], 'kind': r['kind']},
                        'unmatched': r['unmatched']})
            if r.get('boxes'): cur['wmtLog'] = r['boxes']
            if r.get('log'): cur['log'] = r['log']
            report['read'] += 1
            if r['unmatched'] and season == SEASON: report['unmatched'][tid] = r['unmatched']   # last season's leftovers are players who moved on
        combine(t, cur)
        save(P('stats', f'{tid}.json'), cur)
        archive(tid, cur)          # last season's totals also kept on their own for the season toggle
        save(P('stats', '_state.json'), state)
        print(tid, season, 'ok' if r else f'failed ({st})', len(cur.get('players', {})), 'players', flush=True)
    save(P('stats', '_report.json'), {**report, 'at': datetime.now(timezone.utc).isoformat(timespec='minutes')})
    names = {t['id']: t['name'] for t in T}
    lines = [f"# Player stats health check ({today_pt()})", '',
             f"Official stats read for {report['read']} teams tonight ({report['skipped']} already had last season's totals).", '']
    if report['failed']:
        lines += ["## Schools whose stats page couldn't be read (ESPN stats only until fixed)", ''] + [f"- {names.get(a, a)}: {b}" for a, b in report['failed']] + ['']
    if report['unmatched']:
        lines += ["## Names on a stats page that didn't match the roster", ''] + [f"- {names.get(a, a)}: {', '.join(v)}" for a, v in report['unmatched'].items()] + ['']
    if not report['failed'] and not report['unmatched']: lines.append('Everything came through.')
    open(P('stats', 'HEALTH.md'), 'w').write('\n'.join(lines) + '\n')
    print('read', report['read'], 'skipped', report['skipped'], 'failed', len(report['failed']))

if __name__ == '__main__':
    main(sys.argv[1:])
