import json, sys, time, urllib.parse
sys.path.insert(0, "deploy/grafana")
from apply import Grafana, require_env

g = Grafana(require_env("GRAFANA_URL"), require_env("GRAFANA_TOKEN"))
_, payload = g.call("GET", "/api/datasources")
logs = [s for s in payload if s["type"] == "loki"]
print("loki sources:", [s["name"] for s in logs])
uid = [s for s in logs if s["name"].endswith("-logs")][0]["uid"]

def loki(path, params):
    q = urllib.parse.urlencode(params)
    _, p = g.call("GET", f"/api/datasources/proxy/uid/{uid}/loki/api/v1/{path}?{q}", ok=(400,))
    return p

now = int(time.time())
start = now - 14 * 3600
print("service names:", loki("label/service_name/values", {"start": start * 10**9, "end": now * 10**9}))
E = '{service_name="edge-proxy"} | json | site="uscode.linkedlegislation.org"'

def metric(expr, step="3600"):
    p = loki("query_range", {"query": expr, "start": start, "end": now, "step": step})
    print("\n##", expr)
    if not isinstance(p, dict) or "data" not in p:
        print(p); return
    for s in p["data"]["result"]:
        print(s["metric"], " ".join(f"{time.strftime('%H', time.gmtime(float(t)))}h={float(v):.0f}" for t, v in s["values"]))

metric(f'sum by (status) (count_over_time({E} | area="reader" | outcome="server-error" [1h]))')
metric(f'sum by (outcome) (count_over_time({E} | area="reader" [1h]))')
metric(f'sum by (client, network) (count_over_time({E} | area="reader" | outcome="server-error" [1h]))')
metric(f'sum by (method) (count_over_time({E} | area="reader" | outcome="server-error" [1h]))')
metric(f'quantile_over_time(0.5, {E} | area="reader" | outcome="server-error" | unwrap duration [1h]) by (status)')

def lines(expr, n=60):
    p = loki("query_range", {"query": expr, "start": start, "end": now, "limit": n, "direction": "backward"})
    print("\n## lines", expr)
    if not isinstance(p, dict) or "data" not in p:
        print(p); return
    out = [(t, l) for s in p["data"]["result"] for t, l in s["values"]]
    for t, line in sorted(out)[-n:]:
        try:
            d = json.loads(line)
            keep = {k: d.get(k) for k in ("status", "method", "uri", "duration", "client", "network", "country", "referer")}
            print(time.strftime('%H:%M:%S', time.gmtime(int(t) / 1e9)), json.dumps(keep)[:350])
        except Exception:
            print(t, line[:350])

lines(f'{E} | area="reader" | outcome="server-error"', 60)
lines(f'{E} | area="reader" | outcome="server-error" | client="browser" | network="isp"', 40)
lines(f'{E} | area="reader" | method="POST"', 20)
for svc in ("uscode-api", "uscode-frontend", "uscode-reader"):
    lines(f'{{service_name="{svc}"}} |~ "(?i)error|exception|timeout"', 15)
