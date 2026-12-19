"""Reads the data a Nuxt page ships inside its HTML (<script id="__NUXT_DATA__">)."""
import json, re

SPECIAL = {-1: None, -2: None, -3: None, -4: None, -5: None, -6: 0}   # undefined, null, NaN, Infinity, -Infinity, -0

def load(html):
    m = re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m: return None
    d = json.loads(m.group(1))
    memo = {}
    def r(i):
        if i < 0: return SPECIAL.get(i)
        if i in memo: return memo[i]
        v = d[i]
        if isinstance(v, list):
            if v and isinstance(v[0], str) and v[0] in ('ShallowReactive', 'Reactive', 'Ref', 'ShallowRef'):
                out = r(v[1])
            elif v and isinstance(v[0], str) and v[0] in ('Set', 'Map', 'Date', 'null', 'undefined', 'NaN', 'BigInt', 'EmptyRef', 'EmptyShallowRef'):
                out = v
            else:
                out = [r(x) if isinstance(x, int) and not isinstance(x, bool) else x for x in v]
        elif isinstance(v, dict):
            out = {k: (r(x) if isinstance(x, int) and not isinstance(x, bool) else x) for k, x in v.items()}
        else:
            out = v
        memo[i] = out
        return out
    return r(0)
