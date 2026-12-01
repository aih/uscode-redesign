import json, sys, time, urllib.parse
sys.path.insert(0, "deploy/grafana")
from apply import Grafana, require_env

g = Grafana(*require_env())
_, payload = g.call("GET", "/api/datasources")
uid = [s for s in payload if s["type"] == "loki" and s["name"].endswith("-logs")][0]["uid"]

def loki(path, params):
    q = urllib.parse.urlencode(params)
    _, p = g.call("GET", f"/api/datasources/proxy/uid/{uid}/loki/api/v1/{path}?{q}", ok=(400,))
    return p

now = int(time.time())
start = now - 30 * 3600
E = '{service_name="edge-proxy"} | json | site="uscode.linkedlegislation.org"'

def metric(expr, step="3600", s=start):
    p = loki("query_range", {"query": expr, "start": s, "end": now, "step": step})
    print("\n##", expr)
    if not isinstance(p, dict) or "data" not in p:
        print(p); return
    for r in p["data"]["result"]:
        print(r["metric"], " ".join(f"{time.strftime('%d/%H', time.gmtime(float(t)))}={float(v):.0f}" for t, v in r["values"]))

def instant(expr):
    p = loki("query", {"query": expr, "time": now})
    print("\n## instant", expr)
    if not isinstance(p, dict) or "data" not in p:
        print(p); return
    for r in sorted(p["data"]["result"], key=lambda r: -float(r["value"][1]))[:25]:
        print(r["metric"], r["value"][1])

metric(f'sum by (area) (count_over_time({E} | outcome="served" [1h]))')
metric(f'sum by (pinned) (count_over_time({E} | area="reader" | outcome="served" [1h]))')
metric(f'sum by (status) (count_over_time({E} | area="api" [1h]))')
metric(f'count(sum by (client_ip) (count_over_time({E} | area="reader" [1h])))')
instant(f'topk(20, sum by (asn_org) (count_over_time({E} | area="reader" | outcome="served" [1h])))')
instant(f'topk(20, sum by (country) (count_over_time({E} | area="reader" | outcome="served" [1h])))')
instant(f'topk(15, sum by (user_agent) (count_over_time({E} | area="reader" | outcome="served" [1h])))')
instant(f'topk(10, sum by (client_ip) (count_over_time({E} | area="reader" [1h])))')
# 7 days daily
metric(f'sum by (outcome) (count_over_time({E} | area="reader" [1d]))', step="86400", s=now - 8 * 86400)
