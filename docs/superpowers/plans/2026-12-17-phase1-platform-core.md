# Phase 1 — Platform core (api + web + seed) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `make up` starts proxy + web + api with a seeded Brouwerij Hoppa tenant; a player can log in as Mila and use pipelines, schedules, connections, keys, webhooks, audit, CI and the public status page; `make test` proves every authorization control holds.

**Architecture:** Traefik is the only container on an egress-capable network and publishes `${BIND_ADDR}:${PORT_WEB}`; web (static SPA) and api (FastAPI + SQLite, public listener 8000 + internal listener 8081) live on the internal `app` network. Black-box tests run in a `tester` container through the proxy, i.e. along the player's path.

**Tech Stack:** Python 3.12-slim base image, FastAPI, uvicorn, PyJWT, stdlib sqlite3 + hashlib.scrypt; Traefik v3 file provider; vanilla JS ES modules (no build); bash + curl + jq tests; POSIX sh host scripts.

**Spec:** `docs/superpowers/specs/2026-12-17-pipelyn-ctf-design.md`

## Global Constraints

- All repo text in English. The real client's name never appears anywhere in the repo.
- Must run on Docker and on rootless Podman (docker CLI emulation + docker-compose 2.40). No container socket mounts. No host port < 1024.
- Host needs only docker/podman, make, sh, curl. No host Python.
- Ports bind to `${BIND_ADDR:-127.0.0.1}`; base ports web 8080, relay 8443, registry 5000, sftp 2222, catcher 9000, ctfd 8000, writeups 8001, each `+ PORT_OFFSET`.
- Only `proxy` joins the `edge` network; `app` and `cell` (198.18.0.0/24) are `internal: true`.
- Flags: `PIPE{<slug>_<8 hex>}`, generated once per instance into `.env`; never regenerated if `.env` exists.
- Secrets (connection secrets, key plaintext after creation, passwords) never appear in any API response or audit detail.
- Comments state reasonable assumptions and never point at a planted bug.
- Memory: lean processes; single shared base image `pipelyn/base:dev`.

## Review Focus

1. A connection secret or key plaintext leaking through list/detail/audit/error responses — Task 4 test greps every connection and audit response for the seeded secret values.
2. Lab reset while a player is logged in: the old JWT must keep working (seeded ids are deterministic per instance) — Task 5 test reuses a pre-reset token.
3. Re-running `make up` must not regenerate flags or passwords in an existing `.env` — Task 1 test runs init-env twice and compares.
4. Cross-tenant access answers 404, not 403 (no existence oracle across tenants) — Task 3 tests with `noor@kade.ctf`.
5. Rootless Podman specifics (FROM a locally built base, internal networks, published ports only on proxy) — Task 1 verification runs on this machine's Podman.

---

## File Structure

```
Makefile                       up/down/reset/test/logs/build/ps
docker-compose.yml             proxy, web, api (+ tester in profile test)
.env.example                   every variable, with generator tokens
.gitignore                     .env, player/generated/
scripts/init-env.sh            .env from .env.example (+ ports, + player notes); idempotent
scripts/wait.sh                poll http://BIND:PORT_WEB/api/health
services/base/Dockerfile       python:3.12-slim + requirements.txt (shared)
services/base/requirements.txt
services/proxy/traefik.yml     static: entrypoints, file provider
services/proxy/dynamic/http.yml routers/services for :8080
services/api/Dockerfile
services/api/app/config.py     Settings from env
services/api/app/db.py         connect(), init(), schema.sql
services/api/app/schema.sql
services/api/app/ids.py        new_id(prefix), seeded_id(prefix, name)
services/api/app/roles.py      ROLE_CAPS
services/api/app/security/passwords.py, tokens.py, keys.py, principal.py
services/api/app/audit.py
services/api/app/seed.py
services/api/app/routes/auth.py workspaces.py connections.py pipelines.py schedules.py runs.py keys.py webhooks.py audit.py status.py ci.py lab.py health.py
services/api/app/main.py       create_app()
services/api/app/serve.py      public + internal listeners
services/web/Dockerfile, server.py, static/index.html, static/css/app.css, static/js/*.js
services/tester/Dockerfile
tests/lib.sh  tests/run.sh  tests/controls/NN-*.sh
player/templates/notes-mila.md
```

