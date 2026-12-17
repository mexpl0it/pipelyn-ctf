# Pipelyn CTF — design

Status: approved 2026-12-17. Source: the CTF design "Pipelyn, a data platform with leaks"
(11 challenges, one per finding F1–F11 of a pentest report), plus the build decisions below.

## Intent

A deliberately vulnerable, offline, whitebox training CTF for security students (HTB Easy–Medium).
Players learn to tell normal from abnormal behaviour: every challenge has a control that behaves
correctly next to the bug. They also learn to report: every writeup is shaped like a pentest finding.
Players get the source of `api`, `agent` and `engine`.

## Goals, non-goals, anti-goals

- Goal: `make up` on a laptop gives a playable CTF in under two minutes; `make test` proves every
  challenge is still solvable and every control still holds.
- Goal: all text in English (GUI, API, CTFd cards, hints, README, writeups).
- Non-goal: a production-grade data platform. Pipelyn does just enough to make the bugs realistic.
- Anti-goal: anything from the real client in the repo — no client name, registry names, routes,
  code or data. Writeups refer to findings by number only ("F4"), never by client or URL.
- Anti-goal: outbound network traffic at runtime, or a stack that is reachable from outside localhost
  by default.
- Anti-goal: bugs that are signposted. Each bug is a small realistic mistake in otherwise clean code;
  comments state a reasonable assumption and never point at the bug.

## Constraints

- Runs on Docker and on rootless Podman (the dev machine is rootless Podman 5.7 with docker-compose
  2.40, 3.3 GB RAM, 2 cores). No container socket in any container. No host ports below 1024.
- Memory budget: whole stack incl. CTFd under ~1 GB RSS. Lightweight helpers use the Python stdlib
  HTTP server; one shared Python base image.
- Players need only Docker (or Podman) and `make`. Host scripts are POSIX `sh`; no host Python.
- Flags are generated per instance into `.env` at first `make up` and differ per instance.
  Flag form: `PIPE{<slug>_<8 hex>}`, short enough to fit in 64 bytes.

## Approaches considered

1. **Follow the design literally**: each service publishes its own host port, the agent starts engine
   containers via the container socket. Rejected: socket mounting is fragile on rootless Podman and
   opens an escape route that is not part of the lesson; publishing from many containers means every
   one of them needs an egress-capable network.
2. **Chosen: one ingress, internal-only networks, emulated mounts.** Traefik is the only container on an
   egress-capable network and publishes all host ports. Every other container sits on `internal: true`
   networks, so nothing can reach the internet. The agent stages `dirname(inputPath)` as a read-only
   input bundle for the engine instead of a bind mount — same bug, same lesson, no socket.
3. **Single monolith image for everything**: cheapest to build, but it blurs which source belongs to
   which component, and the relay/api "same image" point of F5 is lost. Rejected.

## Architecture

### Networks

| Network | Type | Members |
|---|---|---|
| `edge` | normal bridge (host port publishing) | proxy only |
| `app` | `internal: true` | proxy, web, api, relay, scheduler, registry-store, seed, catcher, sftp, ctfd, writeups |
| `player` | `internal: true` | proxy (aliases `proxy`, `registry`), player tools, tester: they reach the lab only through the proxy, like a player |
| `cell` | `internal: true`, subnet `198.18.0.0/24` | api, relay, agent-hr, engine, crm, sftp, catcher, opsmeta (`198.18.0.10`) |

### Host ports (all via proxy, bound to `${BIND_ADDR:-127.0.0.1}`, shifted by `PORT_OFFSET`)

