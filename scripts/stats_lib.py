"""Shared pieces for the CBSBL player stats jobs.

stats/<team>.json holds one team's season:
  season        the season these stats are for (2027), or the last one before it starts
  teamGames     games the official totals cover (from the school's own stats)
  official      {"asof": ISO time, "src": school name} when the school's stats were read
  players       {player key: {"bat": {...}, "pit": {...}, "log": [...]}}
  espn          ESPN event ids already added to game logs
Player keys are made from roster names (see key()), so the app can look them up.
"""
import json, os, re, sys, time, unicodedata, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
UA = 'Mozilla/5.0 (CBSBL fan app; personal project) AppleWebKit/537.36 Chrome/131 Safari/537.36'
SEASON = 2027

def load(p, default=None):
    try: return json.load(open(p, encoding='utf-8'))
    except FileNotFoundError: return default
def save(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

def get(url, tries=2, timeout=30, accept='text/html,application/json'):
    """Fetch a public page. Returns (status, text). Never retries a refusal (403/429)."""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': accept})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read(9_000_000).decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 405, 410, 429): return e.code, ''
        except Exception:
            pass
        time.sleep(2 * (i + 1))
    return 0, ''

# ---------- names ----------
SUFFIX = {'jr', 'sr', 'ii', 'iii', 'iv', 'v'}
NICK = {'jake': 'jacob', 'mike': 'michael', 'mikey': 'michael', 'tony': 'anthony', 'bobby': 'robert', 'bob': 'robert', 'rob': 'robert',
        'bill': 'william', 'billy': 'william', 'liam': 'william', 'jim': 'james', 'jimmy': 'james', 'nate': 'nathan', 'drew': 'andrew',
        'andy': 'andrew', 'ty': 'tyler', 'zack': 'zachary', 'zac': 'zachary', 'jeff': 'jeffrey', 'greg': 'gregory', 'dave': 'david',
        'teddy': 'theodore', 'ted': 'theodore', 'chuck': 'charles', 'charlie': 'charles', 'hank': 'henry', 'jack': 'john', 'johnny': 'john',
        'ricky': 'richard', 'rick': 'richard', 'dick': 'richard', 'manny': 'manuel', 'alex': 'alexander', 'xander': 'alexander'}
def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\s-\s*p\s', ' ', ' ' + s + ' ')          # ESPN pitchers: "Haiden - P Leffew"
    if ',' in s:                                         # "Kelly, Rowan" -> "Rowan Kelly"
        last, first = s.split(',', 1); s = first + ' ' + last
    w = [x for x in re.sub(r"[^a-z ]", ' ', s.replace("'", '')).split() if x not in SUFFIX]
    return w
def key(name):
    w = norm(name); return '-'.join(w)

class Roster:
    """Matches names from any source to one team's roster."""
    def __init__(self, players):
        self.players = players
        self.by_key = {key(p[1]): key(p[1]) for p in players}
        self.by_last = {}
        self.by_num = {}
        for p in players:
            w = norm(p[1])
            if not w: continue
            self.by_last.setdefault(w[-1], []).append((w[0], key(p[1])))
            self.by_num.setdefault(str(p[0]).lstrip('0') or '0', []).append((w[-1], key(p[1]), w[0] if len(w) > 1 else ''))
    def match(self, name, num=None):
        k = key(name)
        if k in self.by_key: return k
        w = norm(name)
        if not w: return None
        last, first = w[-1], w[0] if len(w) > 1 else ''
        cands = self.by_last.get(last, [])
        if first:
            same = lambda a, b: a[:len(b)] == b or b[:len(a)] == a or NICK.get(a) == b or NICK.get(b) == a or (NICK.get(a) and NICK.get(a) == NICK.get(b))
            c = [x for x in cands if same(x[0], first)]                                           # Matt / Matthew, Jake / Jacob
            if len(c) == 1: return c[0][1]
            if len(first) == 1:                                                                    # "R. Kelly"
                c = [x for x in cands if x[0][:1] == first]
                if len(c) == 1: return c[0][1]
            return None          # a different first name is a different player, even with the same last name
        if num is not None:   # same last name and number, and the first names don't disagree (a new player can inherit a number)
            c = [x for x in self.by_num.get(str(num).lstrip('0') or '0', []) if x[0] == last]
            c = [x for x in c if not first or not x[2] or x[2][:1] == first[:1]]
            if len(c) == 1: return c[0][1]
        if len(cands) == 1 and not first: return cands[0][1]
        return None

# ---------- numbers ----------
def n(v):
    try: return int(float(str(v).replace(',', '')))
    except Exception: return 0
def ip_outs(v):
    """'5.2' innings -> 17 outs"""
    try:
        whole, _, part = str(v).partition('.'); return int(whole or 0) * 3 + int(part or 0)
    except Exception: return 0
def outs_ip(o): return f'{o // 3}.{o % 3}'
def r3(x): return ('%.3f' % x).lstrip('0') if x < 1 else '%.3f' % x

def bat_rates(b):
    ab, h = b.get('AB', 0), b.get('H', 0)
    tb = h + b.get('2B', 0) + 2 * b.get('3B', 0) + 3 * b.get('HR', 0)
    pa_obp = ab + b.get('BB', 0) + b.get('HBP', 0) + b.get('SF', 0)
    b['TB'] = tb
    b['AVG'] = r3(h / ab) if ab else '.000'
    b['OBP'] = r3((h + b.get('BB', 0) + b.get('HBP', 0)) / pa_obp) if pa_obp else '.000'
    b['SLG'] = r3(tb / ab) if ab else '.000'
    b['OPS'] = r3(float(b['OBP']) + float(b['SLG']))
    return b
def pit_rates(p):
    o = p.get('outs', 0); ip = o / 3
    p['IP'] = outs_ip(o)
    p['ERA'] = '%.2f' % (p.get('ER', 0) * 9 / ip) if ip else ('INF' if p.get('ER') else '0.00')
    p['WHIP'] = '%.2f' % ((p.get('H', 0) + p.get('BB', 0)) / ip) if ip else '0.00'
    p['K9'] = '%.1f' % (p.get('K', 0) * 9 / ip) if ip else '0.0'
    p['BB9'] = '%.1f' % (p.get('BB', 0) * 9 / ip) if ip else '0.0'
    return p

BAT = ['G', 'AB', 'R', 'H', '2B', '3B', 'HR', 'RBI', 'BB', 'K', 'HBP', 'SB', 'CS', 'SF', 'SH']
PIT = ['APP', 'GS', 'W', 'L', 'SV', 'outs', 'H', 'R', 'ER', 'BB', 'K', 'HR', 'HBP', 'WP', 'BF', 'NP']
def add(tot, line, keys):
    for k in keys:
        if k in line: tot[k] = tot.get(k, 0) + (line[k] or 0)
    return tot

def archive(tid, cur):
    """Keep a finished season for the player page's season toggle: stats/<team>-<season>.json"""
    season = cur.get('season')
    if not season or season >= SEASON or not cur.get('players'): return
    save(P('stats', f'{tid}-{season}.json'), {k: cur[k] for k in ('season', 'players', 'official', 'teamGames', 'extraGames', 'asof') if k in cur})