---

### Task 1: Skeleton, env generation, base image, proxy + hello api on Podman

**Files:** Create `Makefile`, `docker-compose.yml`, `.env.example`, `.gitignore`, `scripts/init-env.sh`, `scripts/wait.sh`, `services/base/*`, `services/proxy/*`, `services/api/Dockerfile`, `services/api/app/main.py` (health only), `services/api/app/serve.py`, `services/tester/Dockerfile`, `tests/lib.sh`, `tests/run.sh`, `tests/controls/00-stack.sh`, `player/templates/notes-mila.md`.

**Interfaces:**
- Produces: `.env` variables — `BIND_ADDR PORT_OFFSET PORT_WEB PORT_RELAY PORT_REGISTRY PORT_SFTP PORT_CATCHER PORT_CTFD PORT_WRITEUPS JWT_SECRET SEED_SECRET MILA_PASSWORD STAFF_PASSWORD MILA_OLD_KEY ADMIN_API_KEY CRM_SANDBOX_TOKEN REGISTRY_PULL_PASSWORD REGISTRY_CI_PASSWORD AGENT_HR_ENROLL_TOKEN FLAG_00 … FLAG_11 FLAG_FINAL HR_SFTP_PASSWORD(=FLAG_09) CRM_PROD_KEY(=FLAG_05)`.
- Generator tokens in `.env.example`: `@hex16@`, `@hex32@`, `@words@` (word-word-NNNN), `@key@` (`pk_<8 hex>_<32 hex>`), `@flag:<slug>@`. Flag slugs: 00 welcome, 01 silent_scanner, 02 key_with_a_memory, 03 behind_the_basepath, 04 wrong_schedule, 05 redirected, 06 relay_backdoor, 07 six_addresses, 08 one_registry, 09 tailored_spec, 10 customers_folder, 11 ghost_in_the_pool, FINAL payday.
- Produces: `tests/lib.sh` functions `req METHOD PATH [TOKEN] [JSON]` (sets `STATUS`, `BODY`), `login EMAIL PASSWORD` (echoes token), `check_status WANT DESC`, `check_jq FILTER WANT DESC`, `check_absent STRING DESC`, `summary` (exit 1 on any failure); env `BASE=http://proxy:8080`.
- Produces: api serve contract — env `PUBLIC_PORT` (default 8000), `INTERNAL_PORT` (default 8081; `<= 0` = no internal listener); `GET /api/health` → `{"ok": true}`.

- [ ] **Step 1: Write `tests/controls/00-stack.sh`** — checks: `GET /api/health` → 200 and `.ok == true`; `GET /` → 200 and body contains `<title>Pipelyn`; `GET /internal/v1/ping` → 404 (proxy block). Plus a host-side check in `Makefile` target `test-env`: run `scripts/init-env.sh` twice on a temp copy and `cmp` the two `.env` files (idempotence); with `PORT_OFFSET=100` the generated `PORT_WEB` is `8180`.
- [ ] **Step 2: Run `make test`** — Expected: FAIL (no stack yet).
- [ ] **Step 3: Implement** `init-env.sh` (POSIX sh, randomness from `od -An -N.. -tx1 /dev/urandom`, `sed` substitution, writes `player/generated/notes-mila.md` from the template), base image, compose (networks `edge` bridge, `app` internal, `cell` internal 198.18.0.0/24), Traefik static + dynamic config (web router rule ``PathPrefix(`/`) && !PathPrefix(`/internal`)``, api router ``PathPrefix(`/api`) || PathPrefix(`/public`)``), placeholder web page, api health, tester image (base + curl jq), Makefile targets `build` (base image first, then `compose build`), `up` (init-env, build, `compose up -d`, wait), `down`, `reset` (`down -v` + `up`), `test` (`down -v`, `up`, `compose --profile test run --rm tester`), `logs`, `ps`.
- [ ] **Step 4: Run `make test`** — Expected: `00-stack.sh` all PASS on rootless Podman; `docker compose ps` shows only `proxy` with published ports.
- [ ] **Step 5: Commit** (`git add` the files above; message "Add stack skeleton, env generation and proxy").