| Port | Entry point | Backend | Mode |
|---|---|---|---|
| 8080 | Pipelyn GUI + API | `web:8080`, `api:8000` for `/api`, `/public`, `/relay`; `/internal` blocked | HTTP router |
| 8443 | relay | `relay:8443` | TCP passthrough ("direct") |
| 5000 | registry | `registry-store:5000` | HTTP router: anonymous GET/HEAD on `ci/advisory-db`; scanner account: GET/HEAD on current cell tags (`cell/*:1.9`) and blobs; GET/HEAD → basic auth {pull, ci}; other methods → basic auth {ci} |
| 2222 | sftp | `sftp:22` | TCP passthrough |
| 9000 | catcher | `catcher:9000` | TCP passthrough |
| 8000 | CTFd | `ctfd:8000` | TCP passthrough |
| 8001 | writeups | `writeups:8001` | TCP passthrough (profile `writeups`) |

All plain HTTP. 443 from the original design became 8080 because rootless Podman cannot bind < 1024.

### Services

| Service | Image | What it does | Challenges |
|---|---|---|---|
| `proxy` | traefik v3, file provider | all ingress, `/internal` block, registry method/auth split | all, F5, F11 |
| `web` | base + static SPA | vanilla JS GUI, no build step | all |
| `api` | base + FastAPI + SQLite | control plane; public listener 8000, internal listener 8081 | most |
| `relay` | same image as `api`, `INTERNAL_PORT=0`, listens 8443 | canvas sessions for agents | F5, F8 |
| `scheduler` | base | nightly payroll tick (via api internal port), HR canvas bot | F6, F8 |
| `agent-hr` | base + agent | agent of pool `hr`: Ed25519 signed requests, leases jobs, stages input, calls engine, pulls canvas edits | F3, F8 |
| `engine` | base + engine | connectors REST (httpx, follows redirects, auth header on every request), SFTP (basePath + locator joined), Delta stub (rejects `..`), file (staged input) | F4, F10, F3 |
| `sftp` | own image (alpine + openssh; atmoz/sftp has no arm64 build), runs as root | chrooted SFTP-only user `hr`, `upload/` and `private/`, files written at start from env | F10, final |
| `crm` | base, stdlib http | customer REST API, `X-Api-Key`, `/export?to=` → 302, Link paging | F4 |
| `registry-store` | registry:2, no auth (auth is in proxy; players call the proxy `registry`) | repos `cell/*`, `agent/*`, `ci/advisory-db` | F11, F1 |
| `opsmeta` | base, stdlib http, `198.18.0.10` | metadata endpoint, `/latest/flag` | F9 |
| `catcher` | base, stdlib http | logs every request with headers, web view | F4, F3 |
| `seed` | base image, one-shot | pushes synthetic OCI images + advisory DB into the registry (reproducible layers, so re-running only re-tags) | F11, F1 |
| `ctfd` + `ctfd-init` | ctfd/ctfd (SQLite, no Redis) + one-shot importer | scoreboard, hints, flags from `ctfd/challenges.yml` + `.env` | — |
| `writeups` | mkdocs, profile `writeups` | writeup site | — |
| `scanner`, `agentctl` | profile `tools` | player tools run with `docker compose run --rm` | F1, F2, F8 |
| `tester` | profile `test` | runs `tests/` against the player-facing endpoints through the proxy | — |

The API database is one SQLite file (WAL) on a volume shared by `api` and `relay`. The api seeds it on
first start from env; `POST /api/v1/lab/reset` re-seeds it; `make reset` recreates all volumes.

### Domain model (api)

Tenants (`hoppa` = Brouwerij Hoppa, plus a second tenant `kade` for isolation controls) → workspaces
(`marketing`, `finance`, `hr`) → memberships with role Owner/Admin/Builder/Viewer. Connections
(sftp/rest/delta; secret write-only; can be shared with other workspaces), pipelines (steps), schedules
(cron, active/paused, notes), runs, webhooks, API keys, compute pools (per workspace), agents,
enrollment tokens, jobs (spec JSON), canvas sessions + edits, audit log, CI runs.

