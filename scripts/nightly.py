"""CBSBL nightly update (runs on GitHub Actions).

Pulls final scores, postponements and coverage from ESPN's college baseball
scoreboard, then updates games.json, schedules.json and tables.json
(standings and RPI). Only games ESPN has marked final are changed.
"""
import json, os, sys, time, urllib.request
from collections import defaultdict, Counter
from datetime import date, datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tz import zone_for, STATE as TZSTATE
from zoneinfo import ZoneInfo
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/baseball/college-baseball/scoreboard?dates={}&limit=500'

def load(p): return json.load(open(p, encoding='utf-8'))
def save(p, o): json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

def fetch_day(d, tries=3):
    """ESPN scoreboard for one date (YYYY-MM-DD) -> list of events, or None on failure"""
    for i in range(tries):
        try:
            req = urllib.request.Request(ESPN.format(d.replace('-', '')), headers={'User-Agent': 'CBSBL nightly'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r).get('events', [])
        except Exception as e:
            print('retry', d, e, file=sys.stderr); time.sleep(2 * (i + 1))
    return None

def shift(d, n): return (date.fromisoformat(d) + timedelta(days=n)).isoformat()
def pair(a, b): return '|'.join(sorted([a or 'x', b or 'y']))

STATUS = [('POSTPON', 'Postponed'), ('CANCEL', 'Canceled'), ('SUSPEND', 'Suspended'), ('DELAY', 'Delayed')]

def parse(events, E2O):
    """events -> {pairKey: [record,...]} with our team ids"""
    m = defaultdict(list)
    for ev in events:
        c = (ev.get('competitions') or [{}])[0]
        comp = c.get('competitors') or []
        if len(comp) != 2: continue
        st = (ev.get('status') or {}).get('type') or {}
        sides = {}
        for x in comp:
            tid = E2O.get(str((x.get('team') or {}).get('id')))
            sides[tid or '?' + str((x.get('team') or {}).get('id'))] = x.get('score')
        ids = list(sides)
        name = (st.get('name') or '').upper()
        status = next((v for k, v in STATUS if k in name), '')
        names = {}; home = None
        for x in comp:
            tm = x.get('team') or {}; tid = E2O.get(str(tm.get('id'))) or '?' + str(tm.get('id'))
            names[tid] = tm.get('location') or tm.get('displayName') or ''
            if x.get('homeAway') == 'home': home = tid
        v = c.get('venue') or {}; ad = v.get('address') or {}
        note = ' '.join((n.get('headline') or '') for n in (c.get('notes') or [])[:1]).strip()
        m[pair(*ids)].append({'id': ev.get('id'), 'state': st.get('state'), 'done': bool(st.get('completed')), 'status': status, 'scores': sides,
            'names': names, 'home': home, 'start': c.get('startDate') or ev.get('date'), 'timeValid': c.get('timeValid', True),
            'neutral': bool(c.get('neutralSite')), 'city': ad.get('city') or '', 'st': ad.get('state') or '', 'venue': v.get('fullName') or '', 'note': note})
    for v in m.values(): v.sort(key=lambda r: int(r['id'] or 0))
    return m

def main(fetch=fetch_day, today=None):
    E2O = {str(v): k for k, v in load(P('scripts', 'espn_ids.json')).items()}
    GJ = load(P('games.json')); G = GJ['days']
    S = load(P('schedules.json'))
    today = today or datetime.now(timezone(timedelta(hours=-8))).date().isoformat()
    days = sorted(G)
    need = {shift(d, o) for d in days for o in (-1, 0, 1)}
    # postseason (conference tournaments, regionals, super regionals, College World Series) runs into late June
    end = f"{days[-1][:4]}-06-30"; d = days[0]
    while d <= end: need.add(d); d = shift(d, 1)
    need = sorted(need)
    cache = {}
    for d in need:
        ev = fetch(d)
        if ev is not None: cache[d] = parse(ev, E2O)
    print('ESPN days fetched', len(cache), 'of', len(need))
    if len(cache) < len(need) * 0.8:
        sys.exit('ESPN did not answer for enough days; nothing changed')
    if sum(len(v) for m in cache.values() for v in m.values()) == 0 and sum(1 for d in G for g in G[d] if len(g) > 12 and g[12]) > 100:
        sys.exit('ESPN returned no games at all; nothing changed')

    finals = tracked = changed = retimed = 0
    for d in days:
        used = Counter()
        for g in G[d]:
            k = pair(g[0], g[2]); hit = None
            for o in (0, -1, 1):
                dd = shift(d, o); m = cache.get(dd)
                if not m: continue
                lst = m.get(k, [])
                if len(lst) > used[dd + k]:
                    hit = lst[used[dd + k]]; used[dd + k] += 1; break
            while len(g) < 13: g.append(0 if len(g) == 12 else '')
            g[12] = 1 if hit else 0
            if not hit: continue
            tracked += 1; hit['used'] = True
            while len(g) < 15: g.append('')
            if hit.get('note'): g[13] = hit['note']
            # start time set or changed by the school (only when it stays on the same day)
            if hit.get('timeValid') and hit.get('start') and not hit['done']:
                try:
                    ts = int(datetime.fromisoformat(hit['start'].replace('Z', '+00:00')).timestamp() * 1000)
                    z = g[11] or zone_for(g[5]) or 'America/New_York'
                    lt = datetime.fromtimestamp(ts / 1000, ZoneInfo(z))
                    if ts != g[9] and lt.date().isoformat() == d:
                        g[9] = ts; g[4] = lt.strftime('%I:%M %p').lstrip('0'); g[11] = z; retimed += 1
                except Exception:
                    pass
            if hit['status'] and hit['state'] == 'post':
                if g[10] != hit['status'] or g[7] != '': changed += 1
                g[10] = hit['status']; g[7] = g[8] = ''
            elif hit['done'] and g[0] in hit['scores'] and g[2] in hit['scores']:
                a, h = str(hit['scores'][g[0]]), str(hit['scores'][g[2]])
                if a.isdigit() and h.isdigit():
                    if (g[7], g[8], g[10]) != (a, h, ''): changed += 1
                    g[7], g[8], g[10] = a, h, ''; finals += 1
            elif hit['done'] and (g[0] is None or g[2] is None):
                # one side isn't Division I: take the D1 side's score and the other one
                known = g[0] if g[0] in hit['scores'] else g[2]
                if known in hit['scores']:
                    other = [v for kk, v in hit['scores'].items() if kk != known]
                    if other:
                        ks, os_ = str(hit['scores'][known]), str(other[0])
                        a, h = (ks, os_) if known == g[0] else (os_, ks)
                        if a.isdigit() and h.isdigit():
                            if (g[7], g[8]) != (a, h): changed += 1
                            g[7], g[8], g[10] = a, h, ''; finals += 1

    added = add_new_games(G, S, cache)
    filled = fill_unposted(G, S)
    # Carry results onto each team's schedule (same opponent, within 3 days, in order)
    for tid, sched in S.items():
        taken = set()
        for x in sched:
            best = None
            for o in (0, -1, 1, -2, 2, -3, 3):
                dd = shift(x[0], o)
                for i, g in enumerate(G.get(dd, [])):
                    if (dd, i) in taken: continue
                    if tid not in (g[0], g[2]): continue
                    opp = g[2] if g[0] == tid else g[0]
                    if (x[4] or None) != opp: continue
                    if opp is None and (g[3] if g[0] == tid else g[1]) != x[3]: continue
                    best = (dd, i, g); break
                if best: break
            if not best: continue
            taken.add(best[:2]); g = best[2]
            while len(x) < 10: x.append('')
            if g[9] and x[7] != g[9] and best[0] == x[0]: x[1], x[7] = g[4], g[9]
            if g[10]: x[8] = g[10]; continue
            if g[7] == '' or g[8] == '': continue
            me, them = (g[7], g[8]) if g[0] == tid else (g[8], g[7])
            x[6] = ('W ' if int(me) > int(them) else 'L ' if int(me) < int(them) else 'T ') + me + '-' + them
            x[8] = ''

    GJ['days'] = G
    save(P('games.json'), GJ); save(P('schedules.json'), S)
    tables(G)
    wrap = season_wrap(G, today)
    if wrap: print('Season wrap-up:', wrap)
    print('tracked', tracked, 'finals', finals, 'changed', changed, 'retimed', retimed, 'added', added, 'filled', filled)

ABBR = {'alabama':'AL','alaska':'AK','arizona':'AZ','arkansas':'AR','california':'CA','colorado':'CO','connecticut':'CT','delaware':'DE','district of columbia':'DC','florida':'FL','georgia':'GA','hawaii':'HI','idaho':'ID','illinois':'IL','indiana':'IN','iowa':'IA','kansas':'KS','kentucky':'KY','louisiana':'LA','maine':'ME','maryland':'MD','massachusetts':'MA','michigan':'MI','minnesota':'MN','mississippi':'MS','missouri':'MO','montana':'MT','nebraska':'NE','nevada':'NV','new hampshire':'NH','new jersey':'NJ','new mexico':'NM','new york':'NY','north carolina':'NC','north dakota':'ND','ohio':'OH','oklahoma':'OK','oregon':'OR','pennsylvania':'PA','rhode island':'RI','south carolina':'SC','south dakota':'SD','tennessee':'TN','texas':'TX','utah':'UT','vermont':'VT','virginia':'VA','washington':'WA','west virginia':'WV','wisconsin':'WI','wyoming':'WY'}
PLACEHOLDER = re.compile(r'tournament|championship|regional|world series|tba|tbd', re.I)

def add_new_games(G, S, cache):
    """Games ESPN lists that aren't on any schedule yet (conference tournaments, NCAA regionals,
    super regionals, College World Series) are added to games.json and both teams' schedules."""
    TM = {t['id']: t for t in load(P('teams.json'))}
    have = {str(g[14]) for d in G for g in G[d] if len(g) > 14 and g[14]}
    n = 0
    for dd, m in cache.items():
        for lst in m.values():
            for r in lst:
                if r.get('used') or str(r['id']) in have: continue
                ids = list(r['scores'])
                if not any(i in TM for i in ids): continue
                if any(re.search(r'\bTBD\b|winner|loser', r['names'].get(i, ''), re.I) for i in ids): continue
                home = r['home'] or ids[1]; away = [i for i in ids if i != home][0]
                st = r['st'].strip(); st = ABBR.get(st.lower(), st.upper()[:2] if len(st) == 2 else st)
                loc = ', '.join([x for x in (r['city'], st, r['venue']) if x])
                z = zone_for(f"{r['city']}, {st}") or 'America/New_York'
                try: ts = int(datetime.fromisoformat(r['start'].replace('Z', '+00:00')).timestamp() * 1000)
                except Exception: ts = None
                if ts:
                    lt = datetime.fromtimestamp(ts / 1000, ZoneInfo(z)); day = lt.date().isoformat()
                    tm = lt.strftime('%I:%M %p').lstrip('0') if r['timeValid'] else 'TBA'
                else: day, tm = dd, 'TBA'
                if not r['timeValid']: ts = None
                nm = lambda i: TM[i]['name'] if i in TM else r['names'].get(i, '')
                tid = lambda i: i if i in TM else None
                a_s = h_s = ''
                if r['done'] and not r['status']:
                    a_s, h_s = str(r['scores'][away]), str(r['scores'][home])
                row = [tid(away), nm(away), tid(home), nm(home), tm, loc, 1 if r['neutral'] else 0, a_s, h_s, ts, r['status'] if r['state'] == 'post' else '', z, 1, r['note'], str(r['id'])]
                # drop placeholder rows ("SEC Tournament", "Big West Championship") for these teams near this date
                for t in (tid(away), tid(home)):
                    if not t: continue
                    for o in range(-4, 5):
                        k = shift(day, o)
                        G[k] = [g for g in G.get(k, []) if not (t in (g[0], g[2]) and (g[0] is None or g[2] is None) and PLACEHOLDER.search(g[1] if g[0] is None else g[3]) and not g[12])]
                    S[t] = [x for x in S.get(t, []) if not (not x[4] and PLACEHOLDER.search(x[3] or '') and abs((date.fromisoformat(x[0]) - date.fromisoformat(day)).days) <= 4)]
                G.setdefault(day, []).append(row); have.add(str(r['id'])); n += 1
                for me, op, ha in ((away, home, 'n' if r['neutral'] else 'a'), (home, away, 'n' if r['neutral'] else 'h')):
                    if me in TM:
                        S.setdefault(me, []).append([day, tm, ha, nm(op), tid(op), loc, '', ts, '', z])
                        S[me].sort(key=lambda x: (x[0], x[7] or 9e15))
    for d in G: G[d].sort(key=lambda g: (g[9] if g[9] else 9e15, g[3] or ''))
    return n

def fill_unposted(G, S):
    """A team that hasn't posted its schedule gets one built from its opponents' schedules and ESPN.
    Entries made this way are marked 'auto' and are rebuilt each night until the school posts."""
    TM = {t['id']: t for t in load(P('teams.json'))}
    n = 0
    for tid in TM:
        own = [x for x in S.get(tid, []) if not (len(x) > 10 and x[10] == 'auto')]
        if own: continue
        rows = []
        for d in sorted(G):
            for g in G[d]:
                if tid not in (g[0], g[2]): continue
                home = g[2] == tid
                rows.append([d, g[4], 'n' if g[6] else ('h' if home else 'a'), g[1] if home else g[3], g[0] if home else g[2], g[5], '', g[9], '', g[11] if len(g) > 11 else '', 'auto'])
        S[tid] = rows; n += len(rows)
    return n

def season_wrap(G, today):
    """The day after the College World Series ends, add the season to every team's program accomplishments."""
    year = int(sorted(G)[0][:4])
    state = load(P('scripts', 'state.json')) if os.path.exists(P('scripts', 'state.json')) else {}
    if year in state.get('accolades', []): return None
    finals = [(d, g) for d in sorted(G) for g in G[d] if len(g) > 13 and re.search(r'College World Series (Championship )?Finals?\b', g[13] or '', re.I) and g[7] != '' and g[8] != '']
    wins = Counter()
    for d, g in finals: wins[g[0] if int(g[7]) > int(g[8]) else g[2]] += 1
    champ = next((t for t, w in wins.items() if w >= 2), None)
    if not champ or today <= finals[-1][0]: return None
    T = load(P('teams.json')); TM = {t['id']: t for t in T}
    def note_teams(pat):
        out = set()
        for d in G:
            for g in G[d]:
                if len(g) > 13 and re.search(pat, g[13] or '', re.I):
                    out.update(i for i in (g[0], g[2]) if i in TM)
        return out
    def add(field, tid):
        v = TM[tid][field]
        if isinstance(v, list) and len(v) == 2 and isinstance(v[0], int):
            if v[1] is not None and year not in v[1]: v[1].append(year); v[0] += 1
            elif v[1] is None: v[0] += 1
    cws = note_teams(r'College World Series')
    ncaa = note_teams(r'NCAA Baseball Championship|College World Series')
    for t in cws: add('cws', t)
    for t in ncaa: add('ncaa', t)
    if year not in TM[champ]['nat']: TM[champ]['nat'].append(year)
    # conference regular-season champions (co-champions on a tie) from the final standings
    st = load(P('tables.json')).get('standings', {})
    champs = []
    for c, v in st.items():
        if v.get('season') != year or not v.get('rows'): continue
        top = v['rows'][0]
        for r in v['rows']:
            if r[1] + r[2] and r[1] * (top[1] + top[2]) == top[1] * (r[1] + r[2]): add('ct', r[0]); champs.append(r[0])
    save(P('teams.json'), T)
    state.setdefault('accolades', []).append(year); save(P('scripts', 'state.json'), state)
    return {'year': year, 'champion': champ, 'cws': sorted(cws), 'ncaa': len(ncaa), 'conference_champs': champs}

def tables(G):
    T = load(P('teams.json')); TM = {t['id']: t for t in T}
    fin = [(d, g) for d in sorted(G) for g in G[d] if g[7] != '' and g[8] != '']
    d1 = [(d, g) for d, g in fin if g[0] in TM and g[2] in TM]
    ovr = defaultdict(lambda: [0, 0]); conf = defaultdict(lambda: [0, 0]); seq = defaultdict(list)
    for d, g in fin:
        aw = int(g[7]) > int(g[8])
        for id_, w, op in ((g[0], aw, g[2]), (g[2], not aw, g[0])):
            if id_ not in TM: continue
            ovr[id_][0 if w else 1] += 1; seq[id_].append(w)
            if op in TM and TM[op]['conf'] == TM[id_]['conf']: conf[id_][0 if w else 1] += 1
    def streak(s):
        if not s: return ''
        n = 1
        while n < len(s) and s[-1 - n] == s[-1]: n += 1
        return ('W' if s[-1] else 'L') + str(n)
    def pct(w, l): return w / (w + l) if w + l else 0
    stand = {}
    for c in sorted({t['conf'] for t in T}):
        ids = [t['id'] for t in T if t['conf'] == c]
        if sum(conf[i][0] + conf[i][1] for i in ids):
            rows = sorted(ids, key=lambda i: (-pct(*conf[i]), -conf[i][0], -pct(*ovr[i]), TM[i]['name']))
            L = conf[rows[0]]
            stand[c] = {'season': int(sorted(G)[0][:4]), 'rows': [[i, conf[i][0], conf[i][1], ovr[i][0], ovr[i][1], ((L[0] - conf[i][0]) + (conf[i][1] - L[1])) / 2, streak(seq[i]), ''] for i in rows]}
        else:
            lab, cnt = Counter(TM[i]['conf26'] for i in ids).most_common(1)[0]
            if cnt * 2 < len(ids): lab = '~none~'
            def cr(i):
                r = TM[i]['rec26']; return tuple(int(x) for x in r.split('-')[:2]) if r and r != '0-0' else (0, 0)
            def orr(i):
                p = (TM[i]['ovr26'] or '0-0').split('-'); return int(p[0]), int(p[1])
            rows = sorted(ids, key=lambda i: (TM[i]['conf26'] != lab, -pct(*cr(i)), -cr(i)[0], -pct(*orr(i)), TM[i]['name']))
            top = [i for i in rows if TM[i]['conf26'] == lab]
            L = cr(top[0]) if top else (0, 0)
            stand[c] = {'season': 2026, 'rows': [[i, cr(i)[0], cr(i)[1], orr(i)[0], orr(i)[1], ((L[0] - cr(i)[0]) + (cr(i)[1] - L[1])) / 2 if TM[i]['conf26'] == lab else None, '', ('' if TM[i]['conf26'] == lab else (TM[i]['conf26'] or 'Independent'))] for i in rows]}
    res = defaultdict(list)
    for d, g in d1:
        aw = int(g[7]) > int(g[8]); n = g[6]
        res[g[0]].append((g[2], aw, 'n' if n else 'a')); res[g[2]].append((g[0], not aw, 'n' if n else 'h'))
    def wpw(i):
        w = l = 0
        for o, win, s in res[i]:
            if win: w += {'h': .7, 'a': 1.3, 'n': 1}[s]
            else: l += {'h': 1.3, 'a': .7, 'n': 1}[s]
        return w / (w + l) if w + l else 0
    def wpx(i, ex):
        r = [win for o, win, s in res[i] if o != ex]; return sum(r) / len(r) if r else 0
    owp = {i: sum(wpx(o, i) for o, _, _ in res[i]) / len(res[i]) for i in res}
    rpi = []
    for i in res:
        oowp = sum(owp.get(o, 0) for o, _, _ in res[i]) / len(res[i])
        rpi.append([i, round(.25 * wpw(i) + .5 * owp[i] + .25 * oowp, 4), ovr[i][0], ovr[i][1]])
    rpi.sort(key=lambda x: -x[1])
    old = load(P('tables.json')) if os.path.exists(P('tables.json')) else {}
    poll = old.get('poll') or load(P('scripts', 'poll.json'))
    out = {k: v for k, v in old.items() if k.startswith('poll')}  # keep the poll and its title/date
    out.update({'poll': poll, 'asOf': fin[-1][0] if fin else None, 'rpi': rpi, 'standings': stand})
    save(P('tables.json'), out)

if __name__ == '__main__':
    main()