### Task 2: Database, ids, roles, auth (passwords, JWT, API keys, principal)

**Files:** Create `services/api/app/{config,db,ids,roles,audit}.py`, `schema.sql`, `security/{passwords,tokens,keys,principal}.py`, `routes/auth.py`, `seed.py` (users/tenants/workspaces/memberships/keys only for now); test `tests/controls/01-auth.sh`.

**Interfaces:**
- `ids.new_id(prefix: str) -> str` → `f"{prefix}_{12 hex}"`; `ids.seeded_id(prefix: str, name: str) -> str` → `prefix_` + first 12 hex of HMAC-SHA256(SEED_SECRET, name) (stable per instance, survives lab reset).
- `roles.ROLE_CAPS: dict[str, frozenset[str]]` — Viewer `pipelines.read runs.read connections.read`; Builder adds `pipelines.write runs.write schedules.write webhooks.write canvas.use audit.read keys.own`; Admin adds `connections.write jobs.write pools.manage`; Owner adds `members.manage`.
- `db.connect() -> sqlite3.Connection` (row_factory Row, WAL, `busy_timeout=5000`, foreign keys on); `db.init(conn)` executes `schema.sql`; `db.reset(conn)` drops all tables then `init`.
- Tables: `tenants(id, slug, name)`, `users(id, tenant_id, email UNIQUE, name, password_hash, is_service, active)`, `workspaces(id, tenant_id, slug, name, UNIQUE(tenant_id, slug))`, `memberships(user_id, workspace_id, role, PRIMARY KEY(user_id, workspace_id))`, `api_keys(id, tenant_id, user_id, name, prefix, key_hash, grants_json, created_at, last_used_at, revoked_at)`, `audit(id, tenant_id, workspace_id, actor, action, target, detail_json, at)`; later tasks add their tables to the same file.
- `passwords.hash_password(pw: str) -> str` (scrypt, `scrypt$<salt hex>$<hash hex>`), `verify_password(pw, stored) -> bool`.
- `tokens.issue(user_id: str, tenant_id: str) -> str` (HS256, `exp` 8 h), `tokens.decode(token) -> dict` (raises on invalid/expired).
- `keys.mint() -> tuple[str, str, str]` → `(plaintext "pk_<8hex>_<32hex>", prefix "pk_<8hex>", sha256 hex)`; `keys.parse(plaintext) -> tuple[prefix, hash] | None`.
- `principal.Principal` dataclass: `user_id, tenant_id, email, name, kind: Literal["session","key"], key_id: str|None, caps: dict[str, frozenset[str]]` (workspace id → caps). Session caps come from current memberships via `ROLE_CAPS`; key caps come from `grants_json` (`[{"workspace": "<ws id>", "caps": [...]}]`) — taken as stored.
- `principal.current(request) -> Principal` FastAPI dependency: `Authorization: Bearer <jwt|pk_…>` or cookie `pipelyn_session`; 401 `{"detail": "authentication required"}` on missing/invalid/revoked; key use updates `last_used_at`.
- `principal.workspace_access(p: Principal, slug: str, cap: str) -> sqlite3.Row` (the workspace row): unknown slug in p's tenant → 404 `workspace not found`; no caps for it → 403 `not a member of this workspace`; cap missing → 403 `missing capability <cap>`.
- `audit.record(conn, *, tenant_id, workspace_id, actor, action, target, detail: dict | None = None) -> None`.
- Routes: `POST /api/v1/auth/login {email,password}` → 200 `{token, user:{id,email,name}}` + HttpOnly cookie; 401 `invalid credentials` (same message for unknown email). `POST /api/v1/auth/logout` clears cookie. `GET /api/v1/me` → `{user, tenant:{slug,name}, auth: "session"|"key", workspaces:[{slug,name,role}]}` (roles from memberships, for both kinds).
- Seed (this task's part): tenants `hoppa` "Brouwerij Hoppa", `kade` "Kade Logistiek"; workspaces hoppa/`marketing`,`finance`,`hr`, kade/`ops`; users `mila@hoppa.ctf` (Mila de Vries, MILA_PASSWORD, Builder marketing), `ravi@hoppa.ctf` (Ravi Ramdin, STAFF_PASSWORD, Builder hr), `jasper@hoppa.ctf` (Jasper Kuipers, STAFF_PASSWORD, Owner of all three), `ops-bootstrap@hoppa.ctf` (service, Admin of all three), `noor@kade.ctf` (Noor Bakker, STAFF_PASSWORD, Owner ops); keys: Mila "finance-reporting" = MILA_OLD_KEY with grants finance `pipelines.read runs.read`, created 2026-09-02; ops-bootstrap "bootstrap" = ADMIN_API_KEY with Admin caps on all three; audit: `member.removed` Mila from finance on 2026-11-14 by jasper. All seeded ids via `seeded_id`.

- [ ] **Step 1: Write `tests/controls/01-auth.sh`** — wrong password → 401; unknown email → 401 with identical body; mila login → 200 with `.token`; `/api/v1/me` no auth → 401; garbage bearer → 401; mila `/me` → `.workspaces | map(.slug) == ["marketing"]` and role `Builder`; `MILA_OLD_KEY` on `/me` → 200 `.auth == "key"`; tampered key (last char changed) → 401.
- [ ] **Step 2: Run `make test`** — Expected: 01-auth FAIL.
- [ ] **Step 3: Implement** the modules above; api startup runs `db.init` + `seed.seed_if_empty(conn, settings)`.
- [ ] **Step 4: Run `make test`** — Expected: 00 and 01 PASS.
- [ ] **Step 5: Commit** "Add auth, keys, principal and seed users".

### Task 3: Workspaces, connections, pipelines, schedules, runs

**Files:** Create `routes/{workspaces,connections,pipelines,schedules,runs}.py`; extend `schema.sql`, `seed.py`; test `tests/controls/02-workspaces.sh`, `03-connections.sh`, `04-pipelines.sh`.

**Interfaces:**
- Tables: `connections(id, tenant_id, workspace_id, name, type CHECK IN ('sftp','rest','delta'), config_json, secret, shared_with_json, created_at)`, `pipelines(id, workspace_id, name, description, steps_json, created_by, created_at)`, `schedules(id, pipeline_id, cron, status CHECK IN ('active','paused'), notes, last_run_at, created_at)`, `runs(id, pipeline_id, workspace_id, schedule_id, trigger, status, started_at, finished_at, result_json)`.
- Connection JSON (never the secret): `{id, name, type, workspace, shared_with:[slugs], config, has_secret: bool, created_at}`. Config keys: sftp `{host, port, username, basePath}`; rest `{baseUrl, auth: "header"|"bearer", headerName?}`; delta `{root}`.
- `GET /api/v1/workspaces` → member workspaces `[{slug,name,role}]`; `GET /api/v1/workspaces/{ws}/members` (`pipelines.read`).
- `GET /api/v1/workspaces/{ws}/connections` (`connections.read`) → own + shared-with-ws; `POST` (`connections.write`) `{name,type,config,secret,shared_with}` → 201; `GET/PATCH/DELETE …/connections/{id}` (read own or shared; write own only).
- `GET/POST /api/v1/workspaces/{ws}/pipelines` (`pipelines.read` / `pipelines.write`), `GET/PATCH/DELETE …/pipelines/{pid}` — pipeline loaded with `WHERE id=? AND workspace_id=?` (else 404). Steps: list of `{type: "source"|"sql"|"sink", …}`.
- Schedules under `…/pipelines/{pid}/schedules`: `GET`, `POST {cron, notes?}` → 201, `POST /{sid}/pause`, `POST /{sid}/resume`, `DELETE /{sid}` (`schedules.write`; pipeline checked via path; schedule loaded by id), `POST /{sid}/run` (`runs.write`; schedule loaded with `WHERE id=? AND pipeline_id=?`, else 404). Pause/resume return the full schedule `{id, pipeline_id, cron, status, notes, last_run_at}`. All writes audited (`schedule.paused`, …).
- Runs: `GET …/pipelines/{pid}/runs` (`runs.read`), `GET /api/v1/workspaces/{ws}/runs/{rid}`; run-now creates `{trigger:"manual", status:"succeeded", result:{rows:N}}` synchronously (engine comes in phase 2).
- Seed: connections `hr-sftp` (hr; shared marketing; sftp `sftp:22` user `hr` basePath `/upload`; secret HR_SFTP_PASSWORD), `crm-prod` (finance; shared marketing, hr; rest `http://crm:8080`, header `X-Api-Key`; secret CRM_PROD_KEY), `crm-sandbox` (marketing; rest `http://crm:8080/sandbox`, bearer; secret CRM_SANDBOX_TOKEN), `lake` (marketing; delta root `/lake`); pipelines `campaign-weekly` (marketing, by mila), `quarterly-close` (finance, 6 runs, last result `{rows: 12, summary: FLAG_02}`), `payroll` (hr) with schedule `0 2 * * *` id `seeded_id("sch","payroll")`, notes `"Do not pause during month close. ref " + FLAG_04`, 14 nightly runs; `fleet-sync` (kade/ops).

- [ ] **Step 1: Write tests** — 02: mila → finance pipelines 403, hr 403, `ops` 404, `nope` 404, marketing 200 contains `campaign-weekly`; noor → `marketing` 404. 03: mila lists marketing connections → contains `hr-sftp`, `crm-prod`; `check_absent` for HR_SFTP_PASSWORD, CRM_PROD_KEY, CRM_SANDBOX_TOKEN and no `.secret` key; mila POST connection → 403; jasper POST connection with secret `s3cr3t-test` → 201 and response/list lack it. 04: mila creates pipeline in marketing → 201, in hr → 403; PATCH HR pipeline via `hr` path → 403, via `marketing` path → 404; schedule create/pause/resume on own pipeline → `paused`/`active`; pause via HR pipeline path → 403; run-now with own pipeline + payroll schedule id → 404; jasper run-now payroll → 200 and a new run appears.
- [ ] **Step 2: Run `make test`** — Expected: new files FAIL.
- [ ] **Step 3: Implement** routes, tables, seed.
- [ ] **Step 4: Run `make test`** — Expected: 00–04 PASS.
- [ ] **Step 5: Commit** "Add workspaces, connections, pipelines, schedules and runs".

### Task 4: Keys, webhooks, audit, status, CI, lab

**Files:** Create `routes/{keys,webhooks,audit,status,ci,lab}.py`; extend schema/seed; test `tests/controls/05-keys.sh`, `06-misc.sh`.

**Interfaces:**
- `GET /api/v1/keys` → own keys `[{id,name,prefix,grants:[{workspace:slug,caps}],created_at,last_used_at,revoked}]`; `POST /api/v1/keys {name, workspace, caps}` → 201 `{…, key: plaintext}` (only time shown); allowed only if the caller (session principal) currently has every requested cap in that workspace, else 403; `DELETE /api/v1/keys/{id}` (own) → 204, key unusable afterwards.
- Webhooks table `webhooks(id, workspace_id, name, url, events_json, created_at)`; `GET/POST/DELETE /api/v1/workspaces/{ws}/webhooks[/{id}]` (`webhooks.write` for writes). Test button comes in phase 3.
- `GET /api/v1/workspaces/{ws}/audit?limit=` (`audit.read`) → newest first `[{at, actor, action, target, detail}]`.
- `GET /api/v1/status` (no auth) → `{tenant:"Brouwerij Hoppa", components:[…], schedules:[{id, pipeline, workspace, cron, status, last_run}]}` for tenant hoppa.
- CI: table `ci_runs(id, workflow, event CHECK IN ('push','schedule'), ref, status, started_at, duration_s, log)`; `GET /api/v1/ci/runs?event=` (any session/key of the tenant) → list without log; `GET /api/v1/ci/runs/{id}` with log. Seed: workflow `image-scan`, 10 push runs (green), 21 nightly schedule runs (red, last 3 weeks) whose log ends in `FATAL failed to prepare cache: mkdir /usr/share/pipescan: permission denied`, the green runs before that.
- `GET /api/v1/lab` → `{now, user:{email,name}}`; `POST /api/v1/lab/reset` (any authenticated user) → `db.reset` + seed → 200 `{reset: true}`.

- [ ] **Step 1: Write tests** — 05: mila creates key marketing `pipelines.read` → plaintext once, list shows prefix only (`check_absent` plaintext); new key works on `/me`; key for finance → 403; key with `connections.write` → 403; revoke → 401 on use. 06: mila webhook create in marketing → 201, in hr → 403; mila audit marketing → 200 contains `pipeline.created`; audit hr → 403; audit detail never contains the seeded secrets; `/api/v1/status` unauthenticated → 200 and a schedule id starting `sch_`; CI list has `schedule`+`failed` and `push`+`succeeded`; schedule run log contains `/usr/share/pipescan`; lab reset → token from before reset still works and the pipeline mila created is gone.
- [ ] **Step 2: Run `make test`** — Expected: 05, 06 FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `make test`** — Expected: 00–06 PASS.
- [ ] **Step 5: Commit** "Add keys, webhooks, audit, status, CI and lab".

### Task 5: Web GUI

**Files:** Create `services/web/{Dockerfile,server.py}`, `static/index.html`, `static/css/app.css`, `static/js/{api,router,app,ui}.js`, `static/js/pages/{login,pipelines,pipeline,connections,keys,webhooks,audit,ci,status}.js`; extend `00-stack.sh`.

**Interfaces:**
- Consumes: every route from Tasks 2–4. `api.js` exports `api(method, path, body?) -> Promise<{status, data}>` (cookie auth, `credentials: "same-origin"`).
- `server.py`: stdlib static server on 8080; unknown non-file paths → `index.html`; files cached `no-cache`.
- Routes (history API): `/login`, `/w/:ws/pipelines`, `/w/:ws/pipelines/:id`, `/w/:ws/connections`, `/w/:ws/webhooks`, `/w/:ws/audit`, `/keys`, `/ci`, `/status`. Workspace switcher in the top bar; Lab panel fixed at the bottom (clock from `/api/v1/lab`, current user, "Reset my session" → `POST /api/v1/lab/reset` + reload). Paused schedules show a "Paused" badge. Connection pages show "••••••• (write-only)" for secrets.
- Look: use the frontend-design skill; restrained product UI, English copy.

- [ ] **Step 1: Extend `00-stack.sh`** — `GET /w/marketing/pipelines` → 200 HTML (SPA fallback); `GET /js/app.js` → 200 `application/javascript`.
- [ ] **Step 2: Run `make test`** — Expected: new checks FAIL.
- [ ] **Step 3: Implement** the GUI.
- [ ] **Step 4: Run `make test`** — Expected: all PASS; manual check in a browser at `http://127.0.0.1:8080`: log in as Mila, open each page, pause/resume own schedule, create a key, see audit entries, reset.
- [ ] **Step 5: Commit** "Add Pipelyn web GUI".

### Task 6: README and player notes

**Files:** Create `README.md`; finish `player/templates/notes-mila.md`.

- [ ] **Step 1:** README: story, rules (local only, no attacking anything but the stack, flags `PIPE{…}`), requirements (Docker or Podman, make), `make up/down/reset/test`, ports table, where Mila's notes are (`player/generated/notes-mila.md`), Podman notes. Notes template: Mila's email + password, old Finance key with date, Welcome flag, hostnames table.
- [ ] **Step 2: Run `make test`** — Expected: all PASS from a clean `down -v`, total time from `make up` to healthy under 2 minutes (print elapsed in `wait.sh`).
- [ ] **Step 3: Commit** "Add README and player notes".
