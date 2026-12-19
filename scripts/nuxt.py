import re, json, sys
def load(h):
    d = json.loads(re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', h, re.S).group(1))
    memo = {}
    def r(i):
        if i in memo: return memo[i]
        v = d[i]
        if isinstance(v, list):
            if v and isinstance(v[0], str) and v[0] in ('ShallowReactive','Reactive','Ref','ShallowRef'): out = r(v[1])
            elif v and isinstance(v[0], str) and v[0] in ('Set','Map','Date','null','undefined','NaN','BigInt','EmptyRef','EmptyShallowRef'): out = v
            else: out = [r(x) if isinstance(x, int) else x for x in v]
        elif isinstance(v, dict): out = {k: (r(x) if isinstance(x, int) else x) for k, x in v.items()}
        else: out = v
        memo[i] = out; return out
    return r(0)
