# Deployment status — uscode.linkedlegislation.org

Live state of the demo deployment and what is still owed. Design lives in
[ADR-0020](adr/0020-deploy-one-ec2-box-compose-caddy.md) and
[ADR-0035](adr/0035-images-from-ecr-deploys-from-actions.md); the runbook is
[deploy.md](deploy.md). This file is the *current* picture — delete it once the site is
settled and the interesting parts have moved into deploy.md.

**Last updated:** 2026-09-20 — a distributed scrape from 11,835 addresses took the site down for
about four hours on 2026-09-19 and left it failing a probe every hour or two; the reader is now
served only to a client that carries a cookie (ADR-0088), and the daily poll reads the *current*
release point from its own page (ADR-0087), which is why this site was five release points behind
the source. See [The scrape](#the-scrape-2026-09-19-adr-0088). Before that,
2026-09-18 — the root volume filled with unbounded Docker logs, the site served
502 for about four hours, and the same full disk stopped SSM reaching the box to repair it; see
[The full root disk](#the-full-root-disk-2026-09-18-adr-0086). The root volume is now 40 GB, disk
metrics are published for the first time, and container logs are capped. Before that,
2026-09-16 — title 42 at release point 119-102 was half loaded on the box for six
days and served as if loaded; see [The half-loaded title](#the-half-loaded-title-2026-09-10-adr-0082),
and [Still owed](#still-owed) opens with the two hand steps that finish the repair. Before that,
2026-09-02 — the PWA phases (ADR-0079, ADR-0080, ADR-0081) are merged and not yet
deployed; [Still owed](#still-owed) now opens with the manual install pass on real devices, which no
CI emulation can stand in for. Before that, 2026-09-01 — the version-change annotations (ADR-0074)
are back-filled on the box, 489,738 change rows in 1,295s, and its report agrees with the
development corpus's on every leaf but `generated_at`. Before that,
2026-08-31 — that backfill was owed. Before that, 2026-08-19 — the site was down
for about ten hours and every alarm read `OK`;
see [The outage](#the-outage-2026-08-19-adr-0073). Before that, 2026-08-13 — the classification rows
are loaded on the box (144,837 of them) and the pages that serve them were waiting on a deploy; that
deploy has since happened and `/app/classification` answers 200. Before that,
2026-08-06 — the documentation audit reconciled the contradictions this file had
accumulated as a running narrative. The sections below are written in the order the work happened,
so an earlier passage may state a position a later one supersedes; where that happens the earlier
passage now names the later one. The state of record is:

- The search index is complete on the box — 489,578 documents, 65,929 current, 423,649 superseded,
  built 2026-08-02. `?release=` search reaches back through superseded text.
- PRs #17 and #18 are merged; the streaming fix is in the running image, not copied into a
  container.
- The 160- and 9-document shortfalls against the database counts are ADR-0021, not a failed run.
- The site is watched by something that asks whether it answers (ADR-0073). Before 2026-08-19 nothing
  did, and the gap was measured rather than theorised: ten hours of total outage under six green
  alarms.

Before that: the crawl that had the box pinned, and the daily check proving itself unattended
(2026-08-03).

## The box

| | |
|---|---|
| Instance | `i-06b433caacd78fd96`, t4g.large, us-east-1 |
| Elastic IP | **52.1.30.78** |
| Security group | `sg-028b6e6362978d1c3` — 80 and 443 only, no SSH |
| Access | SSM only (`aws ssm start-session --target i-06b433caacd78fd96`) |
| Volumes | 40 GB root (grown from 20 on 2026-09-18, ADR-0086) + 120 GB gp3 at `/var/lib/uscode`, mounted **by UUID** (`DeleteOnTermination=false`). A third 40 GB volume on this box is the statutes site's. |
| Repo on box | `/home/ec2-user/uscode-redesign`, `.env` beside it (mode 600, secrets generated on the box) |
| Logs | `/var/lib/uscode/logs/` — `deploy.log`, `backup.log`, `purge.log` |
| AWS profile | `uscode-admin` = IAM user `linkedlegislation-deploy` |

## The site is live

`https://uscode.linkedlegislation.org` — DNS in Route 53 (Namecheap delegates the zone to AWS),
certificate issued by Let's Encrypt on the first attempt after the record appeared. Smoke-tested
against the live host:

| check | result |
|---|---|
| TLS | verified, `CN=uscode.linkedlegislation.org`, issuer Let's Encrypt |
| `/health` | 200 in 0.61 s |
| citation URL, `Accept: text/html` | 200 → `/app/us/usc/t16/s45f/c/5?date=…` (the reader) |
| citation URL, `Accept: application/json` | 200 → `/api/v1/us/usc/t16/s45f/c/5` |
| reader content | `§ 45f Mineral King Valley addition authorized · 119-102not101` |
| search | real corpus — "conservation" returns `/us/usc/t16/s3831` "Conservation reserve" |
| cache, pinned (ADR-0018) | `public, max-age=31536000, immutable` |
| cache, unpinned | `public, max-age=300` |
| CSP / HSTS / nosniff / frame-deny (ADR-0030) | all present |
| diff rate limit (ADR-0029) | burst served, then `429` with `Retry-After: 4`, then recovery |

**`HEAD` returns 405 where `GET` returns 200** on `/api/v1`, live — CLAUDE.md's recorded debt,
confirmed rather than discovered. It matters the moment a CDN or uptime monitor is put in front,
because both probe with HEAD by default.

## What is left for you

- **Telemetry (ADR-0089, ADR-0090).** Done on 2026-10-03: both sites export, and the deploy log's
  `otel-check` lines report `grafana: 200`. `OTEL_EXPORTER_OTLP_HEADERS` is
  `Authorization=Basic%20<base64 of instance-id:glc_token>`, the whole string, without quotes.
  The dashboard and alert rules are applied by the Grafana workflow from `deploy/grafana/`, with
  the `GRAFANA_URL` and `GRAFANA_TOKEN` secrets (a service account with the Admin role; Editor is refused `datasources:read`).
  The weekly summary (`.github/workflows/weekly-summary.yml`, Mondays 13:07 UTC) mails through
  `uscode-alerts` and needs `deploy/admin-grant.sh` re-run once for `sns:Publish`.
- **Traffic sources (ADR-0097).** Each deploy now starts `alloy`, which ships the edge's access
  log to Loki as `{service_name="edge-proxy"}`; the deploy log's "starting the edge log shipper"
  section says whether it started. Owed: the first deploy's check that the "Traffic sources"
  dashboard fills, and `sudo bash deploy/install-crons.sh` once for the monthly GeoIP refresh.

**One thing.** The manual install pass on real devices, once the PWA phases deploy — the first
item under [Still owed](#still-owed), which is otherwise a record of finished work as of
2026-09-01: the classification tables and the pages that serve them, and the ADR-0074
version-change backfill. Nothing in this section is blocking: the demo video (ADR-0038) is live
and everything else here was already done.

- **The demo video is live**, at
  [`/app/demo`](https://uscode.linkedlegislation.org/app/demo). `s3://uscode-mirror-dreamproit/usc/demo/`
  holds `uscode-demo.mp4` (3.2 MB), `uscode-demo.vtt` and `poster.png`; the box has them at
  `/var/lib/uscode/demo`, mounted read-only at `/app/static/demo`. Verified in a browser against the
  live host on 2026-08-03: 160 s, `readyState` 4, playing, with all 32 caption cues loaded and
  showing, and the mp4 answering a range request with `206` so seeking works.

  **It did not work on the first deploy, and the reason is worth keeping.** `deploy-on-box.sh` runs
  `compose run api` for the migration *before* it fetches the video, and that instantiates the api
  service — including its volumes — so Docker created `/var/lib/uscode/demo` **owned by root**. The
  fetch runs as `ec2-user`, `mkdir -p` succeeded because the directory already existed, and every
  write failed with `EACCES`. The page rendered and all three assets 404'd.

  What made it slow to see was the reporting, not the permission: the fetch treated *every* failure
  as "not published yet — skipping", so the deploy log said reassuringly that nobody had recorded a
  demo while the truth was that it could not write the one it had just downloaded. Both are fixed —
  the fetch now takes ownership when the directory is not writable, and distinguishes a missing
  object (`s3api head-object`) from a failed write, which is an `ERROR` line and a non-zero exit.
  Ownership on the box was corrected in place, so this does not recur there; the fix is for the next
  box.

  To publish a *re-recorded* video without a code deploy, `deploy/publish-demo.sh` prints the exact
  command. It needs `AWS_PROFILE=uscode-admin` (SSM is the deploy identity, not the mirror one that
  owns the upload, and not `default`, whose credentials on this workstation are invalid),
  `--instance-ids` resolved from the tag rather than `--targets`, and `sudo -iu ec2-user` because
  the checkout is `~ec2-user/uscode-redesign` and SSM runs as root.

Both items this section held on 2026-08-02 are done, confirmed on 2026-08-03:

- **The alarm email is confirmed.** `deploy/alerts-status.sh` now reports
  `confirmed: 1, pending: 0, deleted: 0` and exits 0. Someone will actually receive an alarm from
  this site, for the first time. Re-check any time with
  `AWS_PROFILE=uscode-admin bash deploy/alerts-status.sh`; if it ever reads 0 again, re-send with
  `ALERT_EMAIL=arihershowitz@gmail.com RESEND=1` in front of it.
- **The SNS grant is in place.** `deploy/admin-grant.sh` was re-run under an admin profile — proven
  by the fact that `alerts-status.sh` above works at all, since it needs `sns:ListTopics` on
  `Resource: "*"` plus `ListSubscriptionsByTopic` and `GetSubscriptionAttributes`, and those are
  exactly what the re-run added.

**Delivery is proven, not just wired.** Ari confirmed on 2026-08-03 that the alarm mail from AWS
arrives. That closes the loop this file has been tracking since the topic was found with zero
confirmed subscribers: the alarms exist, they point at the topic, the topic has a confirmed
subscriber, and a human receives what it sends. Every link has now been checked rather than
assumed — which is the whole reason `deploy/alerts-status.sh` exists, since five alarms wired to a
topic nobody is subscribed to look exactly like five working ones.

To re-prove it after any change to the topic or its subscriptions (it sends real mail):

```bash
aws cloudwatch set-alarm-state --alarm-name uscode-status-check-failed \
  --state-value ALARM --state-reason 'testing delivery' --region us-east-1
```

`uscode-cpu-credits-low` has been reading `ALARM`, and until 2026-08-03 that was recorded here as
*"the alarm being right — if it is still in alarm after a quiet day, the instance is undersized"*.
It was in alarm after a quiet day, and the instance is not undersized: **it was serving a crawl**
(see below). Expect it to clear as the crawlers back off; if it does not, that is when the
undersizing reading becomes the right one.

## The scrape (2026-09-19, ADR-0088)

About four hours of total outage on 2026-09-19 — 232 consecutive failed watchdog probes,
`api=000 app=000`, recovering at 14:22 UTC — then a failed probe every hour or two through
2026-09-20. `uscode-cpu-credits-low` went into alarm at 15:37 PT on the 19th and stayed there: with
the credit balance empty, a t4g.large runs at its 30% baseline, and the reader's renders queue
behind that.

One hour of this project's proxy log, 2026-09-20 12:22–13:22 UTC:

| | |
|---|---|
| requests | 15,307 |
| distinct client addresses | 11,835 (1.3 requests each) |
| distinct /16s | 3,758 |
| carrying `?release=` or `?date=` | 12,895 (84%) |
| `/app` requests | 14,400 |
| `/app` requests carrying a `Cookie` header | **0** |
| asset requests | **21** |
| `Accept: */*` with no `Sec-Fetch-*` headers | 9,726 |

Every request presented a plausible Chrome `User-Agent`, so ADR-0037's crawler list matched none of
it; at 1.3 requests per address, every one of ADR-0029's per-caller buckets was full when it
arrived. It is the same ~25-million-page permutation space measured twice before, behind a rotating
address pool.

**What was deployed.** The proxy answers a request for `/app*` with no `usc_h` cookie with a 403
that sets it and reloads once (ADR-0088). `/api/v1` is not gated; the routes that pin a release
point carry one budget shared by every caller outside the deployment instead. The box's `.env` sets
`USC_GATE_HOST`, `USC_GATE_COOKIE` and `USC_GATE_TOKEN`; `deploy/watchdog.sh` sends the cookie, and
without that its probe would read the gate as an outage and recreate the containers every ten
minutes.

**Measured after the deploy**, eight minutes of the proxy log: 318 of 351 requests answered 403 at
the proxy, `api` 3.19% → 0.95% CPU, `frontend` 1.76% → 0.02%, `db` 5.63% → 0.19%, load average
1.09 → 0.71.

Re-check it with:

```bash
curl -sD- -o /dev/null https://uscode.linkedlegislation.org/app/us/usc/t16/s45f | head -1   # 403
curl -s -o /dev/null -w '%{http_code}\n' -b usc_h=1 \
  https://uscode.linkedlegislation.org/app/us/usc/t16/s45f                                  # 200
```

**Not done, and deliberately** (ADR-0088): no address blocks — the top two /16s are a quarter of
the traffic and the rest is 3,756 more; no defence against a scraper that keeps cookies, which is
one line of their code, and the next rung is a proof-of-work interstitial or a CDN challenge in
front of the box; no bigger instance to serve a scrape with.

## The full root disk (2026-09-18, ADR-0086)

The site served 502 from about 04:26 to 09:21 EDT. The 20 GB **root** volume was 100% full — 7.36 GB
of unbounded Docker container logs (`edge-caddy-1` alone 4.66 GB), `overlay2` 7.6 GB,
`/var/log/journal` 2.0 GB — so Docker could not start the containers.

**The same full disk removed every way in.** The SSM agent cannot write the script for a Run Command
document on a full filesystem, so `send-command` failed in a millisecond with no output, and the
session worker would not start either. Cron kept running the watchdog — it writes to the *data*
volume — which is why `SiteUp=0` published correctly the whole time and its ~20 restarts all failed.

**Nothing had ever watched the root volume.** `uscode-disk-high` was dimensioned on
`path=/var/lib/uscode` only, and that metric had published **no datapoints for the life of the box**:
the CloudWatch agent was installed by hand with memory configured and disk never written. With
`treat-missing-data: notBreaching`, that silence read as health.

What is different now:

- Root volume **20 GB → 40 GB** (not reversible — EBS volumes cannot shrink). 30 GB free.
- Container logs capped at **50m × 3**, in `docker-compose.prod.yml` and in `/etc/docker/daemon.json`
  so containers this repository does not define are covered too.
- `uscode-root-disk-high` on `path=/`, and both disk alarms now `treat-missing-data: breaching`.
- `reintro-disk-high` on `path=/var/lib/reintro` (the reintroductions site's volume, same threshold and
  missing-data treatment), defined in `deploy/alarms.sh`; its path is in `deploy/cloudwatch-agent.json`.
- The agent's config is `deploy/cloudwatch-agent.json`, installed by
  `deploy/install-cloudwatch-agent.sh` from `bootstrap-box.sh`.
- `/etc/fstab` mounts the data volume **by UUID** (see below).

**A full disk cannot grow itself.** The volume was resized before the repair and `growpart` never
ran, because cloud-init dies on `ENOSPC` writing its own `status.json` before reaching the resize
module. The repair needed the volume detached and attached to a rescue instance in the same
availability zone, cleaned there, then reattached as `/dev/xvda`.

**The repair exposed a second fault.** `/etc/fstab` named the data volume `/dev/nvme1n1`. Detaching
and reattaching the root volume reordered the NVMe devices, so that name became the *statutes*
volume, which then mounted at `/var/lib/uscode`. The uscode database started on the statutes
cluster (`role "uscode" does not exist`) while the statutes database was already running on it —
two postmasters on one data directory for about thirty seconds, which `postmaster.pid` did not
prevent because each container has its own PID namespace. It wrote three buffers and shut down
cleanly; the statutes database was checked afterwards and reads correctly. `bootstrap-box.sh` now
writes the UUID and refuses to continue if the mount is not the volume it meant.

**Two IAM findings.** `ssm:StartSession` authorizes against both the instance *and* the session
document; only the instance was allowed, so Session Manager — the one remaining way in — was denied.
The denial names the **account-owned** ARN, so granting the AWS-owned form alone is not enough. And
`admin-grant-bootstrap-policy.json` is still attached to `linkedlegislation-deploy`; it was meant to
be detached after setup, and detaching it is owed.

Still owed from this: the five `statutes-at-large-*` containers have no log limits — that repository
needs the same anchor, and the daemon default reaches them only when they are next recreated.

## The outage (2026-08-19, ADR-0073)

**The site served nothing for about ten hours and every alarm read `OK`.** Roughly 12:00 to 22:15
UTC. TCP connections were accepted, so it presented as a hang rather than a refusal: every request
timed out after 25 seconds having received zero bytes.

The box was healthy throughout, which is why nothing fired:

| | |
|---|---|
| load average | 0.73 on 2 vCPUs |
| root / data volume | 44% / 37% |
| memory | 2 GB free, 6 GB swap barely touched |
| api container CPU | 2.1% |
| Postgres CPU | 0.0% |
| CloudWatch alarms in ALARM | **0 of 6** |

What was actually wrong, in three measurements:

- The api container's Docker healthcheck had a **failing streak of 2,710** — ten hours at one probe
  every thirteen seconds. A Docker healthcheck's only effect is the word `unhealthy` in `docker ps`.
- Its log repeated one exception: `QueuePool limit of size 5 overflow 10 reached, connection timed
  out, timeout 30.00` — SQLAlchemy's untouched defaults.
- `pg_stat_activity` held **fifteen backends `idle in transaction`**, every one on `ClientRead`, the
  oldest 8m43s. The whole pool, held by requests whose clients were long gone. FastAPI closes a
  dependency's session after the response is sent, so a response that is never sent is a session
  that is never closed — and Postgres holds that state forever. **It does not recover when the load
  eases**, which is why ten hours of it followed a busy few minutes.

The traffic was **Meta's `meta-externalagent`** walking the `?release=` axis: 7,155 of 7,172
requests in the hour, spread over ~60 addresses in `57.141.0.0/24` at about two requests per minute
each. It had fetched `/robots.txt` **21 times in 24 hours**, been served `Disallow: /`, and crawled
anyway. ADR-0037's crawl again, by an agent that does not stop when asked — and the per-address rate
means ADR-0029's per-caller limits would never have fired.

**The pages were never slow.** Measured after recovery against the same URLs it was requesting:
0.42s, 0.74s, 1.01s, 0.33s. This outage consumed no resource anything was watching.

### What changed

| | |
|---|---|
| `deploy/Caddyfile` | declared crawlers get 403 before either backend or the database |
| `storage/session.py` | `statement_timeout` 20s, `idle_in_transaction_session_timeout` 30s, per transaction |
| `db/base.py` | pool 10+20, `pool_pre_ping`, and `pool_timeout` **30s → 2s** so it sheds rather than queues |
| `docker-compose.prod.yml` | `--limit-concurrency 64` — past that, an immediate 503 |
| `deploy/Caddyfile` | `dial_timeout` / `response_header_timeout` on both upstreams |
| `deploy/watchdog.sh` | every minute: probe, publish `USCode/SiteUp`, restart after three failures |
| `deploy/alarms.sh` | `uscode-site-down`, `treat-missing-data breaching` |

After the fix: crawler traffic **7,155/hour → ~60/hour, all 403**; `idle in transaction` **15 → 0**;
api container `healthy`; reader pages 200 in under half a second.

Check the watchdog and its alarm:

```bash
# on the box — a successful probe writes nothing, so an empty log is the good case
tail /var/lib/uscode/logs/watchdog.log
sudo -u ec2-user env PROBE_ONLY=1 bash deploy/watchdog.sh; echo "exit=$?"

AWS_PROFILE=uscode-admin aws cloudwatch describe-alarms \
  --alarm-names uscode-site-down --region us-east-1 \
  --query 'MetricAlarms[0].{State:StateValue,Reason:StateReason}'
```

**The watchdog can restart a container someone is mid-way through debugging.** It takes the deploy
lock, so it will not fight a deploy, and nothing else holds it off — run with `PROBE_ONLY=1` or
comment the cron line in `/etc/cron.d/uscode` while investigating.

## The crawl (ADR-0037)

**The box was pinned by ClaudeBot and GPTBot, and there was no `robots.txt` at all.** One hour of
the proxy log on 2026-08-03:

| | |
|---|---|
| requests | **43,068** (~12/s sustained) |
| ClaudeBot | 33,937 (79%) |
| GPTBot | 9,079 (21%) |
| everything from a human browser | **~48** |
| carrying `?release=` | 36,465 (**85%**) |
| requests for `/robots.txt` | 5, all 404 |

The 85% is the tell: the crawlers had found the version dimension, and behind it are 65,938 sections
× 382 release points ≈ 25 million reader pages, plus 96,185,732 `?id=` guids. No crawl budget
finishes that, so the load had no natural end — load average 2.06 on 2 vCPUs with nobody reading
the site, which is what kept `uscode-cpu-credits-low` in alarm and, on a `t4g` in unlimited mode,
what was being billed.

Fixed by serving `robots.txt` from the Caddyfile with `Disallow: /` — blunt on purpose while the
site is a demo, with the shaped version (index the ~66k current-text sections, refuse the
permutation space) written down in ADR-0037 as the thing to come back to. Check it with
`curl -s https://uscode.linkedlegislation.org/robots.txt`.

**It worked, and immediately.** Both crawlers fetched the new file within minutes and stopped:

| | before | 3 hours after |
|---|---|---|
| requests | ~718/min | **~0.5/min** (16 in 30 minutes) |
| load average | 2.06 | **0.12** |
| `api` container CPU | 132% | **0.12%** |

`uscode-cpu-credits-low` was **still in `ALARM`** at the end of that session, with its state
unchanged since 2026-08-02 — the balance has to climb back over 60 to clear, and on a `t4g` in
unlimited mode newly earned credits repay the accrued surplus before they rebuild the balance. With
the box now essentially idle it should clear on its own. **If it is still in alarm after a full quiet
day, that is worth a second look** — and this time the undersizing reading really would be the one
left standing.

**Two deployment bugs fell out of shipping it, and both were live before this.**

- **Nothing in the deploy ever restarted the proxy.** `deploy/Caddyfile` is a bind mount, and
  `compose up -d` recreates a container when its *service definition* changes — a mounted file's
  bytes are not that. Caddy reads its config once, at start. So every Caddyfile change since the
  box was built would have reached it (`git checkout --force`) and then sat there unserved, under a
  green deploy.
- **`caddy reload` is the obvious fix and does not work.** A single-file bind mount binds an
  *inode*, not a path, and `git checkout` replaces the file rather than rewriting it — so the new
  bytes land on an inode nothing in the container is looking at. Measured: `docker inspect` still
  lists the mount while `/etc/caddy/Caddyfile` is *gone* inside the container. Reload would have
  reloaded the wrong file and exited 0. `deploy-on-box.sh` now force-recreates the proxy and then
  greps the served `robots.txt` over `--resolve` to prove the running config is the repository's.

Also: the Caddyfile is now validated in CI (`caddy validate`) beside the compose file. A syntax
error in it is caught by no image build and no compose parse, and would surface as a proxy that will
not start — taking both surfaces down *after* the deploy replaced the running config.

Everything else that needed a human is done: the Route 53 A record exists, Caddy holds a
certificate, and #17 and #18 are merged — so the reindex streaming fix is baked into the running
image rather than copied into a container.

## What is already done

- **Provisioned**: security group, instance, Elastic IP, instance profile `uscode-site`,
  IMDSv2 with `HttpPutResponseHopLimit=2`.
- **IAM**: group `uscode-deploy` + policy, role `uscode-site`, GitHub OIDC provider, role
  `uscode-github-deploy`; repo variable `AWS_DEPLOY_ROLE_ARN` set.
- **ECR**: `uscode-api` and `uscode-frontend`, with lifecycle policies (untagged expire after 7
  days, keep the 10 most recent).
- **Images**: built for arm64 by Actions and pushed; the stack runs them.
- **Stack up**: api, db, opensearch, frontend, proxy — all healthy, migrations applied.
- **Alarms**: five on the `uscode-alerts` topic — CPU, CPU credit balance, status check, network
  out, disk. CloudWatch agent installed and publishing disk and memory.
- **Crons** (`/etc/cron.d/uscode`): the daily source check (ADR-0036) and the weekly
  `purge_login_failures` that nothing had ever scheduled. A nightly `pg_dump` was the third until
  2026-08-03 — it now runs from `update-corpus.sh` when the corpus actually changes ("The backup
  follows the data", below). The hand-typed ones existed nowhere else; all of it is now written by
  **`deploy/install-crons.sh`**, which `bootstrap-box.sh` calls, so a rebuilt box arrives with its
  schedule instead of arriving without one and looking fine. **Run that script on the box after any
  edit to it**, since `deploy-on-box.sh` does not touch `/etc/cron.d`.
- **Repo is public** — the box clones it with no credentials. Verified beforehand that no
  secrets are in the tree or in any of the 206 commits of history.

## Where the corpus stands

**Restored and verified.** The seed dump (2.33 GB compressed) was uploaded to
`s3://uscode-mirror-dreamproit/usc/db/uscode-2026-08-01.dump` and restored in 24 minutes with
`pg_restore -j 3`, no errors. Every count matches CLAUDE.md exactly:

| | on the box | expected |
|---|---|---|
| titles | 58 | 58 |
| release points | 382 | 382 |
| distinct sections | 65,938 | 65,938 |
| `section_versions` | 489,738 | 489,738 |
| `section_release_map` | 5,466,652 | 5,466,652 |
| `guid_map` | 96,185,732 | 96,185,732 |
| title-releases | 3,153 | 3,153 |
| `structure_nodes` | 9,916 | — |

`users` and `auth_sessions` are both **0**, so the account exclusion did what it was meant to.
Alembic reports `a2f0edc8f5e2 (head)` and migrated nothing, which is the check that the dump was
taken on the same schema the running image expects. On disk: 22 GB, smaller than the 27 GB the
development database occupies because a fresh restore carries no dead tuples.

**That dump deliberately excludes the accounts tables.** The local database held 1,301 users and
1,343 sessions left over from test runs, and ADR-0034 turned accounts off in the *reader* only —
`POST /api/v1/auth/signup` and the login routes still answer a direct caller — so restoring them
would have put test credentials on the public site. Schema comes across, rows do not. This does
**not** apply to the nightly backup cron, which dumps everything because restoring production
should restore real accounts.

Worth knowing for next time: `docker-compose.prod.yml` tunes `shared_buffers` and `work_mem` but
leaves `maintenance_work_mem` at Postgres's 64 MB default, and the restore spends most of its wall
clock building one index — `guid_map`'s primary key over 96,185,732 rows — inside that budget. On
an 8 GB box a few hundred MB would be safe and would cut it substantially. Not changed mid-restore,
because the setting is read per session and altering it would have meant interrupting the job to
gain time on a job already running.

## Search index

**The deploy rebuilds the index when the mapping changes (ADR-0051).** `deploy-on-box.sh` runs
`python -m ingest.reindex_search --if-changed` after the stack is up. It compares the mapping this
image declares against the fingerprint stamped in the live index's `_meta` and does nothing unless
they differ — two requests on an ordinary deploy.

When they do differ it builds the new generation under a name of its own
(`uscode_sections_<fingerprint>`) and moves the alias in one call at the end, so **search stays up
throughout**: a query issued during the rebuild reads the old index, and the next one reads the new.
A failure leaves the alias where it was, which is why the step is not fatal to the deploy — the site
keeps the index it had.

The one exception is the **first** run against this box, where `uscode_sections` is still a concrete
index rather than an alias. The two cannot share a name, so the index is deleted immediately before
the alias is created: a gap of one round trip, once. Every rebuild after it is gapless.

Verify by hand:

```bash
# on the box — what the live index was built from, and whether it is current
docker compose -f docker-compose.prod.yml run --rm --no-deps api \
    uv run python -c "
from ingest import search_sync as s
from storage.search import get_search_client
c = get_search_client()
print('stale:', s.stale_aliases(c) or 'nothing — the mapping is current')
"
# force it, if you ever need to
docker compose -f docker-compose.prod.yml run --rm --no-deps api \
    uv run python -m ingest.reindex_search --if-changed
```

`--if-changed` indexes current text only (66k documents). `--all-versions` had the memory problem
described below; it was fixed, and the full pass has since completed — see *Done — the whole corpus
is indexed* further down, which is the state of record.

**Current text is built and live: 65,938 documents in `uscode_sections`, 9,916 in
`uscode_structure`.** (The count settled at 65,929 after the full pass; the 9-document difference is
ADR-0021, reconciled below.) A query for "conservation" returns 199 hits (`/us/usc/t16/s2903`
"Conservation plans", `/us/usc/t16/s3831` "Conservation reserve"). That retires CLAUDE.md's
"4,000-document smoke slice" debt for the deployed box — dev is unchanged.

**The `--all-versions` pass (490k superseded docs) does not fit in memory.** It was OOM-killed
twice, at 3.28 GB and 3.46 GB resident, while OpenSearch held 2.5 GB and Postgres 1.1 GB of the
box's 7.8 GB. The failure looks like it dies indexing structure nodes; it does not. The node
counter prints with `flush=True` and the later lines do not, so with output redirected to a file
everything after the last flush is lost when `SIGKILL` lands — the process was well into the
section pass.

What it is actually doing there is buffering the whole result set: `_all_version_query()` selects
`SectionVersion.xml` across 489,738 rows, which is the ~3.5 GB the code's own comment says `.all()`
would cost, and the observed RSS matches it. **So `yield_per` is not streaming from the server
here** — worth fixing in `ingest/reindex_search.py` (a real server-side cursor, or chunking by
`first_release_id`), because the same buffering will bite any future full reindex regardless of box
size.

**Fixed, not worked around.** `session.execute(stmt).yield_per(n)` calls `yield_per` on the
*Result* — by then the query has run and psycopg has buffered every row. Passing it as an execution
option on the statement is what opens a server-side cursor. Measured against the full local corpus:

| rows | before | after |
|---|---|---|
| 20,000 | 562 MB | 258 MB |
| 40,000 | 996 MB | 281 MB |
| 60,000 | 1,020 MB, still climbing | 283 MB, flat |

The whole patched `_index_sections` over 80,000 rows peaks at 448 MB. The fix is in **PR #18**
(`ingest/reindex_search.py`), with the Python suite green — 475 tests at the time, 545 now.

Two things were done to the box along the way and both should stay:

- **A 6 GB swapfile** at `/var/lib/uscode/swapfile` (in `/etc/fstab`, `vm.swappiness=10`). The box
  had none, so any job peaking above free RAM was a kill rather than a slowdown.
- **The instance was stopped and started.** With swap in play the runaway process thrashed instead
  of dying, which starved the SSM agent to `ConnectionLost` — the box was healthy to EC2 and
  unreachable to everything else. `ec2:RebootInstances` is **not** in the deploy policy (only
  Start/Stop), which is worth adding. Everything came back on its own: containers restarted, swap
  remounted from fstab, the Elastic IP stayed attached.

The patched file was copied into the running container (`docker cp`) while the fix was unmerged.
**#18 has since been merged and deploy.yml has rebuilt the image**, so the fix is baked in rather
than living in a container that the next recreate would discard.

**Done — the whole corpus is indexed, superseded text included.**

| | |
|---|---|
| `uscode_sections` total | **489,578** |
| — `is_current: true` | 65,929 |
| — `is_current: false` | 423,649 |
| `uscode_structure` | 9,916 |
| "conservation" | 2,227 hits (199 against current text alone) |

Two gaps, both expected and both the same cause. The pass reports `Finished SectionVersions
(489,738)` while the index holds 489,578, and the current-text subset is 65,929 against 65,938
sections in the database — **160 and 9 short respectively**. That is ADR-0021: where the source
publishes several elements under one `@identifier` at one release point, they collapse onto a
shared OpenSearch `_id` and the index keeps one of them. CLAUDE.md already records this as a known
cost of the search design, and the arithmetic here is consistent with it rather than with anything
having gone wrong in the run.

Peak swap use across the whole 490k pass: **9 MB**. Before the streaming fix the same work was
being killed at 3.4 GB resident.

**Everything that killed the superseded pass after the streaming fix was this project's own deploy
pipeline, not memory.** Each documentation push to `main` went green in CI, which fired
`deploy.yml` on `workflow_run`, which ran `deploy-on-box.sh`, which runs `docker compose up -d` —
recreating the `api` container and killing the `docker compose exec` running inside it. The
correlation is exact:

| deploy.yml run | reindex died |
|---|---|
| 12:24:20–12:25:40 | 12:25:00 |
| 12:29:15–12:30:55 | container churn at 12:30:09 |
| 12:36:48–12:38:07 | 12:37:26 |

The evidence that it was never memory: `systemd-oomd` inactive, nothing in `dmesg`, the api
container's cgroup reporting `oom_kill 0`, memory pressure at zero — and the container's
`StartedAt` matching the moment of death, with dockerd logging `hasBeenManuallyStopped=true`.

**This is exactly the cost ADR-0035 records** — "a deploy that recreates the `api` container
mid-update kills whatever `update-corpus.sh` was running inside it" — met in the wild, with a
reindex standing in for the corpus update. The operational rule it implies: **do not push to
`main` while a long job is running on the box**, or run that job somewhere a deploy does not
recreate. The weekly update inherits the same exposure and the same recovery, which is that
its work is resumable.

Two of my own missteps along the way, recorded because the reasoning was wrong and not just the
outcome. I put a `MemoryMax=2G` on the systemd unit as a backstop and then blamed it for a kill:
it constrains the compose client rather than the Python inside the container, so it never
protected what I intended *and* was not the culprit. And running the pass as
`--recreate --all-versions` meant a failure half way left **no working search** rather than a
partial one — `--recreate` drops the index first. The current-text index was rebuilt on its own to
restore service, and the pass now runs **additively** (`--all-versions`, no `--recreate`); the two
passes share document ids, so it tops the index up and a failure leaves working search behind.
That worked: the run killed at 94,500 left 156,440 documents serving. Check it with:

```bash
systemctl status uscode-reindex.service
tail -f /var/lib/uscode/logs/reindex-all.log
```

**Nothing is outstanding here.** `?release=` search now reaches back through superseded text. If a
future full reindex is ever needed, run it when nothing is deploying, and additively unless a
mapping change forces `--recreate`.

## How the corpus keeps up (ADR-0036)

**The poll reads two pages (ADR-0087).** Until 2026-09-20 it read `priorreleasepoints.htm` alone,
where OLRC keeps the current release point as a commented-out `<li>` until its successor supersedes
it — so this site was one release point behind at all times, 119-103 against the source's 119-108,
with every check reporting OK and nothing new. It now reads `download.shtml` as well. Deployed and
run on the box 2026-09-20 14:14 UTC: the poll reported `385 release points, newest 119-108
(2026-09-11)`, the backfill fetched three title zips (26, 31, 40 — 0.01 GB), `load-all` loaded
**3,119 sections, 131 new versions, 2,988 deduped (95.8%), 0.9 min**, and `/api/v1/status` reads
`latest_release 119-108`, `behind_by 0`.

**Daily poll on the box, weekly full sweep from Actions.** The box's cron runs
`deploy/update-corpus.sh` with no arguments at 06:41 UTC: two requests to
uscode.house.gov, one `source_checks` row, and — on the ~360 days a year when
OLRC has published nothing — nothing else. When the poll finds a release point this box has not seen
(`python -m ingest check` exits 10) it runs the whole download-and-load chain there and then, so new
law is picked up within a day rather than within a week.

**A title the corpus lacks also starts the chain (ADR-0082 addendum, 2026-11-03).** With no new
release point, the daily run reads `corpus_health().problems` and continues into the chain when it is
above zero, and `backfill` re-asks a denied zip at the three newest release points. Title 47 at
119-136 had been recorded `unavailable` and was skipped by every run after; the first daily run after
this deploys fetches it.

The weekly Actions job now dispatches `--force`, which makes it the backstop rather than the primary
schedule: it runs the full chain whether or not anything was published, so a load that half-finished
or a zip that never reached the mirror is repaired within the week. The two schedules fail
independently — a disabled GitHub schedule leaves the box's cron running, a dead `crond` leaves the
weekly sweep — which matters because GitHub disables scheduled workflows on a repository with no
pushes for 60 days.

**Every check is recorded, including the failures.** That is the point rather than a detail: a corpus
that has stopped being updated looks exactly like a corpus with nothing to update, from the outside
and from the inside. `GET /api/v1/status` reports when the site last looked and what it found, and
`/app/releases` says it in a sentence. Past seven days without a successful check the site stops
claiming to be current and shows a warning instead, and `USCode/SourceCheckStale` alarms — with
`treat-missing-data breaching`, uniquely among these alarms, because a checker that has stopped
publishes nothing at all.

## The weekly sweep is proven

Dispatched by hand before it can fire unattended on a Monday, and it now runs green end to end:

```
mirror pull   1m18s
inventory     refreshed from uscode.house.gov
backfill      planned 3197: 0 downloaded, 3197 skipped, 44 unavailable
mirror push   nothing new to send
load-all      planned 3153: 0 loaded, 3153 skipped
verify        6 count mismatches (ADR-0021, expected), 0 source, 0 incomplete
```

**`0 downloaded, 3197 skipped` is the whole point of the `mirror pull` fix.** Without it this box —
seeded from a dump rather than by `load-all` — had no ledger and no zips, so backfill would have
planned the entire corpus: 3,197 files at one request per second against uscode.house.gov, 40-50
hours, for files the mirror already held.

**The first run failed, and the failure was mine.** `ingest verify` exits non-zero whenever
`report.sound` is false, and sound is false if there are *any* count mismatches — of which this
corpus always has exactly six (ADR-0021, recorded in CLAUDE.md, deliberately reported rather than
smoothed away). Gating the weekly job on that exit code would have failed it every week forever
while nothing was wrong, which is worse than not checking at all: an alert that always fires is an
alert nobody reads. The gate is now `source_mismatches` and `incomplete_loads` — the two fields
that mean something is actually wrong — with `count_mismatches` printed rather than gated on.

## The half-loaded title (2026-09-10, ADR-0082)

**From 2026-09-10 to 2026-09-16 every page of title 42 was served from a release point holding
none of it.** `/us/usc/t42/s1395b–2` answered 404 "nothing at … in release point 119-102";
`/us/usc/t42/ch6` and `/us/usc/t42/ch16` rendered as chapters with no sections. Every alarm read
`OK`, the daily check said "nothing new", and `/api/v1/status` said `behind_by: 0`.

What happened, from the box's own logs (`/var/lib/uscode/logs/update-2026-09-10.log`, `dmesg`):

| | |
|---|---|
| 06:41 | the daily check finds 119-102 (titles 7, 12, 15, 42), downloads and mirrors the four zips |
| 06:43–06:45 | titles 7, 12 and 15 load: 2,926 / 1,999 / 2,701 sections |
| 06:45 | title 42 starts |
| 09:31 | `Out of memory: Killed process 1451592 (python3) anon-rss:4784300kB` |
| 09:31 | `load-all` exits 137 having printed nothing; the script logs "could not read the loaded count" and exits before the verify gate |
| 09-14 08:04 | the weekly `--force` sweep redoes it and is killed at 5.7 GB; the Actions run goes red |

The loader held every stored version of title 42 — 136,213 rows, 3.8 GB of XML — in one
dictionary to decide which sections were new (5.48 GB peak for the lookup alone,
`docs/verification/load-memory.json`). The box has 7.8 GB, shared with Postgres, OpenSearch, Redis
and the statutes-at-large stack. And the `title_versions` row a load writes first, with its
completion marker `sections_loaded` still NULL, was what every serving query picked as the newest
release point for the title.

Fixed in ADR-0082: the serving path ignores a row without the marker; the lookup selects four
columns (0.17 GB; the whole title 42 load then peaks at 303 MB on the development machine, 50 s);
`/api/v1/status` reports `incomplete_loads` and `unloaded_titles`; `update-corpus.sh` publishes
`USCode/CorpusIncomplete` from an EXIT trap on every run; `uscode-corpus-incomplete` alarms on it,
missing data breaching. The alarm exists on the account as of 2026-09-16 (`INSUFFICIENT_DATA` until
the first run of the new script publishes).

**Every other title was checked against the inventory on 2026-09-16.** For each of the 58 titles,
the newest release point the inventory says changed it, against the newest the box holds it at:
only two things are behind. Title 42 at 119-102 (above), and **119-103** — published with a
2026-09-02 currency date and first listed by OLRC on 2026-09-16, changing titles 1, 5, 6, 7, 15,
19, 22, 23, 26, 35, 38, 40, 42, 47 and 50. Nothing else is stale: every other title is held at the
newest release point that changed it. Both gaps are what the next daily run loads once ADR-0082
is deployed.

**The next release point is already published.** The inventory fetched on 2026-09-16 lists
**119-103 (2026-09-02)**, changing 15 titles including 42. The box's check at 06:43 UTC that day
still reported 119-102 as newest, so its next daily run will find 119-103 and load it. Before
ADR-0082 is deployed, that load of title 42 is the same kill again and the same six days.

## Still owed

**The daily refresh of the layers (ADR-0141).** `.github/workflows/refresh-layers.yml` runs daily
at 10:17 UTC. Its first run, on 2026-12-25 (run 51769543581), carried 30 sections of Title 34 at
119-154 as `t34-r119-154`, passed the layer tests and `make ci-layers`, pushed the branch
`layers-refresh` and failed at `gh pr create`: `GitHub Actions is not permitted to create or
approve pull requests`. Pull request 172 was opened from the branch by hand and merged on
2026-12-31. The runs of 2026-12-26 to 2026-12-31 found nothing to write and succeeded. Owed:
Settings > Actions > General > Workflow permissions > "Allow GitHub Actions to create and approve
pull requests"; whether it is on is not readable from a session, and a run that has something
to publish and finds no open pull request shows it. Without it the branch is pushed, the run
fails saying so, and a pull request opened from the branch by hand is added to by later runs.
The workflow builds the sets that wait only where the repository has the secret
`LAYERS_ANTHROPIC_API_KEY`, and at most 25 sections a run (the variable `LAYERS_REBUILD_LIMIT`);
no run has built a set. The secret `LAYERS_API_TOKENS` is optional and shortens the pause
between requests (ADR-0131).

**The store of redlines (ADR-0120).** After the deploy that carries ADR-0120, on the box:
`sudo bash deploy/install-crons.sh` (adds the daily `deploy/diffs-build.sh` at 08:13 UTC), then
`bash deploy/diffs-build.sh 42` once by hand and read `$DATA_ROOT/logs/diffs-build.log` for its
last line (counts of sections, pairs and files written). Until it has run, a redline of a Title 42
section over 600,000 characters of XML shows the "not prepared" message. Whether 600,000 is the
right cap on the box's CPU has not been measured.

**The stored headings without their footnotes (ADR-0113).** The deploy that carries ADR-0113 runs
`python -m ingest headings` once, after the search index step: it reads every stored section
version's designator and heading again from its XML, and each title's chapters and other levels
from the title's newest file under `$DATA_ROOT/releases`, and writes the ones that held a footnote.
It is bounded at 15 minutes and never fails the deploy. It has not run on the box, and how long it
takes over 489,738 versions is not measured. After that deploy:

```bash
cat /var/lib/uscode/headings-footnotes.done        # the time it finished; absent if it did not
grep -A6 'reading the stored headings' /var/lib/uscode/logs/deploy.log | tail -8   # the counts
less /var/lib/uscode/logs/headings-footnotes.log   # every row changed, before and after
curl -s https://uscode.linkedlegislation.org/api/v1/us/usc/t16/s410hhhh | jq -r .heading
```

The last should print `Establishment of Jimmy Carter National Historic Site`. Without the file the
next deploy runs it again. By hand, with `--dry-run` first to list what would change:

```bash
docker compose -f docker-compose.prod.yml exec -T api uv run python -m ingest headings --dry-run
docker compose -f docker-compose.prod.yml exec -T api uv run python -m ingest headings
```

Record here what it changed and how long it took.

**The sections cut at a section they set out (ADR-0137).** The deploy that carries ADR-0137 runs
`python -m ingest nested-sections --title 25` once, after the headings step. It reads every stored
version of Title 25 for an emptied `<section/>`, and for each release point that maps one it reads
the title's zip under `$DATA_ROOT/releases` again: 60 release points on this box, 25 U.S.C. 450l
from 113-21 to 114-183 and 25 U.S.C. 5329 from 114-221. It is bounded at 30 minutes and never
fails the deploy. On a development machine it read Title 25 at three release points in 5 seconds.
It ran on the box in the deploy of pull request 167 on 2026-12-24. At 17:08 UTC that day
`/api/v1/us/usc/t25/s5329` answers `§ 5329.`, `Contract or grant specifications` and 52,104
characters of XML, and `/api/v1/us/usc/t25/s1` lists no duplicate. With `?release=`, 25 U.S.C.
5329 has its number, heading and text at 114-221 (49,583 characters), 116-182 (51,719) and
119-99 (52,104, served from 119-88), and 25 U.S.C. 450l at 113-21 (37,296) and 114-183 (48,316).
The files on the box were not read: how long the pass took, and whether its log names a release
point left as stored, is not recorded. The checks:

```bash
cat /var/lib/uscode/nested-sections.done           # the time it finished; absent if it did not
cat /var/lib/uscode/logs/nested-sections.log       # the scan, each title, and what was left
curl -s https://uscode.linkedlegislation.org/api/v1/us/usc/t25/s5329 | jq -r '.num, .heading, (.xml | length)'
curl -s https://uscode.linkedlegislation.org/api/v1/us/usc/t25/s1 | jq '.duplicates | length'
```

The third should print `§ 5329.`, `Contract or grant specifications` and a length over 50,000,
and the fourth `0`.
Without the file the next deploy runs the pass again. A release point whose zip is not on disk, or
whose load was assembled from the classification tables, is named in the log's `left as stored`
line and the command exits 3: fetch the zip (`python -m ingest mirror pull`, or `fetch`) or let
the title's file load, and run it again. By hand, with `--dry-run` first to list what it would
read:

```bash
docker compose -f docker-compose.prod.yml exec -T api uv run python -m ingest nested-sections --title 25 --dry-run
docker compose -f docker-compose.prod.yml exec -T api uv run python -m ingest nested-sections --title 25
```

Whether another title held such a section at a release point before 119-99 is not measured. A
dry run with no `--title` reads every stored version and lists each cut section and the release
points a run would read; a run with no `--title` reads them.

The sources layer of 25 U.S.C. 5329 is the set `t25-s5329`, built on the text the site serves
since the pass (BUILDLOG 199).

**The layer store in S3 (ADR-0102, ADR-0103, ADR-0105).** The Sources view is live for the set
the repository holds, `demo-hand` (16 U.S.C. 1241 and 20 U.S.C. 1681): a deploy syncs
`provenance/store` to `$DATA_ROOT/layers` and reads no bucket. Nothing is under
`s3://uscode-mirror-dreamproit/usc/layers/v1/` yet. After a deploy,
`curl -s https://uscode.linkedlegislation.org/api/v1/layers | jq '.sets[].id'` should print
`demo-hand`, and `/app/us/usc/t16/s1241?view=sources` should open with the text marked.

**Three sets built in a session (ADR-0106).** `t20-ch38`, `demo-sections` and `t27` are in
`provenance/store` with `published` descriptors: 50 sections. The deploy that carries them syncs
them from the checkout with no bucket read. After it,
`curl -s https://uscode.linkedlegislation.org/api/v1/layers | jq -r '.sets[] | "\(.id) \(.live) \(.sections)"'`
should list `demo-hand true 2`, `demo-sections true 21`, `t20-ch38 true 9` and `t27 true 20`, and
`/app/us/usc/t27/s204?view=sources` should open with the text marked. 27 U.S.C. 203 and 207 were
held in that build.

**27 U.S.C. 203 and 207 (ADR-0108).** `t27-s203-s207` is in `provenance/store` with a `published`
descriptor, built under `attribute-3` and `review-3`. After the deploy that carries it,
`/api/v1/layers` should also list `t27-s203-s207 true 2`, and `/app/us/usc/t27/s203?view=sources`
should open with the text marked.

**Title 18 Appendix and Title 24 (ADR-0110).** `t18a` (26 sections) and `t24` (59) are in
`provenance/store` with `published` descriptors, built under `attribute-3` and `review-3`. After
the deploy that carries them, `/api/v1/layers` should also list `t18a true 26` and `t24 true 59`,
and `/app/us/usc/t18a/pl/96/456/s1?view=sources` and `/app/us/usc/t24/s15?view=sources` should
open with the text marked.

**Title 52.** `t52` (168 sections) is in `provenance/store` with a `published` descriptor, built
under `attribute-3` and `review-3`. After the deploy that carries it, `/api/v1/layers` should also
list `t52 true 168`, and `/app/us/usc/t52/s30101?view=sources` should open with the text marked.
52 U.S.C. 20301 and 30111 are held and have no layer.

**Title 45.** `t45` (210 sections) is in `provenance/store` with a `published` descriptor, built
under `attribute-3` and `review-3`. After the deploy that carries it, `/api/v1/layers` should also
list `t45 true 210`, and `/app/us/usc/t45/s51?view=sources` should open with the text marked.
45 U.S.C. 231a, 362 and 744 are held and have no layer.

**Title 8.** `t8` (269 sections) is in `provenance/store` with a `published` descriptor, built
under `attribute-3` and `review-3`. After the deploy that carries it, `/api/v1/layers` should also
list `t8 true 269`, and `/app/us/usc/t8/s1158?view=sources` should open with the text marked.
`t8-2` (10 sections) is in the store as well, built with the collector of ADR-0114:
`/api/v1/layers` should list `t8-2 true 10`, and `/app/us/usc/t8/s1231?view=sources` should open
with the text marked. 8 U.S.C. 1201, 1255 and 1356 are held and have no layer.
8 U.S.C. 1101, 1153, 1182 and 1184 are in no set.

**Title 47.** `t47` (402 sections) is in `provenance/store` with a `published` descriptor, built
under `attribute-3` and `review-3`. After the deploy that carries it, `/api/v1/layers` should also
list `t47 true 402`, and `/app/us/usc/t47/s230?view=sources` should open with the text marked.
47 U.S.C. 504 is held and has no layer.

**Title 30.** `t30` (579 sections) is in `provenance/store` with a `published` descriptor, built
under `attribute-3` and `review-3`. After the deploy that carries it, `/api/v1/layers` should also
list `t30 true 579`, and `/app/us/usc/t30/s1?view=sources` should open with the text marked.
30 U.S.C. 39 is held and has no layer.

**The collector of ADR-0116 and a build on the box.** The deploy that carries ADR-0116 changes
most packets. A build that is waiting on a batch at that deploy sends its changed requests again
on its next run, so `t42-01` is started after that deploy or finished before it.

**The sections built again (ADR-0116).** `t8-3` (90 sections), `t47-2` (91) and `t30-2` (23) are
in `provenance/store` with `published` descriptors, built under `attribute-3` and `review-3` with
the collector of ADR-0116. After the deploy that carries them, `/api/v1/layers` should also list
`t8-3 true 90`, `t47-2 true 91` and `t30-2 true 23`. Each supplies its sections in place of `t8`
and `t8-2`, `t47` and `t30`, which stay in the store. 8 U.S.C. 1356 is held in `t8-3` as in `t8-2`
and has no layer. 30 U.S.C. 226, 613 and 1232 are held in `t30-2` and keep their layers of `t30`.

**Title 29.** `t29` (708 sections) is in `provenance/store` with a `published` descriptor, built
under `attribute-3` and `review-3` with the collector of ADR-0116. After the deploy that carries
it, `/api/v1/layers` should also list `t29 true 708`, and `/app/us/usc/t29/s1002?view=sources`
should open with the text marked. 29 U.S.C. 213, 705, 713, 714, 715, 721 and 1055 are held in
`t29`. `t29` supplies 29 U.S.C. 206 in place of `demo-sections`.

`t29-2` (34 sections: 29 U.S.C. 701 to 716, 718, 760 to 765, 780 to 785, 795g, 795h, 795j, 795k
and 795m) is in `provenance/store` with a `published` descriptor, built with the collector of
ADR-0116's addendum. After the deploy that carries it, `/api/v1/layers` should also list
`t29-2 true 34`, `/api/v1/us/usc/t29/s702` should name the `sources` layer of `t29-2`, and
`/app/us/usc/t29/s713?view=sources` should open with the text marked. 29 U.S.C. 213, 721 and
1055 have no layer.

**Title 34.** `t34` (785 sections) is in `provenance/store` with a `published` descriptor, built
the same way. After the deploy that carries it, `/api/v1/layers` should also list `t34 true 785`,
and `/app/us/usc/t34/s10101?view=sources` should open with the text marked. 34 U.S.C. 20101 is
held and has no layer.

**Title 19.** `t19` (871 sections, at release point 119-149) is in `provenance/store` with a
`published` descriptor, built the same way. After the deploy that carries it, `/api/v1/layers`
should also list `t19 true 871`, and `/app/us/usc/t19/s1401?view=sources` should open with the
text marked. 19 U.S.C. 1451 and 2703a are held and have no layer, and 19 U.S.C. 1202 is not in
the set.

**The names of laws (ADR-0117).** 981 layers in 16 sets of `provenance/store` are written again
with each law's name, and each of those sets has a new manifest. After the deploy that carries
them, the `sha256` that `/api/v1/layers` lists for `t8-3` should be the one in
`provenance/sets/t8-3.json`, and on `/app/us/usc/t8/s1225?view=sources` the card of a passage of
Pub. L. 104–208 should show the law's date and page with no title. The files of the earlier
manifests stay under `$DATA_ROOT/layers`, and no set names them. A build on the box reads each
law's name from the Statutes at Large site when it collects, and sends no request again.

**Title 42, part 1, built on the box (ADR-0105).** `t42-01` was built there through Message
Batches and staged: on 2026-12-09 `/api/v1/layers` listed it with `"live": false` and 75
sections. Its report (`/api/v1/layers/sets/t42-01/report`) has 79 sections, 75 passed, 184
requests (79 attributions, 16 returns, 89 reviews), 1,106,200 input tokens, 735,477 read from the
cache and 16,354 written to it, 329,978 output tokens and $5.63, which is $0.0712 a section. 42
U.S.C. 201 and 233 are held on a review's dispute after one return, and 98 and 203 on a fault of
the check after one return. `provenance/sets/t42-01.json` has `published`, and `provenance/store` holds the set's 77 files,
both written by `python -m provenance record --set t42-01 --store provenance/store --write`.
After the deploy that carries them, `/api/v1/layers` should list
`t42-01 true 75`, and `/app/us/usc/t42/s209?view=sources` should open with the text marked.

Part 1's cost scaled to the other nine parts, by the words of each part's text and notes and by
its number of sections:

| Set | Sections | By words | By sections |
|---|---|---|---|
| `t42-02` | 813 | $48 | $58 |
| `t42-03` | 560 | $43 | $40 |
| `t42-04` | 300 | $37 | $21 |
| `t42-05` | 339 | $51 | $24 |
| `t42-06` | 984 | $47 | $70 |
| `t42-07` | 901 | $46 | $64 |
| `t42-08` | 954 | $47 | $68 |
| `t42-09` | 940 | $32 | $67 |
| `t42-10` | 768 | $26 | $55 |
| Parts 2 to 10 | 6,559 | $376 | $467 |

**Titles 50 and 2, built through Message Batches from a session (ADR-0105's addendum of
2026-12-09).** `t50` (931 sections) and `t2` (1,017 sections), both at release point 119-121,
are in `provenance/store` with `published` descriptors. After the deploy that carries them,
`/api/v1/layers` should list `t50 true 931` and `t2 true 1017` (23 sets), and
`/app/us/usc/t50/s1801?view=sources` and `/app/us/usc/t2/s1602?view=sources` should open with the
text marked. 50 U.S.C. 1871, 3079, 3520, 3803, 3806, 3809 and 4025 and 2 U.S.C. 137c, 2004 to
2009, 2182, 5308, 6112 and 6117 are held and have no layer, and 50 U.S.C. 4565 is not in its set.

The two builds were billed $47.92 (2,061 requests) and $37.94 (2,202 requests) at batch prices.
Their reports say $0.0512 and $0.0369 a section, against the $0.0712 of `t42-01`'s 79 sections.
At those two rates the nine parts of Title 42 that are not built come to:

| Set | Sections | At $0.0369 | At $0.0512 |
|---|---|---|---|
| `t42-02` | 813 | $30 | $42 |
| `t42-03` | 560 | $21 | $29 |
| `t42-04` | 300 | $11 | $15 |
| `t42-05` | 339 | $13 | $17 |
| `t42-06` | 984 | $36 | $50 |
| `t42-07` | 901 | $33 | $46 |
| `t42-08` | 954 | $35 | $49 |
| `t42-09` | 940 | $35 | $48 |
| `t42-10` | 768 | $28 | $39 |
| Parts 2 to 10 | 6,559 | $242 | $336 |

A part with longer sections than Titles 50 and 2 costs more a section: the table above this one
scales `t42-01`'s bill by each part's words.

**Title 48, four chapters of Title 15 and 13 sections of Title 2, built the same way on
2026-12-09.** `t48` (382 sections, release point 119-121), `t15-sb` (171 sections of 15 U.S.C.
chapters 14A, 14B, 95 and 97, release point 119-134) and `t2-2` (12 sections) are in
`provenance/store` with `published` descriptors. After the deploy that carries them,
`/api/v1/layers` should list `t48 true 382`, `t15-sb true 171` and `t2-2 true 12` (26 sets), and
`/app/us/usc/t48/s1421?view=sources`, `/app/us/usc/t15/s631?view=sources` and
`/app/us/usc/t2/s2001?view=sources` should open with the text marked; 2 U.S.C. 2001 lists
`Joint Res. of May 28, 1908, No. 30` among its sources, with no link. 48 U.S.C. 1986, 15 U.S.C.
644, 648 and 662 and 2 U.S.C. 137c, 6112 and 6117 are held and have no layer, and 15 U.S.C. 636,
637 and 638 are not in their set. The three builds were billed $12.09, $19.89 and $0.53.

**The sections held in earlier sets.** `held-1` (31 sections) is in `provenance/store` with a
`published` descriptor (ADR-0121). After the deploy that carries it, `/api/v1/layers` should list
`held-1 true 31`, and `/app/us/usc/t29/s213?view=sources` and
`/app/us/usc/t8/s1255?view=sources` should open with the text marked. 42 U.S.C. 203, 50 U.S.C.
3806 and 15 U.S.C. 644 are held and have no layer. The build was billed $17.33.

**Title 34 at release point 119-154.** The site holds 119-154 (2026-12-02, Titles 16 and 34);
`t34` was built on 119-121. 143 sections of Title 34 have a version first seen at 119-154: 133
with a change of kind `structure`, 7 `notes`, 2 `text`, and one new section, 34 U.S.C. 21132. 141
of them are in `t34` and 34 U.S.C. 20101 is in `held-1`. The section answer of each has
`layers: []`, since a layer is listed for the version it was built on, and the other 644 sections
of `t34` list their layer. Checked on 2026-12-09 with `/api/v1/search?q=title:34&sort=recent` and
the section answers of ten of the 143. 16 U.S.C. 1241 lists its layer at 119-154. `t34-2` (134
sections) and `held-1`'s layer of 34 U.S.C. 20101 are built on the versions of 119-154 from the
answers of 119-121 (ADR-0122). After the deploy that carries them, `/api/v1/layers` should list
`t34-2 true 134` (28 sets), and `/app/us/usc/t34/s10101?view=sources` and
`/app/us/usc/t34/s20101?view=sources` should open with the text marked. 34 U.S.C. 10152, 10251,
10281, 10381, 21112, 21116, 21132 and 30109 are in `t34-3`, below.

**Title 34's other eight sections and Title 6.** `t34-3` (8 sections, on their versions of
119-154), `t6` (549 of Title 6's 552 sections in force) and `held-2` (the other 3: 6 U.S.C. 464c,
563 and 571) are in `provenance/store` with `published` descriptors. After the deploy that
carries them, `/api/v1/layers` should list `t34-3 true 8`, `t6 true 549` and `held-2 true 3`
(31 sets), and `/app/us/usc/t34/s10152?view=sources`, `/app/us/usc/t34/s21132?view=sources`,
`/app/us/usc/t6/s101?view=sources` and `/app/us/usc/t6/s571?view=sources` should open with the
text marked. The three builds were billed $2.13, $19.87 and $0.58.

**Titles 1, 9 and 4.** `t1` (39 sections), `t9` (33) and `t4` (47), every section in force of
each title, are in `provenance/store` with `published` descriptors. On 2026-12-12, after the
deploy of pull request 142, `/api/v1/layers` lists `t1 true 39`, `t9 true 33` and `t4 true 47`
(34 live sets, and `t42-02` staged), and the section answers of 1 U.S.C. 1, 9 U.S.C. 10 and
4 U.S.C. 145 list their layers. `/app/us/usc/t1/s1?view=sources`,
`/app/us/usc/t9/s10?view=sources` and `/app/us/usc/t4/s145?view=sources` should open with the
text marked. The three were built in a session and have no bill.

**Title 42, chapter 6A.** `t42-02` (chapter 6A, subchapters II to IX) was built on the box
through Message Batches and staged: on 2026-12-16 `/api/v1/layers` lists 47 live sets and
`t42-02` with `"live": false` and 787 sections. Its report (`/api/v1/layers/sets/t42-02/report`)
has 813 sections, 787 passed, 1,808 requests (813 attributions, 105 returns, 890 reviews),
13,372,880 input tokens, 7,373,540 read from the cache and 16,354 written to it, 3,453,398 output
tokens and $62.06, which is $0.0763 a section. `provenance/sets/t42-02.json` has `published`, and
`provenance/store` holds the set's files, both written by `python -m provenance record --set
t42-02 --store provenance/store --write`. `t42-ch6a-1` (159 sections of subchapters X to XV),
`t42-ch6a-2` (209 of subchapters XVII to XXIV), `t42-ch6a-3` (134 of subchapters XXV to XXXI),
`t42-ch6a-4` (23 of the 27 sections `t42-01`, `held-1` and `t42-02` held) and `held-6` (the 15
sections those four held) are in `provenance/store` with `published` descriptors. The five were
built in a session and have no bill. After the deploy that carries them, `/api/v1/layers` should
list `t42-02 true 787`, `t42-ch6a-1 true 159`, `t42-ch6a-2 true 209`, `t42-ch6a-3 true 134`,
`t42-ch6a-4 true 23` and `held-6 true 15` (53 live sets), the section answers of 42 U.S.C. 203,
241, 300d, 300aa–15, 300gg–4 and 300mm–64 should each list a sources layer, and
`/app/us/usc/t42/s241?view=sources`, `/app/us/usc/t42/s300d?view=sources`,
`/app/us/usc/t42/s300gg?view=sources` and `/app/us/usc/t42/s203?view=sources` should open with
the text marked. Each of the 1,392 sections in force of chapter 6A then has a layer. The two
tables of costs above list `t42-03` with the 560 sections it had until 2026-12-16; it is now
chapter 7, subchapters I to III, 47 sections. On 2026-12-16 the site lists no staged `t42-03`.
`bash deploy/layers-build.sh --status` on the box lists a build that is waiting, and a build reads
its set's descriptor from the checkout at each run, so a `t42-03` that is waiting continues with
the 47 sections after the deploy. The deploy of commit `97eecadd` on 2026-12-16 carried the six
sets: on 2026-12-17 at 00:04 UTC `/api/v1/layers` lists 53 sets, all live, with those six counts,
and the section answers of 42 U.S.C. 203, 241, 300d, 300aa–15, 300gg–4 and 300mm–64 each list a
sources layer. The four pages were not opened in a browser.

**Title 42, chapter 21.** `t42-ch21` (78 of the 81 sections of chapter 21, Civil Rights, that
`t42-06` listed until 2026-12-16) and `held-7` (the 3 it held: 42 U.S.C. 1997e, 2000e–4 and
2000e–5) are in `provenance/store` with `published` descriptors. The two were built in a session
and have no bill. After the deploy that carries them, `/api/v1/layers` should list
`t42-ch21 true 78` and `held-7 true 3` (55 live sets), the section answers of 42 U.S.C. 1981,
1983, 1997e, 2000e and 2000e–5 should each list a sources layer, and
`/app/us/usc/t42/s1983?view=sources`, `/app/us/usc/t42/s1997e?view=sources` and
`/app/us/usc/t42/s2000e?view=sources` should open with the text marked. Each of the 91 sections
in force of chapter 21 then has a layer, ten of them from `demo-sections`. The two tables of
costs above list `t42-06` with the 984 sections it had until 2026-12-16; it is now chapters 9 to
42 other than chapter 21, 903 sections. On 2026-12-17 the site lists no staged `t42-06`.
The deploy of commit `a9fab32d` on 2026-12-17 carried the two sets: on that day
`/api/v1/layers` lists 55 sets, all live, with `t42-ch21` at 78 sections and `held-7` at 3, and
the section answers of 42 U.S.C. 1983 and 2000e each list a sources layer. The three pages were
not opened in a browser.

**Title 42, chapter 7.** `t42-03` (35 sections of subchapters I to III), `t42-04` (143 of
subchapters IV to X), `t42-ch7-1` (141 of subchapters XI to XVII), `t42-ch7-2` (108 of subchapter
XVIII), `t42-ch7-3` (94 of subchapters XIX to XXI), `held-8` (45 of the 51 sections those five
held), `held-9` (5 of the 6 `held-8` held) and `held-10` (42 U.S.C. 1395y) are in
`provenance/store` with `published` descriptors. The eight were built in a session and have no
bill. After the deploy that carries them, `/api/v1/layers` should list `t42-03 true 35`,
`t42-04 true 143`, `t42-ch7-1 true 141`, `t42-ch7-2 true 108`, `t42-ch7-3 true 94`,
`held-8 true 45`, `held-9 true 5` and `held-10 true 1` (63 live sets), the section answers of 42
U.S.C. 301, 403, 601, 1320a–7, 1395, 1395y, 1396 and 1397mm should each list a sources layer, and
`/app/us/usc/t42/s301?view=sources`, `/app/us/usc/t42/s1395y?view=sources` and
`/app/us/usc/t42/s1396?view=sources` should open with the text marked. 572 of the 592 sections
in force of chapter 7, Social Security, then have a layer; the 20 whose text is over 12,000
words have none. The two tables of costs above list `t42-04` with the 300 sections and `t42-05`
with the 339 they had until 2026-12-17; `t42-04` is now chapter 7, subchapters IV to X, 149
sections, and `t42-05` is chapters 8 to 8C, 114 sections. On 2026-12-17 the site lists no staged
set. `deploy/layers-build.sh` refuses `t42-03` and `t42-04`, whose descriptors have `published`,
and a `t42-05` built on the box after the deploy has the 114 sections.
The merge of pull request 148 carried the eight sets: on 2026-12-19 `/api/v1/layers` lists 63
sets, all live, with the eight at the section counts above, and the section answers of 42 U.S.C.
301 and 1395y each list a sources layer. The three pages were not opened in a browser.

**Titles 33, 43 and 25.** `t33-01` to `t33-04`, `t33-long` and `held-18` (the 1,322 sections in
force of Title 33), `t43-01` to `t43-04` and `held-19` (the 1,184 of Title 43) and `t25-01` to
`t25-03` and `held-20` (1,182 of the 1,184 of Title 25) are in `provenance/store` with `published`
descriptors, built in a session by `claude-opus-5-6` workers on `attribute-5` and `review-5`
(ADR-0133), with no bill. They are live: pull request 161 was merged on 2026-12-23, and after
its deploy `/api/v1/layers` lists 236 sets, among them `t33-01 true 402`, `t43-03 true 454`,
`t25-02 true 448` and `held-20 true 3`, and the section answers of 33 U.S.C. 1, 1321 and 4282,
43 U.S.C. 2 and 3208, and 25 U.S.C. 1 and 5903 each list a sources layer. No page was opened in a
browser: `/app/us/usc/t33/s1251?view=sources` should open with the text marked. The answers of
25 U.S.C. 5329 and 5807 list no layer. The site serves 25 U.S.C. 5329 at 119-121 with no
number, heading or text, where OLRC's file has them (BUILDLOG 190): the section has no layer, and
the loader's reading of a `<section>` nested in a section outside `quotedContent` is not looked
into.

**Title 21.** `t21-01`, `t21-02`, `t21-long` and `held-21` (the 664 sections in force of Title 21)
are in `provenance/store` with `published` descriptors, built in a session by `claude-opus-5-6`
workers on `attribute-5` and `review-5` (ADR-0133), with no bill (BUILDLOG 191). They are not on
the site until the pull request that carries them is merged and deployed: `/api/v1/layers` then
lists 240 sets.

**Title 20.** `t20-01` to `t20-04`, `t20-long` and `held-22` (the 1,555 sections in force of
Title 20 outside chapter 38) are in `provenance/store` with `published` descriptors, built in a
session by `claude-opus-5-6` workers on `attribute-5` and `review-5` (ADR-0133), with no bill
(BUILDLOG 192). They are not on the site until the pull request that carries them is merged and
deployed: `/api/v1/layers` then lists 246 sets.

**Title 12.** `t12-01` to `t12-04`, `t12-long`, `held-23` and `held-24` (the 1,685 sections in
force of Title 12) are in `provenance/store` with `published` descriptors, built in a session by
`claude-opus-5-6` workers on `attribute-5` and `review-5` (ADR-0133), with no bill (BUILDLOG 193).
They are not on the site until the pull request that carries them is merged and deployed:
`/api/v1/layers` then lists 253 sets.

**Title 26.** `t26-01` to `t26-05`, `t26-long`, `t26-s7511` and `held-25` (the 1,901 sections in
force of Title 26) are in `provenance/store` with `published` descriptors, built in a session by
`claude-opus-5-6` workers on `attribute-5` and `review-5` (ADR-0133), with no bill (BUILDLOG 194).
They are not on the site until the pull request that carries them is merged and deployed:
`/api/v1/layers` then lists 261 sets.

**Title 22.** `t22-01` to `t22-07` and `held-28` (the 2,984 sections in force of Title 22) are in
`provenance/store` with `published` descriptors, built in a session by `claude-opus-5-6` workers
on `attribute-5` and `review-5` (ADR-0133), with no bill (BUILDLOG 197). They are not on the site
until the pull request that carries them is merged and deployed: `/api/v1/layers` then lists 285
sets. The Statutes at Large site serves an Act of 72 Stat. 177 at `/us/pl/85/177`, and the card
of Pub. L. 85–177 in 22 U.S.C. 2021 to 2026 links that address (ADR-0136).

**Titles 11, 28 and 18, and the sections left in Titles 5, 8, 25 and 50.** `t11` (the 278
sections in force of Title 11), `t28-01` and `t28-02` (the 766 of Title 28), `t18-01` to `t18-03`
and `held-29` (the 1,321 of Title 18), `t8-long` (8 U.S.C. 1101, 1153, 1182 and 1184), `t50-long`
(50 U.S.C. 4565), `t50-s3806`, `t25-s5329`, `t5-s3108` and `t8-s1104` are in `provenance/store`
with `published` descriptors, built in a session by `claude-opus-5-6` workers on `attribute-5`
and `review-5` (ADR-0133), with no bill (BUILDLOG 199). They are not on the site until the pull
request that carries them is merged and deployed: `/api/v1/layers` then lists 298 sets. On
2026-12-24 at 17:25 UTC it lists 285, the sets of pull request 166 among them.

**Titles 23, 46 and 49.** `t23` (the 149 sections in force of Title 23), `t46-01` to `t46-03`
(the 1,004 of Title 46) and `t49-01` to `t49-04` (the 1,311 of Title 49) are in
`provenance/store` with `published` descriptors, built in a session by `claude-opus-5-6` workers
on `attribute-5` and `review-5` (ADR-0133) with the collector of ADR-0142, with no bill
(BUILDLOG 203). They are not on the site until the pull request that carries them is merged and
deployed: `/api/v1/layers` then lists 306 sets. On 2026-12-30 at 05:59 UTC it lists 298.

**Title 7.** `t7-01` to `t7-06`, `t7-long` and `held-27` (the 2,465 sections in force of Title 7)
are in `provenance/store` with `published` descriptors, built in a session by `claude-opus-5-6`
workers on `attribute-5` and `review-5` (ADR-0133), with no bill (BUILDLOG 196). They are not on
the site until the pull request that carries them is merged and deployed: `/api/v1/layers` then
lists 277 sets.

**Title 15.** `t15-01` to `t15-06`, `t15-long` and `held-26` (2,326 sections in force of Title 15,
with which each of the title's 2,507 has a layer) are in `provenance/store` with `published`
descriptors, built in a session by `claude-opus-5-6` workers on `attribute-5` and `review-5`
(ADR-0133), with no bill (BUILDLOG 195). They are not on the site until the pull request that
carries them is merged and deployed: `/api/v1/layers` then lists 269 sets.

**Titles 54 and 16.** `t54` (the 366 sections in force of Title 54) is live: pull request 160 was
merged on 2026-12-23, and after its deploy `/api/v1/layers` lists 208 sets, `t54` among them, and
the section answer of 54 U.S.C. 100101 lists a sources layer. `t16-01` to `t16-11`, `t16-long`
and `held-17` are in `provenance/store` with `published` descriptors: 4,459 of the 4,461 sections
in force of Title 16, built in a session by `claude-opus-5-6` workers on `attribute-5` and
`review-5` (ADR-0133), with no bill. They are live with the deploy of pull request 161, which
also holds Titles 33, 43 and 25: `/api/v1/layers` lists `t16-01 true 439`, `t16-long true 2` and
`held-17 true 4`, and the section answers of 16 U.S.C. 1a–7b, 1274, 1536 and 8574 each list a
sources layer. No page was opened in a browser: `/app/us/usc/t16/s1536?view=sources` should open
with the text marked.

**Title 42, the 25 sections over 12,000 words.** `t42-long-1`, `t42-long-2`, `t42-long-3` and
`held-16` are in `provenance/store` with `published` descriptors: 13, 5, 5 and 2 sections, built
in parts in a session by `claude-opus-5-6` workers (ADR-0132), with no bill. Pull request 157
was merged on 2026-12-23 at 15:04 UTC (`79f7d87f`) and its Deploy run finished at 15:20. At 15:26
`/api/v1/layers` lists 207 sets, all live, among them `t42-long-1 true 13`, `t42-long-2 true 5`,
`t42-long-3 true 5`, `held-16 true 2`, `t42-ch23 true 236` and `held-15 true 2`, and the section
answers of 42 U.S.C. 402, 1395ww, 1396a and 7412 at 119-149 each list a sources layer (versions
`2d0d3394565fab4f`, `10a9cd18c3e19260`, `c7e2b5a0008d8efb` and `791c4a41e50b1c2b`). The site
serves every set `provenance/store` holds, and the store has a layer for every section in force
of Title 42: 6,673. The largest layers are those of 42 U.S.C. 1395ww (368,407 characters of text,
3,439 spans) and 1396a (275,173 characters, 3,335 spans, 96 sources).

**The Sources view on the largest sections of Title 42.** The deployed reader answers the
session's container with Cloudflare's challenge page (403, "Just a moment..."), with the `usc_h`
cookie, so `/app/us/usc/t42/s1395ww?view=sources` was not opened on the site. On 2026-12-23 the
reader was run from `79f7d87f` with `astro dev` and
`API_BASE_URL=https://uscode.linkedlegislation.org`, and the pages were opened in headless
Chromium at 1280 by 900, the pages' own `/api/v1` requests answered by the deployed API. From
the click on the Sources control to the first mark in the text, the fetch of the layer file and
of the view's code included: 952 to 970 ms for 42 U.S.C. 7412 (three runs; 457 `mark.lyr`
elements on the page, 4 sources), 1,214 and 1,265 ms for 1395ww (5,598 elements, 52 sources) and
1,258 ms for 1396a (one run; 4,595 elements). The article's text is the same before the view is
opened, while it is marked and after the control is closed, no mark is left in the article after
closing (those that remain are the keys in the list of sources), and no run had a page error. A
click on a passage of 1395ww that Pub. L. 98–21 added opened its card (`1983b`, 1 of 134). Not
opened: the deployed reader's own pages, a window below 40em, **Sources by provision**, and any
browser other than Chromium.

**Title 42, the 107 other chapters after chapter 7.** The 19 chapter sets on housing, the 24 on
nutrition, health and social programs, `held-13` and `held-14` are live: pull request 156 was
merged on 2026-12-23, and after its deploy `/api/v1/layers` lists 138 sets, all live, and the
section answers of 42 U.S.C. 1437, 1758 and 12501 each list a sources layer. The 38 chapter sets
on energy and science, the 26 other chapter sets and `held-15` are in `provenance/store` with
`published` descriptors, 2,427 sections; all were built in a session by `claude-opus-5-6`
workers and have no bill. After the deploy that carries them `/api/v1/layers` should list 203
sets, among them `t42-ch23 true 236`, `t42-ch149 true 284` and `held-15 true 2`, the section
answers of 42 U.S.C. 1864, 2011, 3121, 7101 and 16191 should each list a sources layer, and
`/app/us/usc/t42/s2011?view=sources` should open with the text marked. Every chapter descriptor
of Title 42 then has `published`, and 6,648 of the title's 6,673 sections in force have a layer;
the other 25 are the sections whose text is over 12,000 words. `/api/v1/status` reports
`119-162not155` as the newest complete release point. It changed titles 15, 26, 40 and 41, and
the sections of Title 42 are on their versions of 119-149. No page was opened in a browser.

**Title 42, chapters 85 and 116.** `t42-ch85` (the 177 sections in force of chapter 85, Air
Pollution Prevention and Control, other than 7412 and 7545) and `t42-ch116` (the 18 of chapter
116, Emergency Planning and Community Right-To-Know) are in `provenance/store` with `published`
descriptors. Both were built in a session by `claude-opus-5-6` workers on `attribute-4` and
`review-4` (ADR-0129) and have no bill. On 2026-12-23 `/api/v1/layers` lists 91 sets, all live.
After the deploy that carries the two it should list 93, among them `t42-ch85 true 177` and
`t42-ch116 true 18`, the section answers of 42 U.S.C. 7401, 7410, 7521 and 11001 should each
list a sources layer, and `/app/us/usc/t42/s7410?view=sources` and
`/app/us/usc/t42/s11001?view=sources` should open with the text marked. `t42-05` to `t42-10`,
which the two tables of costs above list, are removed: each chapter after chapter 7 has a
descriptor of its own (`provenance/sets/README.md`). The Statutes at Large site knows the collector's token (ADR-0131)
after the deploy of statutes-at-large pull request 49.

**Title 42, 24 smaller chapters.** `t42-ch21a` to `t42-ch21g`, `t42-ch45`, `t42-ch50`,
`t42-ch55`, `t42-ch63`, `t42-ch63a`, `t42-ch65`, `t42-ch68`, `t42-ch76`, `t42-ch82`, `t42-ch86`,
`t42-ch103`, `t42-ch110`, `t42-ch114`, `t42-ch126`, `t42-ch133`, `t42-ch144` and `t42-ch157`
(690 of the 709 sections in force of those chapters), `held-11` (17 of the 19 they held),
`held-12` (42 U.S.C. 6923 and 9611), `t42-ch103-2` and `t42-ch103-3` (6 sections each of
chapter 103) are in `provenance/store` with `published` descriptors. The 28 were built in a
session and have no bill. After the deploy that carries them, `/api/v1/layers` should list 91
live sets, among them `t42-ch50 true 73`, `t42-ch68 true 105`, `t42-ch82 true 111`,
`t42-ch103 true 41`, `t42-ch126 true 52`, `t42-ch157 true 40`, `held-11 true 17`,
`held-12 true 2`, `t42-ch103-2 true 6` and `t42-ch103-3 true 6`. The section answers of 42
U.S.C. 2000bb, 3604, 4321, 5121, 6901, 9601, 9604, 9616, 12101 and 18001 should each list a
sources layer, and `/app/us/usc/t42/s12101?view=sources`, `/app/us/usc/t42/s9604?view=sources`
and `/app/us/usc/t42/s9616?view=sources` should open with the text marked. The layer the site
serves for 42 U.S.C. 9616 is the one of `t42-ch103-3`, whose headings have Pub. L. 99–499 as
their source. The two tables of costs above list `t42-06` to `t42-10` with the sections they had
until 2026-12-19; they are now 859, 591, 782, 801 and 724 sections
(`provenance/sets/README.md`). `deploy/layers-build.sh` refuses the 28 sets, whose descriptors
have `published`.

**Title 5.** `t5-01` to `t5-06` (1,103 of the 1,126 sections in force of Title 5 other than
3108), `held-4` (the 14 sections `t5-01` to `t5-04` held) and `held-5` (the 9 `t5-05` held) are
in `provenance/store` with `published` descriptors. After the deploy that carries them,
`/api/v1/layers` should list `t5-01 true 178`, `t5-02 true 217`, `t5-03 true 223`,
`t5-04 true 150`, `t5-05 true 244`, `t5-06 true 91`, `held-4 true 14` and `held-5 true 9`
(47 live sets), the section answers of 5 U.S.C. 101, 552, 5314, 8339 and 13146 should each list a
sources layer, and `/app/us/usc/t5/s101?view=sources`, `/app/us/usc/t5/s552?view=sources`,
`/app/us/usc/t5/s8339?view=sources` and `/app/us/usc/t5/s13146?view=sources` should open with
the text marked. The section answer of 5 U.S.C. 3108 lists no layer. The eight were built in a
session and have no bill.

**17 U.S.C. 109, 115, 119 and 701.** `held-3` (17 U.S.C. 109, 119 and 701, which `t17` held)
and `t17-s115` (17 U.S.C. 115) are in `provenance/store` with `published` descriptors. After the
deploy that carries them, `/api/v1/layers` should list `held-3 true 3` and `t17-s115 true 1`
(39 live sets), the section answers of the four should each list a sources layer, and
`/app/us/usc/t17/s109?view=sources`, `/app/us/usc/t17/s115?view=sources`,
`/app/us/usc/t17/s119?view=sources` and `/app/us/usc/t17/s701?view=sources` should open with
the text marked. Both were built in a session and have no bill.

**Titles 3 and 17.** `t3` (58 sections, every section in force of Title 3) and `t17` (146 of
the 149 sections in force of Title 17 other than 115) are in `provenance/store` with `published`
descriptors. On 2026-12-12, after the deploy of pull request 144, `/api/v1/layers` lists
`t3 true 58` and `t17 true 146` (37 live sets, and `t42-02` staged), and the section answers of
3 U.S.C. 401 and 17 U.S.C. 107 and 501 list their layers. `/app/us/usc/t3/s401?view=sources`,
`/app/us/usc/t17/s107?view=sources` and `/app/us/usc/t17/s501?view=sources` should open with
the text marked; a script that asks for a page under `/app` gets a Cloudflare challenge, so the
pages were not opened from the session. Both were built in a session and have no bill.

**Title 35.** `t35` (168 sections, every section in force of the title) is in
`provenance/store` with a `published` descriptor. On 2026-12-12, after the deploy of pull
request 143, `/api/v1/layers` lists `t35 true 168` (35 live sets, and `t42-02` staged), and the
section answer of 35 U.S.C. 101 lists its layer. `/app/us/usc/t35/s101?view=sources`,
`/app/us/usc/t35/s102?view=sources` and `/app/us/usc/t35/s271?view=sources` should open with
the text marked. It was built in a session and has no bill.

**A layer build on the box (ADR-0105).** Three steps on the box, none of which a deploy does:

1. Add `LAYERS_ANTHROPIC_API_KEY=…` to `.env` beside `docker-compose.prod.yml`.
2. `sudo bash deploy/install-crons.sh`, which writes the line that continues a waiting build.
3. `bash deploy/layers-build.sh SET` as `ec2-user`, for a set whose descriptor has no `published`.

Ari reported step 1 done on 2026-12-06. The sets waiting for a build are `t42-03` to `t42-10`,
Title 42 from chapter 7 on (`provenance/sets/README.md`), one at a time. Started with `nohup`, a
build goes on after the SSM session ends:

```bash
cd /home/ec2-user/uscode-redesign
nohup bash deploy/layers-build.sh t42-03 > /dev/null 2>&1 &
tail -f /var/lib/uscode/layers-build/state/logs/t42-03.log
```

The set's report (`/api/v1/layers/sets/t42-03/report`) has the tokens and the dollars of the
build.

The build writes with the instance role's `s3:PutObject` on `usc/*`. When it has finished,
`curl -s https://uscode.linkedlegislation.org/api/v1/layers | jq '.sets[] | select(.id=="SET")'`
shows the set with `"live": false`, and a section page with `?view=sources&set=SET` shows a
staged section. `bash deploy/layers-build.sh --status` lists the builds.

Still to do for the bucket: versioning, and a replication rule on `usc/layers/` to a bucket in a
second region. No credential in the build sessions can do either.

**A section source for the classification-table path (ADR-0095).** `python -m ingest
sections-update` reads sections from a URL template (`USC_SECTION_URL`), a directory or a title
file. uscode.house.gov serves one section only as rendered HTML (`/us/usc/119-134/t26/s501/`,
captured 2026-10-27), which the URL source refuses, so `USC_SECTION_URL` is unset and a daily run
that has sections to fetch exits red with "USC_SECTION_URL sets the section source". `--title-file`
with a downloaded title zip or the all-titles zip runs the same path by hand.

**Finish the ADR-0082 repair on the box — two hand steps.** Both were blocked from the session
that made the fix (its auto mode refuses remote writes).

1. Delete the half-loaded row. It has nothing behind it — 0 `section_release_map` rows and 0
   `guid_map` rows for the pair — and `load-all` redoes any pair without the marker on its next
   run. The reader ignores the row once ADR-0082 is deployed; until then this is what makes title
   42 answer. On the box:

   ```bash
   docker compose -f docker-compose.prod.yml exec -T db psql -U uscode uscode -c "
   delete from title_versions tv using release_points rp, titles t
   where rp.id=tv.release_id and t.id=tv.title_id
     and rp.label='119-102' and t.num='42' and tv.sections_loaded is null"
   ```

   Then `curl -s https://uscode.linkedlegislation.org/api/v1/us/usc/t42/ch6 | jq '.sections | length'`
   should be non-zero and `served_from.label` should read `119-83`.
2. Merge and deploy ADR-0082, then run the sweep so title 42 at 119-102 (and 119-103, by then)
   actually loads: `bash deploy/update-corpus.sh --force` on the box, or the Monday Actions run.
   The end of that log should read `published USCode/CorpusIncomplete=0`.

**The manual install pass on real devices (ADR-0079, ADR-0080, ADR-0081).** Add to Home Screen has
no emulation, so nothing in CI has verified the installed experience. Once the PWA phases deploy,
against `https://uscode.linkedlegislation.org`:

- **iOS Safari** — Share → Add to Home Screen: the icon and name come from the manifest (or the
  `apple-touch-icon`), the app opens standalone with no browser chrome, cross references navigate
  in place, and the More menu shows no install row inside the app. Airplane mode: a section read
  before opens; an unvisited one shows `/app/offline`.
- **macOS Safari** — File → Add to Dock: same checks.
- **Desktop Chrome or Edge** — More › Help shows **Install this app**; the click prompts; after
  installing, the row is gone and the title bar follows the theme toggle. In a notched or
  landscape window, the sticky chrome clears the safe-area insets (ADR-0079's recorded
  `--sticky-h` refinement is taken up only if a deep link lands behind the bar here).

Record the result in this file when done.

**The version-change annotations (ADR-0074) are on the box.** Migration `b6e1f0a2c9d4` landed with
the 2026-08-31 deploy (`deploy-on-box.sh` runs `alembic upgrade head`), and the one-time backfill
ran 2026-09-01 against the box at `45a581f`:

```bash
docker compose -f docker-compose.prod.yml exec -T api \
    uv run python -m ingest version-changes --report --out /app/data/manifests
```

**65,938 sections, 489,738 change rows, 30,250 law rows, 489,738 hashes back-filled in 1,295s** —
21m35s, against 7m50s on the development machine. The site stayed up throughout: load average
peaked at 1.43, `/app/us/usc/t16/s45f` answered in 0.54s and `/api/v1/status` in 0.26s.

`--report` writes to `/app/data/manifests` rather than its `docs/verification/` default, which
exists only inside the container and goes with the next image recreate; that path is the
host-mounted volume, so the artifact is at `/var/lib/uscode/manifests/version-changes.json` on the
box. The repo's committed copy stays the development corpus's, the `database.json` rule. **Every
leaf of the box's report matches the committed one but `generated_at`** — `by_kind` counts and
shares, `change_rows`, `concurrent` 77,596, `law_rows` 30,250, `text_classified` 16,201 at 49.25%,
`transitions` 423,800 — which is two independently loaded corpora agreeing on the annotations.

Re-check it on the box with the attribution split, which is the artifact's numbers from the rows
themselves:

```bash
docker compose -f docker-compose.prod.yml exec -T db psql -U uscode -d uscode -At -F'|' \
    -c "select change_kind, attribution, count(*) from section_version_changes group by 1,2 order by 1,2"
```

Or from outside: `/api/v1/sections/us/usc/t16/s777c/versions` carries eight `classified` text
transitions, each naming a law that is both in the classification tables and newly in the section's
source credit, and `/app/versions/us/usc/t16/s777c` renders all 43 entries with `data-change-kind`
and the `Pub. L. 113–159` chips (EN DASH).

The command is resumable — an interrupted run continues where it stopped, and `--title` bounds a
run to one title. Run it when nothing is deploying: a deploy recreates the `api` container and
kills the `exec`, the ADR-0035 cost the reindex met above. A kill lands between committed batches,
so what is written stays written; the one case resuming cannot repair is a section whose rows were
rewritten in part — the resume skip is a change-row/version-group count equality (ADR-0074), which
sees a missing row and not a stale one — and `--title N --recompute` on the title that was in
flight settles it. `--quiet` is deliberately absent: it passes `on_event=None`, which is the
per-title progress line, the every-tenth-batch elapsed line, and the warning that
`classification_entries` is empty. The scheduled run in `update-corpus.sh` keeps the flag, because
its output is a log file nobody reads on the happy path.

**The classification rows are on the box; the pages that serve them are not.** Run 2026-08-13
through SSM against the running `api` container, which already carried the loader (the box is at
`66354dd`, with migration `0044883c483c` at head):

```
docker compose -f docker-compose.prod.yml exec -T api uv run python -m ingest classification --quiet
```

**33 documents linked, 33 loaded, 0 unchanged, 0 skipped, 0 failed; 144,858 rows written in
110.0 s** — 144,837 `classification_entries` across 31 public law order tables, 21 `ecct_entries`,
33 `classification_files`. The same totals the development corpus holds, and the warnings are the
same class Wave 2 recorded: a Sec. cell running into a letter-numbered Statutes at Large page, in
vintages with no statviewer anchor to key on.

**That deploy has since happened.** `/app/classification` and `/api/v1/classifications/tables`
answer 200 on the box, confirmed 2026-08-19. The two checks below were the ones to make when it
landed, and are kept as the way to re-check:

1. Check `/app/classification` renders the registry and reports 144,837 rows.
2. `classification_source_checks` holds 0 rows — the loader does not write one, `classification-check`
   does. Until the first poll the index page reports the baseline instead: "The classification
   tables were last checked on 08/13/2026, when this site loaded them from uscode.house.gov"
   (`CLASSIFICATION_BASELINE_CHECKED_AT` in `api/schemas.py`, flagged `baseline` in
   `/api/v1/classifications/tables`). The daily cron writes a real row within a day of the deploy,
   since the new `deploy/update-corpus.sh` runs the check before anything else, and owns the date
   from then on.

Everything else this list used to hold is done. `ingest verify` passes on the box (3,153 title-versions
across 381 release points and 58 titles; 91.0% dedupe; the six count mismatches are exactly the
ADR-0021 ones CLAUDE.md documents — `113-296not287/54`, `114-329/10`, `115-8/10`, `117-80/19`,
`117-110not103/19`, `117-111not103/19`; report at `docs/verification/database.json` **on the box**,
not committed from there since the repo copy is the development corpus's). The smoke tests ran
against the live host — the table at the top of this file *is* their result. `deploy.yml` has run
green on `workflow_run` a dozen times, which is the automated path proving itself. `update-corpus.yml`
ran green on `workflow_dispatch`.

**Nothing else is outstanding.** The last two items this list carried are both closed:

- **Alarm delivery is confirmed working** — the mail arrives (see above).
- **The `usc/db/` lifecycle rules were created in the S3 console on 2026-08-03**, by an account
  admin, rather than by `deploy/mirror-lifecycle.sh` — because no credential on the development
  machine can set one (below). The script stays as the reproducible version and as the record of
  what the rules are meant to say.

**Caveat, stated rather than glossed: this deployment cannot verify its own retention rules.**
`s3:GetLifecycleConfiguration` is denied to `uscode-admin` (= the IAM user
`linkedlegislation-deploy`) and to `uscode` (= `uscode-mirror-dreamproit-user`); both are
object-level identities. So the line above is *reported*, not measured — the only claim in this file
resting on someone having looked at a console rather than on a command anyone can re-run. With the
permission, one command settles it:

```bash
aws s3api get-bucket-lifecycle-configuration --bucket uscode-mirror-dreamproit
```

Expected: two rules, **both filtered to prefix `usc/db/`** — `expire-db-dumps` (current versions 365
days, noncurrent versions 30, incomplete multipart uploads 7) and `expire-db-dumps-delete-markers`
(`ExpiredObjectDeleteMarker`). Two rules and not one because S3 rejects `ExpiredObjectDeleteMarker`
alongside a day-based expiration in the same rule.

**The thing to check if you check nothing else is the prefix.** A rule scoped to the whole bucket
expires `usc/releases/` as well — the 9.7 GB ADR-0013 calls the corpus of record — and it would look
like a working retention policy for about a day. In the console that mistake announces itself: an
unfiltered rule makes you tick *"I acknowledge that this rule will apply to all objects in the
bucket"*, so being asked that question is the signal something is wrong.

### Why the console, and how to do it from a shell instead

**`uscode-admin` is not an admin.** It is the profile name for the IAM user
`linkedlegislation-deploy` — the table at the top of this file says so, and it still caught someone.
Neither it nor `uscode` can read or write a bucket lifecycle configuration. To use
`deploy/mirror-lifecycle.sh`, grant the permission, run it, and take it away again, in the same
attach/run/detach shape as `admin-grant.sh`. The first and third commands need an IAM-capable
identity — whatever ran `admin-grant.sh` originally:

```bash
aws iam put-user-policy --user-name linkedlegislation-deploy \
  --policy-name uscode-mirror-lifecycle-bootstrap \
  --policy-document file://deploy/mirror-lifecycle-bootstrap-policy.json

AWS_PROFILE=uscode-admin DRY_RUN=1 bash deploy/mirror-lifecycle.sh   # print, change nothing
AWS_PROFILE=uscode-admin bash deploy/mirror-lifecycle.sh             # apply

aws iam delete-user-policy --user-name linkedlegislation-deploy \
  --policy-name uscode-mirror-lifecycle-bootstrap
```

Defaults: current dumps expire after 365 days (~30 of them at the new rate, ~66 GB, on the order of
$1.50/month), noncurrent versions after 30, incomplete multipart uploads after 7. Override with
`EXPIRE_AFTER_DAYS` / `NONCURRENT_AFTER_DAYS`.

**Run it with `DRY_RUN=1` first, now more than before.** `put-bucket-lifecycle-configuration`
**replaces** a bucket's entire configuration rather than merging into it, and there are now
console-created rules to lose. The script refuses to overwrite a configuration it does not
recognise, which from here on is the refusal working rather than a problem. It also refuses when it
cannot *read* the current one — writing it caught that bug in its own first draft, where `|| true`
collapsed "no configuration exists" and "AccessDenied" into the same empty string, so run with the
deploy profile it announced "none — this will be the first".

**The detach is not ceremony.** `s3:PutLifecycleConfiguration` on this bucket is a
destroy-the-corpus capability wearing a housekeeping name. Nothing in the ongoing deploy path needs
it, and the box deliberately cannot do any of it: the instance role has `s3:PutObject` on `usc/*`
and **no `s3:DeleteObject`**, so the one writer of the corpus of record cannot delete it. That
should stay true — expiry is the bucket's job precisely so that no credential living on the box
needs the power to delete.

## The backup follows the data, not the clock

**The nightly `pg_dump` is gone.** It wrote a 2.2 GB dump to
`s3://uscode-mirror-dreamproit/usc/db/` every night at 04:17 UTC — roughly 360 near-identical
copies a year, about 66 GB a month growing forever, of a corpus that OLRC republishes a few dozen
times a year. The US Code does not change nightly, so neither should the backup.

The dump now runs at the end of `deploy/update-corpus.sh`, **gated on `load-all` having actually
written something** — the event that invalidates the previous dump. Not gated on the mode the
script was called in: the weekly `--force` sweep reaches that point having loaded nothing on most
weeks (last Monday: `planned 3153: 0 loaded, 3153 skipped`), and that run should not produce a
backup. It is taken *after* the `verify` gate passes, because a dump taken before it could preserve
exactly the corruption the gate exists to catch, and it would be the copy someone restores from.

Expected volume: **a few dozen dumps a year instead of 365**, each still a full snapshot including
accounts — unlike the seed dump that built this box, which excluded them so 1,301 test users would
not land on a public site. Restoring production should restore production.

**A latent bug went with it.** The cron line ran under `bash` with no `set -o pipefail`, and
`pg_dump | aws s3 cp -` with a `pg_dump` that dies half way is an `aws` that uploads what it got and
exits 0 — a truncated dump, stored under a name that says it is a backup, reported as a success.
`update-corpus.sh` has `set -uo pipefail` at the top, so the pipeline's failure is the script's.
A failed dump now exits the script non-zero even though the corpus loaded fine, so it shows up as a
red weekly run rather than as a line in a log nobody reads.

`deploy-on-box.sh` does not touch `/etc/cron.d`, so this needed
`sudo bash deploy/install-crons.sh` on the box to take effect.

**The daily check has now run unattended**, which is the claim ADR-0036 actually makes and it could
not be made on 2026-08-02, when every check so far had been one a human typed. From the box's
`source_checks`:

| checked_at (UTC) | ok | release points | what ran it |
|---|---|---|---|
| 2026-08-03 10:54:21 | t | 382 | the weekly Actions sweep's own `inventory` step |
| 2026-08-03 10:52:53 | t | 382 | the weekly Actions sweep (Monday, `--force`) |
| **2026-08-03 06:41:04** | **t** | **382** | **the box's cron, unattended** |
| 2026-08-02 16:26:53 | t | 382 | by hand, when the cron was installed |

`/var/lib/uscode/logs/check.log` for the 06:41 run reads `nothing new since the last check` /
`no new release points` / `nothing to do`, start to finish in **6 seconds** — one HTTP request and
one row, which is exactly the cheap path ADR-0036 designed for the ~360 days a year when OLRC has
published nothing. The two rows 88 seconds apart at 10:52 are ADR-0036's named cost ("two source
checks are recorded on days when the full chain runs"), here caused by the weekly `--force` sweep
rather than by new law.

The weekly sweep also ran green **on its own schedule** for the first time (run `30807277322`,
10m30s), having previously only been proven by `workflow_dispatch`.

**The box side of ADR-0036 is done and proven**, 2026-08-02 16:26 UTC:

| step | result |
|---|---|
| `deploy/install-crons.sh` | `/etc/cron.d/uscode` rewritten with the daily check at 06:41 UTC beside the existing dump and purge |
| `update-corpus.sh --check-only` | 382 release points, newest `119-102not101` (2026-07-12), `nothing new since the last check`, 7 seconds |
| `USCode/SourceCheckStale` | published, value 0 |
| `deploy/alarms.sh` | `uscode-source-check-stale` created, `treat-missing-data: breaching`, 86400 s × 2 |
| `/api/v1/status` (live) | `ok: true`, `stale: false`, `behind_by: 0`, `release_points_seen: 382` |
| `/app/releases` (live) | "Checked uscode.house.gov for new release points in the last hour." |

Before the check ran, the same endpoint answered `last_checked_at: null, stale: true,
behind_by: null` — a corpus restored from a dump on a box whose schedule had never fired, which is
exactly the state ADR-0036 exists to make visible rather than let pass for "current".

`deploy-on-box.sh` does not touch `/etc/cron.d`, so **re-run `install-crons.sh` after any edit to
it**, and on any rebuilt box (`bootstrap-box.sh` calls it, so a from-scratch bring-up is covered).
Note that running it as root over the ec2-user checkout makes `git` complain about "dubious
ownership" — harmless, and only affects `git` commands, not the script.

The smoke block, kept because it is the copy-paste version and every line should be checked against
what it *should* say, not just that it returned:

   ```bash
   SITE=https://uscode.linkedlegislation.org

   # The demo URL end to end: the citation redirector into the reader (PLAN §10).
   curl -sL -o /dev/null -w '%{http_code} %{url_effective}\n' \
     -H 'Accept: text/html' "$SITE/us/usc/t16/s45f/c/5?date=07/12/2026"

   # Same URL, JSON — should land on /api/v1 rather than the reader.
   curl -sL -o /dev/null -w '%{http_code} %{url_effective}\n' \
     -H 'Accept: application/json' "$SITE/us/usc/t16/s45f/c/5"

   # ADR-0018: pinned is immutable, unpinned is five minutes.
   curl -sI "$SITE/api/v1/us/usc/t16/s45f?release=119-102not101" | grep -i cache-control
   curl -sI "$SITE/api/v1/us/usc/t16/s45f"                        | grep -i cache-control

   # Search over the real corpus, not a smoke slice.
   curl -s "$SITE/api/v1/search?q=conservation" | head -c 300

   # ADR-0029: the diff budget is the tightest in the project, so this should
   # start returning 429 with a Retry-After rather than collapsing.
   for i in $(seq 1 8); do
     curl -s -o /dev/null -w '%{http_code} ' \
       "$SITE/api/v1/diff/us/usc/t16/s45f?from=119-99&to=119-102not101"
   done; echo
   ```

   Known-good anchor from CLAUDE.md: `id0b32dff7-810c-11f1-b7ce-bdea3d14cbdd` ↔
   `/us/usc/t16/s45f/c/5`.

## Known debts this deployment did not create

- **USWDS mono fonts 404 on every page.** Six `@font-face` rules point at `/app/uswds/fonts/`,
  which has never shipped; the family is referenced by `.usa-input`, `.usa-select` and the
  checkbox/radio labels, so the search box triggers it everywhere. Fix by shipping the woff2
  files or by changing `$theme-font-type-mono` deliberately and *looking* at the result — an
  earlier attempt to do the latter was reverted because it silently changed how form controls
  render (commit `7eed41d`).
- **`make test-slow` has never passed in CI.** Both nightly runs report exactly 551 MB peak RSS
  for a 32 MB parse against a 150 MB bound. It is not a streaming regression: on aarch64 Linux
  the same parse is flat against file size (0.3 MB → 19 MB, 23 MB → 31 MB, 33 MB → 33 MB) and
  `MALLOC_ARENA_MAX` changes nothing; macOS gives 48 MB. The bound was calibrated on a Mac and
  something about GitHub's x86_64 runners inflates it ~16×. **The box is arm64, where streaming
  is intact**, so `load-all` and the weekly update are memory-safe on 8 GB. Fix by recalibrating
  per platform or by asserting the scaling property instead of an absolute number.
- Everything in CLAUDE.md's "Open debts" paragraph still stands.

## Cost

~$49/mo instance + ~$11/mo for 140 GB of gp3 + ECR storage ≈ **$60–65/month**. The Elastic IP is
free while attached to a running instance. Downsize path if that matters: stop, resize to
`t4g.medium`, set `OPENSEARCH_HEAP=1g`, start — but the 2 GB OpenSearch heap plus Postgres's 1 GB
`shared_buffers` is why `t4g.large` was chosen, so expect it to be tight.
