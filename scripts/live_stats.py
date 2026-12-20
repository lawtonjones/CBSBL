"""CBSBL player stats from ESPN box scores (runs every 30 minutes on game days).

Checks ESPN's scoreboard for today and yesterday (Pacific time). For every final
game it hasn't added yet, it reads ESPN's box score and adds each player's line
to his team's game log in stats/<team>.json, then rebuilds the displayed totals:
the school's official totals (from official.py) plus any ESPN games played after
the last game those totals include. Teams with no official totals use ESPN alone.

Usage: python scripts/live_stats.py [YYYY-MM-DD ...]   (dates to check; default today and yesterday)
"""
import re, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
from stats_lib import *

SB_URL = 'https://site.api.espn.com/apis/site/v2/sports/baseball/college-baseball/scoreboard?dates={}&limit=500'
SUM_URL = 'https://site.api.espn.com/apis/site/v2/sports/baseball/college-baseball/summary?event={}'

def items(value):
    """'E. Mendoza 2 (46), A. Robbins (23, 7th inning...)' -> [('E. Mendoza', 2), ('A. Robbins', 1)]"""
    out = []
    for part in re.split(r';\s*|,\s*(?![^()]*\))', value or ''):
        m = re.match(r'\s*([^()\d][^()]*?)(?:\s+(\d+))?\s*(?:\(|$)', part)
        if m and m.group(1).strip(): out.append((m.group(1).strip(), int(m.group(2) or 1)))
    return out

def parse_summary(j, E2O, T):
    """ESPN summary -> {our team id: {'ev','d','opp','oppName','ha','res','note','b':{},'p':{}}}"""
    comp = j['header']['competitions'][0]
    when = comp.get('date', '')
    try: d = (datetime.fromisoformat(when.replace('Z', '+00:00')) - timedelta(hours=7)).date().isoformat()
    except Exception: d = when[:10]
    sides = {}
    for c in comp['competitors']:
        sides[str(c['team']['id'])] = {'home': c.get('homeAway') == 'home', 'score': c.get('score'), 'name': c['team'].get('location') or c['team'].get('displayName')}
    note = ' '.join(x.get('headline', '') for x in (comp.get('notes') or [])[:1]).strip()
    neutral = bool(comp.get('neutralSite'))
    out = {}
    eids = list(sides)
    for eid in eids:
        tid = E2O.get(eid)
        if not tid or tid not in T: continue
        oe = [x for x in eids if x != eid][0]
        me, op = sides[eid], sides[oe]
        try: a, b = int(me['score']), int(op['score']); res = f"{'W' if a > b else 'L' if a < b else 'T'} {a}-{b}"
        except Exception: res = ''
        out[tid] = {'ev': str(j['header']['id']), 'd': d, 'opp': E2O.get(oe, ''), 'oppName': op['name'], 'ha': 'vs' if me['home'] or neutral else 'at',
                    'res': res, 'note': note, 'b': {}, 'p': {}, 'miss': []}
    for team in (j.get('boxscore') or {}).get('players') or []:
        tid = E2O.get(str(team['team']['id']))
        if tid not in out: continue
        R = Roster(T[tid]['players']); g = out[tid]
        for st in team.get('statistics') or []:
            keys = st.get('keys') or []
            first = True
            for a in st.get('athletes') or []:
                name = a['athlete'].get('displayName', ''); s = dict(zip(keys, a.get('stats') or []))
                k = R.match(name)
                if not k: g['miss'].append(name); continue
                if st.get('type') == 'batting':
                    g['b'][k] = {'G': 1, 'AB': n(s.get('atBats')), 'R': n(s.get('runs')), 'H': n(s.get('hits')), 'RBI': n(s.get('RBIs')),
                                 'HR': n(s.get('homeRuns')), 'BB': n(s.get('walks')), 'K': n(s.get('strikeouts'))}
                elif st.get('type') == 'pitching':
                    dec = ' '.join(x.get('text', '') for x in a.get('notes') or [] if x.get('type') == 'pitchingDecision')
                    pc = n(s.get('pitches'))
                    g['p'][k] = {'APP': 1, 'GS': 1 if a.get('starter') else 0, 'outs': ip_outs(s.get('fullInnings.partInnings')), 'H': n(s.get('hits')),
                                 'R': n(s.get('runs')), 'ER': n(s.get('earnedRuns')), 'BB': n(s.get('walks')), 'K': n(s.get('strikeouts')),
                                 'HR': n(s.get('homeRuns')), 'NP': pc, 'W': int(dec.startswith('W')), 'L': int(dec.startswith('L')), 'SV': int(dec.startswith('S'))}
                    first = False
    # doubles, triples, steals, sac flies, hit-by-pitch: listed by name under each team
    for t in (j.get('boxscore') or {}).get('teams') or []:
        tid = E2O.get(str(t['team']['id']))
        other = [x for x in out if x != tid]
        for det in t.get('details') or []:
            for s in det.get('stats') or []:
                field = {'doubles': '2B', 'triples': '3B', 'stolenBases': 'SB', 'caughtStealing': 'CS', 'sacFly': 'SF', 'sacFlies': 'SF', 'sacrifices': 'SH', 'hitByPitch': 'HBP'}.get(s.get('name'))
                if not field: continue
                for name, cnt in items(s.get('displayValue')):
                    whose = other if field == 'HBP' else [tid]                     # HBP is listed under the pitching team
                    for w in whose:
                        if w not in out: continue
                        k = Roster(T[w]['players']).match(name)
                        if k and k in out[w]['b']:
                            out[w]['b'][k][field] = out[w]['b'][k].get(field, 0) + cnt; break
    return out