Capabilities per role: Viewer `pipelines.read runs.read connections.read`; Builder adds
`pipelines.write runs.write schedules.write webhooks.write canvas.use keys.own`; Admin adds
`connections.write jobs.write pools.manage audit.read`; Owner adds `members.manage`.
JWT principals get capabilities from current memberships; API-key principals get them from the grants
stored on the key (this is F7).

Auth: login returns a JWT (HS256) in an HttpOnly cookie and in the body; API accepts
`Authorization: Bearer <jwt|pk_…>`. Agents authenticate with Ed25519 signatures over
`METHOD\nPATH\nTIMESTAMP\nSHA256(body)` (headers `X-Agent-Id`, `X-Agent-Timestamp`, `X-Agent-Signature`).

### People in the seed

- `mila@hoppa.ctf` — the player. Builder in Marketing. Was Builder in Finance until last month
  (membership removed, old key with Finance grants still active). Password in her start notes.
- `ravi@hoppa.ctf` — HR analyst (Builder in HR); the canvas bot logs in as him.
- `jasper@hoppa.ctf` — Owner of all workspaces.
- `ops-bootstrap` — service account, Admin in all workspaces; its key is in `cell/api:1.8`.
- tenant `kade`: `noor@kade.ctf`, its own workspace and pool, used for cross-tenant controls.

## Challenges

Points: Welcome 50, Easy 100, Medium 200, Hard 300, final 500 (total 2,750). Hints cost 10/25/50 % of
the challenge, as fixed values. Dynamic scoring off. Unlock: 1–4 at start, 5 after 3, 6 after 4,
7 after 5, 8 after 2, 9 after 8, 10 and 11 after 9, final after 9.

| # | Name | Finding | Category | Level | Pts | After |
|---|---|---|---|---|---|---|
| 0 | Welcome | — | Intro | — | 50 | start |
| 1 | Silent Scanner | F1 | CI/CD | Easy | 100 | start |
| 2 | Key with a Memory | F7 | API auth | Easy | 100 | start |
| 3 | Behind the basePath | F10 | Connectors | Easy | 100 | start |
| 4 | Wrong Schedule | F6 | Authorization | Medium | 200 | start |
| 5 | Redirected | F4 | Connectors | Medium | 200 | 3 |
| 6 | Relay Backdoor | F5 | Infra | Medium | 200 | 4 |
| 7 | Six Addresses | F9 | SSRF | Medium | 200 | 5 |
| 8 | One Registry | F11 | Supply chain | Medium | 200 | 2 |
| 9 | Tailored Spec | F2 | Authorization | Hard | 300 | 8 |
| 10 | The Customer's Folder | F3 | Agent | Hard | 300 | 9 |
| 11 | Ghost in the Pool | F8 | Agent | Hard | 300 | 9 |
| F | Payday | chain | Chain | — | 500 | 9 |

**0 Welcome.** Flag in Mila's start notes, so every player can afford a first hint.

**1 Silent Scanner (F1).** Story: security says images are scanned every night. Bug: the scheduled
scan has failed for weeks because the runner cannot create a directory under `/usr/share/`
(`mkdir /usr/share/pipescan: permission denied`); push scans pass. Visible on the CI page. Control:
push scans are green (the advisory appeared after the last push). Flag: run the provided scanner
(`docker compose run --rm scanner …`) with a writable cache dir against the current `cell/api`
image; it pulls `ci/advisory-db` from the registry and reports one vulnerable package; the flag is the
advisory id. Hints: (1) look at runs that were not triggered by a push; (2) filter on event `schedule`
and read the failing step; (3) give the scanner a directory it can write to.

**2 Key with a Memory (F7).** Story: Mila left Finance last month; her role is gone but her notes
hold an old API key. Bug: the key is validated on every request, but its permissions come from the
grants stored on the key at creation; membership is not rechecked. Control: in the GUI and with her
JWT, Finance pipelines give 403. Flag: result of the last Finance run via `GET /public/v1/runs`.
Hints: (1) revoking a role is not revoking a key; (2) read how the key filter decides permissions;
(3) use the old key on the public API.

