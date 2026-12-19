"""CBSBL weekly Top 25 refresh (runs on GitHub Actions every Monday).

Reads the D1Baseball.com Top 25 from ESPN's college baseball rankings feed and,
when it's a newer poll than the one on the site, updates the poll in tables.json
and the ranks shown next to team names (games.json "ranks").
"""
import json, os, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
URL = 'https://site.api.espn.com/apis/site/v2/sports/baseball/college-baseball/rankings'

def load(p): return json.load(open(p, encoding='utf-8'))
def save(p, o): json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

def get():
    req = urllib.request.Request(URL, headers={'User-Agent': 'CBSBL weekly'})
    with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)

def main(data=None):
    data = data or get()
    poll = next((r for r in data.get('rankings', []) if r.get('type') == 'D1BaseballPoll' or 'D1Baseball' in (r.get('name') or '')), None)
    if not poll or not poll.get('ranks'):
        print('No D1Baseball poll in the feed; nothing changed'); return
    E2O = {str(v): k for k, v in load(P('scripts', 'espn_ids.json')).items()}
    T = load(P('tables.json'))
    date = (poll.get('date') or '')[:10]
    season = (poll.get('season') or {}).get('year') or (int(date[:4]) + (1 if date[5:7] >= '08' else 0) if date else None)
    if date and date < '2026-09-01':
        print('Feed still has a 2026 poll (' + date + '); waiting for the 2027 preseason poll'); return
    if T.get('pollDate') == date and T.get('pollTitle') == poll.get('headline'):
        print('Already have', poll.get('headline')); return
    has_prev = any((x.get('previous') or 0) > 0 for x in poll['ranks'])
    rows, ranks = [], []
    for x in sorted(poll['ranks'], key=lambda x: x.get('current') or 99)[:25]:
        tid = E2O.get(str((x.get('team') or {}).get('id')))
        if not tid:
            print('Unknown team in poll:', (x.get('team') or {}).get('location'), file=sys.stderr); ranks.append(None); continue
        prev, cur = x.get('previous') or 0, x.get('current') or 0
        # moved up/down this many spots; 'NR' = wasn't ranked the week before (not used for the preseason poll)
        rows.append([tid, x.get('recordSummary') or '', (prev - cur) if prev else ('NR' if has_prev else 0)])
        ranks.append(tid)
    if len(rows) < 20:
        sys.exit('Poll looked incomplete; nothing changed')
    T.update({'poll': rows, 'pollTitle': poll.get('headline') or poll.get('name'), 'pollDate': date, 'pollSeason': season})
    save(P('tables.json'), T)
    G = load(P('games.json')); G['ranks'] = ranks; save(P('games.json'), G)
    print('Updated to', T['pollTitle'], '| #1', rows[0][0])

if __name__ == '__main__':
    main()
