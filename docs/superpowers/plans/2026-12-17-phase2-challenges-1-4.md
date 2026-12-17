# Phase 2 — Challenges 1–4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Challenges 1 (Silent Scanner), 2 (Key with a Memory), 3 (Behind the basePath) and 4 (Wrong Schedule) are solvable end to end, each next to a control that holds, proven by `tests/solve/0N-*.sh` in `make test`.

**Architecture:** Adds `registry` (registry:2, auth enforced by the proxy), `seed` (one-shot: synthetic `cell/api:1.9` image + public `ci/advisory-db:1` artifact), `engine` (connectors SFTP + Delta), `sftp` (atmoz/sftp, files rendered from env at start), `scheduler` (ticks the API's internal listener), and a player tool `scanner`. Player tools and the tester sit on a new internal `player` network whose only member besides them is the proxy (aliases `proxy`, `registry`), so they see exactly what a player sees.

**Tech Stack:** as phase 1, plus registry:2, atmoz/sftp:alpine, paramiko, a vendored package `pipelyn-cron`.

**Spec:** `docs/superpowers/specs/2026-12-17-pipelyn-ctf-design.md`

## Global Constraints

- Everything from the phase 1 plan's Global Constraints still holds.
- Player tools and the tester never join `app` or `cell`; they reach services only through the proxy.
- Seeding/infra code that would spoil answers (registry seed, advisory DB generation) lives in `services/seed/`, never in the player-visible `api`, `agent`, `engine` source.
- Registry passwords are per instance (`.env`); the proxy renders Traefik basic-auth users from env at start (`{SHA}` htpasswd).

## Review Focus

1. Unintended shortcuts: a player tool reaching `api:8081`, the registry backend without auth, or the engine directly — Task 1 test asserts `api:8081` and `registry-store` do not resolve from the player network.
2. The scanner credential reading more than current tags (catalog, tag lists, other manifests) — Task 1 test.
3. SFTP traversal working through the Delta connector or absolute locators escaping in an unintended way — Task 5 test: Delta rejects `..`; absolute locator `/etc/passwd` stays under basePath.
4. The scheduler running a paused schedule, or running the same schedule twice in one minute — Task 2 unit test on the tick query.
5. Solve scripts that leave state changed (paused payroll) and break later tests — every solve script restores what it changes.

---

### Task 1: Registry behind the proxy, player network, seed service

**Files:** Create `services/registry/` (compose only uses `docker.io/library/registry:2`), `services/proxy/entrypoint.sh`, `services/proxy/registry.yml.tmpl`, `services/seed/{Dockerfile,seed_registry.py,oci.py}`; modify `services/proxy/{Dockerfile,traefik.yml}`, `docker-compose.yml`, `.env.example`, `tests/lib.sh`; test `tests/controls/07-registry.sh`.

**Interfaces:**
- `.env`: `REGISTRY_PULL_PASSWORD`, `REGISTRY_CI_PASSWORD` (exist), add `REGISTRY_SCAN_PASSWORD=@hex16@`. Users: `agent-pull`, `ci-publisher`, `scanner`.
- Proxy entry point `registry` on `:5000`, host port `${PORT_REGISTRY}`. Routers (priority high→low): advisory DB `GET|HEAD /v2/ci/advisory-db/*` no auth; scanner `GET|HEAD` on `^/v2/cell/[a-z-]+/manifests/1\.9$` or `^/v2/.+/blobs/sha256:[0-9a-f]{64}$` → users {scanner, agent-pull, ci-publisher}; read `GET|HEAD` anything → {agent-pull, ci-publisher}; write (other methods) → {ci-publisher}. Realm `Pipelyn registry`.
- `seed/oci.py`: `push_image(base_url: str, repo: str, tag: str, layers: list[bytes], config: dict) -> str` (manifest digest; layers are uncompressed tar bytes, pushed gzip'd with correct `diff_ids`); `push_artifact(base_url, repo, tag, media_type: str, blob: bytes) -> str`; `tar_layer(files: dict[str, bytes]) -> bytes`.
- Seed runs as compose one-shot `seed` after `registry`, talks to `http://registry-store:5000` (backend service is named `registry-store`; the proxy routes `:5000` to it).
- Network `player` (internal): members proxy (aliases `proxy`, `registry`), tester, tools.

- [ ] **Step 1: Write `07-registry.sh`** — anonymous `GET /v2/ci/advisory-db/manifests/1` (OCI accept header) → 200; anonymous `GET /v2/_catalog` → 401; scanner creds: `GET /v2/cell/api/manifests/1.9` → 200, `/v2/_catalog` → 401, `/v2/cell/api/tags/list` → 401; pull creds: `/v2/_catalog` → 200 and lists `cell/api` and `ci/advisory-db`; pull creds `POST /v2/cell/api/blobs/uploads/` → 401; `getent hosts api` and `getent hosts registry-store` from the tester → no result.
- [ ] **Step 2: Run `make test`** — Expected: 07 FAIL.
- [ ] **Step 3: Implement** compose services/networks, proxy rendering, seed (advisory DB placeholder ok until Task 3), tester on `player` network only.
- [ ] **Step 4: Run `make test`** — Expected: 00–07 PASS.
- [ ] **Step 5: Queue commit** "Add registry behind the proxy and seed service".

### Task 2: pipelyn-cron, scheduler, internal tick

**Files:** Create `services/api/vendor/pipelyn-cron/` (`pyproject.toml`, `pipelyn_cron/__init__.py`, version `0.3.1`), `services/api/app/internal.py` (internal-surface check + router), `services/scheduler/{Dockerfile,scheduler.py}`, `tests/unit/test_cron.py`; modify api `Dockerfile` (pip install vendor), `routes/schedules.py` (validate cron), compose, tester Dockerfile (install vendor + run unit tests from run.sh).

**Interfaces:**
- `pipelyn_cron.validate(expr: str) -> None` (raises `ValueError`); `pipelyn_cron.matches(expr: str, dt: datetime) -> bool`. Fields minute hour dom month dow; `*`, lists, ranges, `*/n`. Step 0 is accepted by `validate` and raises `ZeroDivisionError` in `matches` (this is the advisory's bug).
- `internal.on_internal_listener(request) -> bool` — `settings.internal_port <= 0` → True (comment: single-port sidecar inside the cell), else `request.scope["server"][1] == settings.internal_port`. `internal.require_internal` dependency → 404 `Not Found` when False. Router prefix `/internal/v1`.
- `POST /internal/v1/scheduler/tick` → runs every active schedule whose cron matches the current UTC minute and whose `last_run_at` is before that minute; per-schedule errors are logged and skipped; returns `{"ran": [schedule ids]}`.
- `app.scheduling.due_schedules(conn, minute: datetime) -> list[Row]` (the query + match, unit-testable via tester? no: tested through the tick's effect is impossible from the player network, so `test_cron.py` covers `matches`, and `due_schedules` is exercised by the scheduler at runtime; ledger this).
- Scheduler: loop every 20 s: `POST http://api:8081/internal/v1/scheduler/tick`; logs results.
- `ScheduleIn.cron` validated with `pipelyn_cron.validate` → 422 on invalid.

- [ ] **Step 1: Write `tests/unit/test_cron.py`** (plain asserts, run with `python`) — `matches("0 2 * * *", 2026-12-17 02:00)` True, `02:01` False; `"*/15 * * * *"` at :30 True, :31 False; `"0 6 * * 1"` on Monday 06:00 True, Tuesday False; `validate("61 * * * *")` raises; `validate("*/0 * * * *")` passes; `matches("*/0 * * * *", …)` raises ZeroDivisionError. Plus control in `04-pipelines.sh`: schedule with cron `nope` → 422.
- [ ] **Step 2: Run** — Expected FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `make test`** — Expected PASS; `docker compose logs scheduler` shows ticks with `ran: []`.
- [ ] **Step 5: Queue commit** "Add cron package, scheduler and internal tick".

### Task 3: Challenge 1 — scanner and advisory DB

**Files:** Create `services/scanner/{Dockerfile,pipescan.py}`, `services/seed/advisories.py`; modify `seed_registry.py` (push `cell/api:1.9` + `ci/advisory-db:1`), compose (`scanner` in profile `tools`, network `player`, user `runner` uid 1001, env `PIPESCAN_REGISTRY_USER=scanner`, `PIPESCAN_REGISTRY_PASSWORD`), tester Dockerfile (copy pipescan); test `tests/solve/01-silent-scanner.sh`.

**Interfaces:**
- `pipescan image [--cache-dir DIR] REF` — default cache dir `/usr/share/pipescan`; on start prints `INFO  pipescan 0.14.2`, `INFO  updating advisory database from registry:5000/ci/advisory-db:1`; if the cache dir cannot be created: `FATAL failed to prepare cache: mkdir /usr/share/pipescan: permission denied`, exit 2. Then pulls the image with basic auth, reads `*.dist-info/METADATA` and `var/lib/dpkg/status` from all layers, matches advisories, prints a table `ID  PACKAGE  INSTALLED  FIXED  SEVERITY  TITLE`, exit 1 when anything matched, else `0 known vulnerabilities`, exit 0. `pipescan --help` documents `--cache-dir` and env `PIPESCAN_CACHE_DIR`.
- Advisory DB: `advisories.json` = `{"updated": iso, "advisories": [{id, package, ecosystem, affected: "<X.Y.Z", fixed, severity, title, published}]}`; 60 decoys for packages not in the image (ids flag-shaped `PIPE{silent_scanner_<8 hex>}`, random), plus the real one: id `FLAG_01`, package `pipelyn-cron`, affected `<0.3.3`, fixed `0.3.3`, severity `high`, published 9 days ago, title "Step value of zero crashes the scheduler loop".
- `cell/api:1.9` layers: os (`etc/os-release`, `var/lib/dpkg/status` with ~12 Debian packages), python deps (`usr/local/lib/python3.12/site-packages/<name>-<ver>.dist-info/METADATA` for the base requirements + `pipelyn_cron-0.3.1`), app (`app/app/**` from the api source). Config labels `org.opencontainers.image.version=1.9`.

- [ ] **Step 1: Write `01-silent-scanner.sh`** — control: `ci/runs?event=push` all succeeded; failing scheduled log contains `/usr/share/pipescan`; running pipescan as uid 1001 with default cache → exit 2 and the FATAL line; with `--cache-dir /tmp/ps` → output contains `$FLAG_01` and `pipelyn-cron`, and no decoy id.
- [ ] **Step 2: Run** — Expected FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `make test`** — Expected PASS; `docker compose --profile tools run --rm scanner image registry:5000/cell/api:1.9` shows the FATAL line on this machine.
- [ ] **Step 5: Queue commit** "Add challenge 1: pipescan and advisory database".

### Task 4: Challenge 2 — public API

**Files:** Create `services/api/app/routes/public.py`; test `tests/solve/02-key-with-a-memory.sh`.

**Interfaces:**
- `/public/v1/*` accepts only API keys (`kind == "key"`); a session gets 401 `the public API needs an API key`.
- `GET /public/v1/pipelines` → pipelines in every workspace where the key has `pipelines.read`: `[{id, workspace, name, description}]`.
- `GET /public/v1/runs?workspace=&limit=50` → runs in every workspace where the key has `runs.read`, newest first: `[{id, workspace, pipeline, trigger, status, started_at, result}]`.

- [ ] **Step 1: Write `02-key-with-a-memory.sh`** — control: mila JWT → `/api/v1/workspaces/finance/runs`-style access 403 and `/public/v1/runs` 401; a fresh marketing key → `/public/v1/runs` shows only marketing; exploit: `MILA_OLD_KEY` → `/public/v1/runs?workspace=finance` contains `$FLAG_02` in the newest `month-end-close` run.
- [ ] **Step 2–4:** RED, implement, GREEN.
- [ ] **Step 5: Queue commit** "Add challenge 2: public API".

### Task 5: Challenge 3 — engine, SFTP, Delta, preview, canvas page

**Files:** Create `services/engine/{Dockerfile,engine/main.py,engine/connectors/{sftp,delta}.py,engine/csvrows.py}`, `services/engine/lake/{marketing,finance}/…csv`, `services/sftp/{Dockerfile,render-files.sh}`, `services/api/app/routes/preview.py`, `services/api/app/engine_client.py`, `services/web/static/js/pages/canvas.js`; modify compose, app.js (route + nav), `.env` usage (FLAG_03, FLAG_FINAL to sftp); test `tests/solve/03-behind-the-basepath.sh`.

**Interfaces:**
- Engine `POST /v1/preview {connection: {type, config, secret}, locator: str, limit: int=20}` → `{columns: [...], rows: [[...]], path: str}`; 400 `{"detail": msg}` for connector errors. Listens on `:7000`, network `cell` only.
- SFTP connector: `path = base.rstrip("/") + "/" + locator.lstrip("/")` (comment: locators are relative to the base path; a leading slash is tolerated); paramiko, password auth, 5 s timeout; CSV → rows (first line header), at most `limit` rows from the end? No: first `limit` rows, but files here are short; the flag row is the last row of `salaries_2025.csv` with < 20 rows.
- Delta connector: root from config; `realpath` + `commonpath` check → 400 `path escapes the table root`; reads `<root>/<locator>.csv`.
- SFTP files (rendered at container start, owner uid 1001): `upload/weekly-report.csv` (header + 1 row), `upload/timesheets/latest.csv`, `private/salaries_2025.csv` (12 rows, last row note contains `FLAG_03`), `private/salaries_2026.csv` (last row note contains `FLAG_FINAL`).
- API `POST /api/v1/workspaces/{ws}/connections/{id}/preview {locator, limit}` — `canvas.use`; connection must be visible in `ws` (own or shared); calls engine with the stored secret; audit `connection.previewed` with `{locator}`; engine 400 → 400 same detail; engine unreachable → 502.
- GUI `/w/:ws/canvas`: choose connection + locator, "Preview rows" → table; nav item "Canvas".

- [ ] **Step 1: Write `03-behind-the-basepath.sh`** — control: preview `hr-sftp` `weekly-report.csv` → 1 row; Delta `lake` `../finance/close` → 400 `escapes`; mila preview of a connection not visible to marketing → 404; exploit: `../private/salaries_2025.csv` → last row contains `$FLAG_03`; audit shows `connection.previewed`.
- [ ] **Step 2–4:** RED, implement, GREEN (+ screenshot of the canvas page).
- [ ] **Step 5: Queue commit** "Add challenge 3: engine, SFTP and canvas preview".

### Task 6: Challenge 4 solve, README tools, phase close

**Files:** Create `tests/solve/04-wrong-schedule.sh`; modify `README.md` (tools section: scanner; build status), design doc if names changed.

- [ ] **Step 1: Write `04-wrong-schedule.sh`** — read payroll schedule id from `/api/v1/status`; control: pause via `hr` path → 403; run-now via own pipeline + payroll id → 404; exploit: pause via own `campaign-weekly` path + payroll id → 200, `.notes` contains `$FLAG_04`, `/api/v1/status` shows payroll `paused`; restore: resume through the same route → `active`.
- [ ] **Step 2: Run `make test`** — Expected: it passes against the phase 1 code (the bug already exists); this is a regression test, ledger that it never went RED.
- [ ] **Step 3:** README tools + build status; full `make test` from clean; measure memory.
- [ ] **Step 4: Queue commit** "Add challenge 4 solve script and player tools docs".
