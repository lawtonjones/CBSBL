"""CBSBL nightly update (runs on GitHub Actions).

Pulls final scores, postponements and coverage from ESPN's college baseball
scoreboard, then updates games.json, schedules.json and tables.json
(standings and RPI). Only games ESPN has marked final are changed.
"""
import json, os, sys, time, urllib.request
from collections import defaultdict, Counter
from datetime import date, datetime, timedelta, timezone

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
        m[pair(*ids)].append({'id': ev.get('id'), 'state': st.get('state'), 'done': bool(st.get('completed')), 'status': status, 'scores': sides})
    for v in m.values(): v.sort(key=lambda r: int(r['id'] or 0))
    return m

def main(fetch=fetch_day, today=None):
    E2O = {str(v): k for k, v in load(P('scripts', 'espn_ids.json')).items()}
    GJ = load(P('games.json')); G = GJ['days']
    S = load(P('schedules.json'))
    today = today or datetime.now(timezone(timedelta(hours=-8))).date().isoformat()
    days = sorted(G)
    need = sorted({shift(d, o) for d in days for o in (-1, 0, 1)})
    cache = {}
    for d in need:
        ev = fetch(d)
        if ev is not None: cache[d] = parse(ev, E2O)
    print('ESPN days fetched', len(cache), 'of', len(need))
    if len(cache) < len(need) * 0.8:
        sys.exit('ESPN did not answer for enough days; nothing changed')

    finals = tracked = changed = 0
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
            tracked += 1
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
            if g[10]: x[8] = g[10]; continue
            if g[7] == '' or g[8] == '': continue
            me, them = (g[7], g[8]) if g[0] == tid else (g[8], g[7])
            x[6] = ('W ' if int(me) > int(them) else 'L ' if int(me) < int(them) else 'T ') + me + '-' + them
            x[8] = ''

    GJ['days'] = G
    save(P('games.json'), GJ); save(P('schedules.json'), S)
    tables(G)
    print('tracked', tracked, 'finals', finals, 'changed', changed)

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
            stand[c] = {'season': 2027, 'rows': [[i, conf[i][0], conf[i][1], ovr[i][0], ovr[i][1], ((L[0] - conf[i][0]) + (conf[i][1] - L[1])) / 2, streak(seq[i]), ''] for i in rows]}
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
