"""Temporary, read-only: where the reader's 5xx on 2026-12-09 came from."""
import collections, json, re, sys, time, urllib.parse
sys.path.insert(0, "deploy/grafana")
from apply import Grafana, require_env

g = Grafana(*require_env())
_, payload = g.call("GET", "/api/datasources")
uid = [s for s in payload if s["type"] == "loki" and s["name"].endswith("-logs")][0]["uid"]

def loki(path, params):
    q = urllib.parse.urlencode(params)
    _, p = g.call("GET", f"/api/datasources/proxy/uid/{uid}/loki/api/v1/{path}?{q}", ok=(400,))
    return p

def ts(s):  # "2026-12-09T16:00"
    return int(time.mktime(time.strptime(s, "%Y-%m-%dT%H:%M")) - time.timezone)

E = '{service_name="edge-proxy"} | json | site="uscode.linkedlegislation.org"'
DAY0, DAY1 = ts("2026-12-09T05:00"), ts("2026-12-09T17:30")

def metric(expr, s, e, step):
    p = loki("query_range", {"query": expr, "start": s, "end": e, "step": step})
    print("\n##", expr, flush=True)
    if not isinstance(p, dict) or "data" not in p:
        print(p); return
    for r in p["data"]["result"]:
        print(r["metric"], " ".join(f"{time.strftime('%H:%M', time.gmtime(float(t)))}={float(v):.0f}" for t, v in r["values"]))

def lines(expr, s, e, limit=5000):
    out, end = [], e * 10**9
    while len(out) < limit:
        p = loki("query_range", {"query": expr, "start": s * 10**9, "end": end, "limit": 1000, "direction": "backward"})
        if not isinstance(p, dict) or "data" not in p:
            print(p); break
        got = [(int(t), l) for r in p["data"]["result"] for t, l in r["values"]]
        if not got: break
        out += got
        end = min(t for t, _ in got) - 1
        if len(got) < 1000: break
    return out

print("service names:", loki("label/service_name/values", {"start": DAY0 * 10**9, "end": DAY1 * 10**9}))
metric(f'sum by (outcome) (count_over_time({E} | area="reader" [10m]))', DAY0, DAY1, 600)
metric(f'sum by (status) (count_over_time({E} | area="reader" | outcome="server-error" [10m]))', DAY0, DAY1, 600)
metric(f'sum by (client) (count_over_time({E} | area="reader" | outcome="server-error" [10m]))', DAY0, DAY1, 600)
metric(f'quantile_over_time(0.5, {E} | area="reader" | outcome="served" | unwrap duration [10m])', DAY0, DAY1, 600)

def shape(path):
    p = path.split("?")[0]
    p = re.sub(r"/s[0-9A-Za-z\-]+", "/s*", p)
    p = re.sub(r"/(ch|subch|pt|subpt|div|subdiv)[0-9A-Za-z\-]+", r"/\1*", p)
    return p[:80]

for label, s, e in (("morning", "2026-12-09T09:05", "2026-12-09T09:50"),
                    ("afternoon", "2026-12-09T15:55", "2026-12-09T16:45")):
    s, e = ts(s), ts(e)
    print(f"\n\n######## {label} window", time.strftime('%H:%M', time.gmtime(s)), "-", time.strftime('%H:%M', time.gmtime(e)))
    for key in ("status", "client", "network", "asn_org", "country", "user_agent", "client_ip", "pinned"):
        p = loki("query", {"query": f'topk(12, sum by ({key}) (count_over_time({E} | area="reader" | outcome="server-error" [{e - s}s])))', "time": e})
        print(f"\n# 5xx by {key}")
        for r in sorted(p.get("data", {}).get("result", []), key=lambda r: -float(r["value"][1])):
            print("  ", r["value"][1], json.dumps(r["metric"])[:200])
    for key in ("client", "network"):
        p = loki("query", {"query": f'sum by ({key}) (count_over_time({E} | area="reader" | outcome=~"served|client-error|server-error" [{e - s}s]))', "time": e})
        print(f"\n# all reader past 403 by {key}")
        for r in sorted(p.get("data", {}).get("result", []), key=lambda r: -float(r["value"][1])):
            print("  ", r["value"][1], json.dumps(r["metric"])[:200])
    rows = []
    for t, l in lines(f'{E} | area="reader" | outcome="server-error"', s, e):
        try: rows.append((t, json.loads(l)))
        except Exception: pass
    print(f"\n# {len(rows)} 5xx lines")
    c = collections.Counter(shape(d.get("uri", "")) for _, d in rows)
    print("# by path shape"); [print("  ", n, k) for k, n in c.most_common(25)]
    dur = collections.defaultdict(list)
    for _, d in rows:
        try: dur[d.get("status")].append(float(d.get("duration") or 0))
        except ValueError: pass
    for st, v in dur.items():
        v.sort(); print(f"# status {st}: n={len(v)} p50={v[len(v)//2]:.2f}s p90={v[int(len(v)*.9)]:.2f}s max={v[-1]:.2f}s")
    per_min = collections.Counter(time.strftime('%H:%M', time.gmtime(t / 1e9)) for t, _ in rows)
    print("# per minute", " ".join(f"{k}={v}" for k, v in sorted(per_min.items())))
    print("# sample")
    for t, d in sorted(rows)[:: max(1, len(rows) // 40)]:
        keep = {k: d.get(k) for k in ("status", "uri", "duration", "client", "network", "asn_org", "country", "user_agent", "referer")}
        print(time.strftime('%H:%M:%S', time.gmtime(t / 1e9)), json.dumps(keep)[:400])
    for svc in ("uscode-frontend", "uscode-reader", "uscode-api", "uscode-web"):
        got = lines(f'{{service_name="{svc}"}} |~ "(?i)error|exception|timeout|killed|oom|ECONN|heap"', s, e, 200)
        print(f"\n# {svc} error lines: {len(got)}")
        for t, l in sorted(got)[:30]:
            print(time.strftime('%H:%M:%S', time.gmtime(t / 1e9)), l[:300])