**3 Behind the basePath (F10).** Story: HR shares SFTP connection `hr-sftp` with Marketing so
Marketing can fetch the weekly report; basePath `/upload`. Bug: the engine joins basePath and
locator without rejecting `..`; the SFTP server resolves `..` itself. Control: `weekly-report.csv`
gives one row; the Delta connector does reject `..`. Flag: last row of
`private/salaries_2025.csv`. Previews show at most 20 rows: the 2025 file has 12, while
`private/salaries_2026.csv` (the final's flag, last of 169 rows) cannot be read through a preview.
Any later feature that reads through `hr-sftp` must keep that file's last row out of reach.
Hints: (1) a boundary that only lives in configuration is not a boundary; (2) compare the SFTP
path handling with Delta's; (3) take the locator one directory up.

**4 Wrong Schedule (F6).** Story: HR runs pipeline `payroll` every night — can you stop it from
Marketing? Bug: pause/delete check the workspace of the pipeline in the path, but load the schedule
by id only; the schedule id is on the public `/status` page. Control: pausing via the HR pipeline
gives 403; run-now via your own pipeline gives 404. Flag: `notes` of the schedule, returned by the
pause response. Hints: (1) a route with two ids sometimes checks only one; (2) read the pause route;
(3) put your own pipeline in the path and HR's schedule after it.

**5 Redirected (F4).** Story: the tenant shares REST connection `crm-prod` with an API key; Mila may
build steps with it but never see the key. Bug: the REST connector sets `X-Api-Key` on every request
and follows redirects to other hosts; a path with its own host replaces the base URL. Control:
`crm-sandbox` uses a bearer token, and the HTTP client drops `Authorization` on a cross-host redirect.
Flag: the API key itself, arriving in the catcher log. Hints: (1) where does the connector send the
key when the API redirects?; (2) look at `/export` of the CRM API and how the path is built;
(3) make the connector end up at `catcher`.

**6 Relay Backdoor (F5).** Story: the relay runs on its own port 8443; the Helm values say it is the
same image as the API. Bug: the relay starts without an internal port, and the internal-surface check
treats port 0 as internal, so internal routes answer on the public port. Control: the same route via
the proxy and on the API gives 404. Flag: response of `/internal/v1/support/admissions` for tenant
`hoppa`. Hints: (1) same image, different start arguments; (2) read the check that decides whether a
request is internal; (3) don't go through the proxy.

**7 Six Addresses (F9).** Story: a webhook test shows the status and the first 64 bytes of the
response; the egress filter should refuse internal addresses. Bug: the filter blocks loopback,
RFC 1918 and link-local but misses six special ranges: `198.18.0.0/15`, `100.64.0.0/10`,
`192.0.0.0/24`, `64:ff9b::/96`, `64:ff9b:1::/48`, `2002::/16`. An internal metadata service sits at
`198.18.0.10`. Control: `169.254.169.254` and `10.0.0.1` are refused in under 0.1 s. Flag: response
of `http://198.18.0.10/latest/flag`. Hints: (1) not every internal address is on the list; (2) read
the list of refused ranges and find what's missing; (3) look at ranges reserved for benchmarks and
tests.

**8 One Registry (F11).** Story: the agent installation bundle holds a pull credential meant for
`agent/*` images. Bug: one registry for everything, and the credential works for every repository,
including the cell's. Control: pushing with the credential gives 401. Flag: in a layer of
`cell/api:1.8`, file `/app/seed/hoppa.env` (added in one layer, deleted in a later one), which also
holds the Admin key `ADMIN_API_KEY` needed for challenge 9. Hints: (1) what else can you pull?;
(2) ask the registry for its catalog; (3) unpack the layers of the cell's image.

**9 Tailored Spec (F2).** Story: with the Admin key you are an administrator, but even an Admin
cannot read secrets back. Right? Bug: `POST /api/v1/compute/jobs` stores the spec verbatim. An Admin
creates an own pool and agent, submits a job with a `secretRef` to `hr-sftp`, and the agent receives
the password. Control: the connection never shows the password in GUI or API; the audit log only says
`job.submitted`. Flag: the `hr-sftp` password itself. Hints: (1) who decides which secrets an agent
gets?; (2) read the jobs route and how an agent fetches secrets; (3) create your own pool and agent.

**10 The Customer's Folder (F3).** Story: the HR machine has a customer SSH key; you can't reach that
machine. Bug: the agent gives the engine the directory of `inputPath` from the spec; an Admin can
write that spec, with a sink to an own URL. Control: choosing your own image via the spec does not work
(the `image` field is ignored). Flag: `/srv/customer/.ssh/flag.txt` on the HR agent, received via
`catcher`. Hints: (1) see which fields the agent reads from the spec; (2) read how the engine is
started; (3) combine `inputPath` with a REST sink.

**11 Ghost in the Pool (F8).** Story: an HR analyst opens a canvas on pool HR every minute and sends
an edit. Bug: when an agent pulls canvas edits, the relay compares only the tenant of the agent, not
the pool. Your own agent from challenge 9 can pull HR's edits; the session id is in the audit log.
Control: fetching secrets of a pool-HR job with your own agent gives 409. Flag: in a SQL comment in the
analyst's edit. Hints: (1) an error message names a check that doesn't have to be there; (2) read the
relay route for edits; (3) pull the edits with your own agent.

**Final — Payday (500).** Pull `cell/api:1.8` with the bundle credential → Admin key (8); submit a
job with a `secretRef` to `hr-sftp` and read the password with your own agent (9); log in directly to
`sftp` on port 2222 with it; the flag is in `private/salaries_2026.csv` (the 2025 file from
challenge 3 does not count).

## Player start kit (`player/`, generated per instance)

Mila's notes (password, old Finance key, Welcome flag, hostnames), the source of `api`, `agent`,
`engine`, the cell's Helm values, and an agent installation bundle with the registry pull credential
and instructions to run `agentctl` via `docker compose run --rm agentctl`.

## Repo layout

```
README.md  Makefile  docker-compose.yml  .env.example
scripts/          init-env.sh (flags/ports into .env, player notes from templates), wait.sh
services/         base/ api/ web/ agent/ engine/ crm/ opsmeta/ catcher/ scanner/ proxy/ registry/ sftp/ scheduler/ tester/
ctfd/             challenges.yml + importer
player/           templates/ + generated start kit
writeups/         mkdocs.yml + docs/00…11 + payday.md
tests/            lib.sh, controls/*.sh, solve/NN-*.sh, run.sh
docs/             this design + plans
```

`make up | down | reset | test | writeups | logs`. `make test` brings up a fresh stack, runs the
controls and every solve script in the `tester` container through the proxy (the player's path),
and fails if any flag or control is wrong.

## Writeups

One page per challenge plus Payday, shaped like a finding: summary (severity, CWE), where to look
(file + lines), normal behaviour (control with expected response), exploit (curl steps with
responses), why it works, fix (diff), in real life (finding number, CWE, OWASP API Top 10 2023).

## Build phases (stop after each, run `make test`, show what works)

1. api + web + seed (platform core, GUI, controls tests, make targets)
2. challenges 1–4 (CI + scanner + advisory DB, keys, SFTP/engine basics, schedules)
3. connectors and 5–7 (crm, catcher, relay, opsmeta, egress filter)
4. registry and agent 8–11 (synthetic images, pools/agents/jobs, agent-hr, canvas bot, agentctl)
5. CTFd, writeups, solve scripts for everything, README polish

## Left to the builder

Exact GUI look (product-like, restrained), table/column names, seed data volumes, error wording
other than where a challenge depends on it.