def combine(t, cur):
    """Displayed totals = official totals + ESPN games after the last game they include (ESPN alone if no official)."""
    off = cur.get('off') or {}
    last = cur.get('offLast') if cur.get('official') else None
    if cur.get('official') and not last:          # school stats with no game dates: count ESPN games from the day before they were read
        try: last = (datetime.fromisoformat(cur['official']['asof']) - timedelta(hours=8) - timedelta(days=1)).date().isoformat()
        except Exception: last = None
    has_off = bool(cur.get('official')) and bool(off)
    log = cur.get('log') or {}
    extra = [g for g in log.values() if g.get('season', cur['season']) == cur['season'] and (not has_off or (last and g['d'] > last))]
    players = {}
    for p in t['players']:
        k = key(p[1]); bat = dict((off.get(k) or {}).get('bat') or {}); pit = dict((off.get(k) or {}).get('pit') or {})
        for g in extra:
            if k in g['b']: add(bat, g['b'][k], BAT)
            if k in g['p']: add(pit, g['p'][k], PIT)
        entry = {}
        if bat.get('G') or bat.get('AB'): entry['bat'] = bat_rates(bat)
        if pit.get('APP') or pit.get('outs'): entry['pit'] = pit_rates(pit)
        # game log: ESPN games, plus WMT box scores for games ESPN didn't have
        rows = []
        seen = set()
        for g in sorted(log.values(), key=lambda g: (g['d'], g['ev'])):
            if g.get('season', cur['season']) != cur['season']: continue
            if k in g['b'] or k in g['p']:
                rows.append([g['d'], g['opp'], g['oppName'], g['ha'], g['res'], g['note'], g['b'].get(k), g['p'].get(k)]); seen.add((g['d'], g['oppName'][:4].lower()))
        for g in (cur.get('wmtLog') or {}).values():
            if not g or not g.get('d') or (g['d'], (g.get('opp') or '')[:4].lower()) in seen: continue
            if any(r[0] == g['d'] for r in rows): continue
            if k in g['b'] or k in g['p']:
                rows.append([g['d'], '', g['opp'], g['ha'], '', '', g['b'].get(k), g['p'].get(k)])
        rows.sort(key=lambda r: r[0], reverse=True)
        if rows: entry['log'] = rows
        if entry: players[k] = entry
    cur['players'] = players
    cur['extraGames'] = len(extra)
    cur['asof'] = datetime.now(timezone.utc).isoformat(timespec='minutes')
    return cur

def main(argv):
    T = load(P('teams.json')); T = {t['id']: t for t in (T if isinstance(T, list) else list(T.values()))}
    E2O = {str(v): k for k, v in load(P('scripts', 'espn_ids.json')).items()}
    now = datetime.now(timezone(timedelta(hours=-8)))
    dates = argv or [(now - timedelta(days=1)).date().isoformat(), now.date().isoformat()]
    changed = {}
    for d in dates:
        st, txt = get(SB_URL.format(d.replace('-', '')), accept='application/json')
        if st != 200: print('scoreboard failed', d, st); continue
        for ev in json.loads(txt).get('events', []):
            if not ((ev.get('status') or {}).get('type') or {}).get('completed'): continue
            comp = (ev.get('competitions') or [{}])[0]
            ours = [E2O.get(str(c['team']['id'])) for c in comp.get('competitors') or []]
            ours = [x for x in ours if x in T]
            if not ours: continue
            curs = {tid: changed.get(tid) or load(P('stats', f'{tid}.json'), None) or {'season': SEASON} for tid in ours}
            if all(ev['id'] in (c.get('log') or {}) for c in curs.values()): continue
            st, s = get(SUM_URL.format(ev['id']), accept='application/json')
            if st != 200: print('summary failed', ev['id'], st); continue
            for tid, g in parse_summary(json.loads(s), E2O, T).items():
                cur = curs[tid]
                if cur.get('season') != SEASON and g['d'] >= f'{SEASON}-01-01':
                    archive(tid, cur); cur = {'season': SEASON}   # first game of the new season: last year's totals are kept for the toggle
                g['season'] = int(g['d'][:4])
                cur.setdefault('log', {})[g['ev']] = g
                changed[tid] = cur
                if g['miss']: print('unmatched', tid, g['miss'])
            time.sleep(0.5)
    for tid, cur in changed.items():
        combine(T[tid], cur); save(P('stats', f'{tid}.json'), cur)
    print('updated', len(changed), 'teams')

if __name__ == '__main__':
    main(sys.argv[1:])
