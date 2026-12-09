"""Temporary, read-only: where the reader's 5xx on 2026-12-09 came from (pass 2)."""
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

def ts(s):
    return int(time.mktime(time.strptime(s, "%Y-%m-%dT%H:%M")) - time.timezone)

def lines(expr, s, e, limit=6000):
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
    return sorted(out)

def shape(path):
    path = path or ""
    base, _, q = path.partition("?")
    base = re.sub(r"/t\d+[a-z]?", "/t*", base)
    base = re.sub(r"/s[0-9A-Za-z%\-\.]+", "/s*", base)
    base = re.sub(r"/(ch|subch|pt|subpt|div|subdiv|subtitle|app)[0-9A-Za-z\-\.]*(?=/|$)", lambda m: "/" + m.group(1) + ("*" if m.group(0) != "/app" else ""), base)
    keys = ",".join(sorted(k.split("=")[0] for k in q.split("&") if k)) if q else ""
    return base[:70] + (("?" + keys) if keys else "")

E_ALL = '{service_name="edge-proxy"} | json'
E = E_ALL + ' | site="uscode.linkedlegislation.org"'
for label, s, e in (("morning", "2026-12-09T09:10", "2026-12-09T09:50"),
                    ("afternoon", "2026-12-09T16:10", "2026-12-09T16:30")):
    s, e = ts(s), ts(e)
    print(f"\n\n######## {label}", flush=True)
    rows = []
    for t, l in lines(E_ALL, s, e):
        try: d = json.loads(l)
        except Exception: continue
        try: dur = float(d.get("duration") or 0)
        except ValueError: dur = 0
        rows.append((t, d, dur))
    print(f"# {len(rows)} edge lines (all sites)")
    per_min = collections.defaultdict(collections.Counter)
    for t, d, dur in rows:
        m = time.strftime('%H:%M', time.gmtime(t / 1e9))
        per_min[m][(d.get("site", "?")[:8], d.get("area"), d.get("outcome"))] += 1
    print("# per minute: site/area/outcome counts")
    for m in sorted(per_min):
        print(m, " ".join(f"{a}/{b}/{c}={n}" for (a, b, c), n in sorted(per_min[m].items(), key=lambda x: -x[1])[:8]))
    us = [r for r in rows if r[1].get("site") == "uscode.linkedlegislation.org"]
    err = [r for r in us if r[1].get("outcome") == "server-error"]
    print("\n# 5xx by path shape")
    for k, n in collections.Counter(shape(d.get("_entry")) for _, d, _ in err).most_common(20): print("  ", n, k)
    print("\n# all uscode requests by path shape (area, count, p50 dur, n>=10s)")
    by = collections.defaultdict(list)
    for _, d, dur in us: by[(d.get("area"), shape(d.get("_entry")))].append(dur)
    for (a, k), v in sorted(by.items(), key=lambda x: -len(x[1]))[:30]:
        v.sort(); print("  ", a, len(v), f"{v[len(v)//2]:.2f}s", sum(x >= 10 for x in v), k)
    print("\n# slowest requests (>=10s) that were NOT 5xx, and first 5xx: chronological sample")
    slow = [r for r in us if r[2] >= 10]
    for t, d, dur in slow[:: max(1, len(slow) // 50)]:
        print(time.strftime('%H:%M:%S', time.gmtime(t / 1e9)), d.get("status"), f"{dur:.1f}s", d.get("network"), d.get("asn_org"), (d.get("user_agent") or "")[-40:], (d.get("_entry") or "")[:150])
    print("\n# statutes site in window by outcome:", collections.Counter((d.get("outcome"), d.get("status")) for _, d, _ in rows if "statutes" in (d.get("site") or "")).most_common(10))
    for svc in ("uscode-api", "statutes-api"):
        got = lines(f'{{service_name="{svc}"}}', s, e, 3000)
        print(f"\n# {svc}: {len(got)} lines; level/status mix:")
        c = collections.Counter()
        slowapi = []
        for t, l in got:
            try: d = json.loads(l)
            except Exception: c["nonjson"] += 1; continue
            c[(d.get("level") or d.get("severity"), d.get("status") or d.get("status_code"))] += 1
            for k in ("duration_ms", "duration", "elapsed_ms", "latency_ms"):
                if k in d:
                    try: slowapi.append((float(d[k]), t, l))
                    except (TypeError, ValueError): pass
        print("  ", c.most_common(12))
        for t, l in got[:: max(1, len(got) // 8)]: print("   sample", time.strftime('%H:%M:%S', time.gmtime(t / 1e9)), l[:300])
        for v, t, l in sorted(slowapi, reverse=True)[:12]: print("   slow", time.strftime('%H:%M:%S', time.gmtime(t / 1e9)), l[:300])
