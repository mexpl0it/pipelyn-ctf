# 1 Silent Scanner

<!-- flag: FLAG_01 -->

## Stuck?

These are the challenge's hints from CTFd, smallest first. Open one, try again, and only then open the next: everything after this section gives the solution away.

??? tip "Hint 1 (10 points in CTFd)"
    In Pipelyn open **CI** and pick **Scheduled**. The nightly rescan of the published images fails every night; open one of those runs and read its scan step.

??? tip "Hint 2 (25 points in CTFd)"
    The nightly job runs the scanner without `--cache-dir`, so it tries to create `/usr/share/pipescan`, which the non-root runner may not (`prepare_cache` in `services/scanner/pipescan.py`). The push pipeline passes a cache directory and works.

??? tip "Hint 3 (50 points in CTFd)"
    Scan the image the way the push pipeline does, with a cache directory it can write. Run `docker compose run --rm scanner image --cache-dir /tmp/pipescan registry:5000/cell/api:1.9`; the advisory id it reports is the flag.

<dl class="finding">
<dt>Finding</dt><dd>F1</dd>
<dt>Severity</dt><dd><span class="sev sev-medium">Medium</span>A vulnerable image stays in production without anyone knowing</dd>
<dt>Weakness</dt><dd><a href="https://cwe.mitre.org/data/definitions/390.html">CWE-390</a> Detection of Error Condition Without Action<br><a href="https://cwe.mitre.org/data/definitions/778.html">CWE-778</a> Insufficient Logging</dd>
<dt>OWASP API</dt><dd><a href="https://owasp.org/API-Security/editions/2023/en/0xa8-security-misconfiguration/">API8:2023</a> Security Misconfiguration</dd>
<dt>Challenge</dt><dd>1, CI/CD, 100 points</dd>
</dl>

## Summary

The nightly rescan of the published images has failed every night for three weeks, and nobody was
told. Run with a cache directory it can write, the scanner finds a known vulnerability in
`cell/api:1.9`.

## Where to look

The scanner keeps its advisory database and image layers in a cache directory. The default is under
`/usr/share`, which only root can create:

<!-- source: services/scanner/pipescan.py:84-95 hl=87,92 -->
```python title="services/scanner/pipescan.py" linenums="84" hl_lines="4 9"
def prepare_cache(path: str) -> Path:
    cache = Path(path)
    try:
        cache.mkdir(parents=True, exist_ok=True)
        probe = cache / ".write-test"
        probe.write_text("ok")
        probe.unlink()
    except PermissionError:
        raise Fatal(f"failed to prepare cache: mkdir {path}: permission denied") from None
    except OSError as exc:
        raise Fatal(f"failed to prepare cache: {path}: {exc.strerror.lower()}") from None
    return cache
```

Three weeks ago the CI runner image switched to a non-root user. The push pipeline passes
`--cache-dir "$RUNNER_TEMP/pipescan"`, so it kept working; the nightly job uses the default. Its
failures notify nobody, because notifications only go out for push events. The CI history is
generated here:

<!-- source: services/api/app/seed_ci.py:33-46 hl=40,42 -->
```python title="services/api/app/seed_ci.py" linenums="33" hl_lines="8 10"
def _nightly_log(at: str, nonroot: bool) -> str:
    lines = [f"{at} [runner] {RUNNER_NONROOT if nonroot else RUNNER_ROOT}"]
    for image in IMAGES:
        lines.append(f"{at} [scan] $ pipescan image registry:5000/{image}")
        lines.append(f"{at} INFO  pipescan 0.14.2")
        lines.append(f"{at} INFO  updating advisory database from registry:5000/ci/advisory-db:1")
        if nonroot:
            lines.append(f"{at} FATAL failed to prepare cache: mkdir /usr/share/pipescan: permission denied")
            lines.append(f"{at} Error: step 'scan {image}' exited with code 1")
            lines.append(f"{at} [notify] skipped (notifications are only sent for push events)")
            break
        lines.append(f"{at} INFO  scanned {180 + len(image)} packages in {image}")
        lines.append(f"{at} INFO  0 known vulnerabilities")
    return "\n".join(lines)
```

## Normal behaviour

### Sign in as Mila

Take Mila's password from her notes ([Welcome](00-welcome.md)) and trade it for a session token.
The next commands send that token along:

```bash
PIPELYN=http://pipelyn.localhost:8080
MILA_PASSWORD=$(sed -n 's/^- Password: //p' player/generated/notes-mila.md)
MILA=$(curl -s "$PIPELYN/api/v1/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\": \"mila@hoppa.ctf\", \"password\": \"$MILA_PASSWORD\"}" | jq -r .token)
echo "token: ${MILA:0:16}..."
```

```text
token: eyJhbGciOiJIUzI1...
```

If it says `null`, the password did not arrive: run the commands in the lab's folder.

### Look at the push scans

The CI scans every image that is pushed. Those scans are green, so nobody had a reason to look:

```bash
curl -s "$PIPELYN/api/v1/ci/runs?event=push" -H "Authorization: Bearer $MILA" \
  | jq -r 'sort_by(.started_at) | .[-3:][] | "\(.started_at[:10])  \(.workflow)  \(.status)"'
```

```text
2026-11-24  build-scan-publish  succeeded
2026-11-28  build-scan-publish  succeeded
2026-12-06  build-scan-publish  succeeded
```

### Look at the nightly rescans

The same images are scanned again every night. Those runs tell a different story:

```bash
curl -s "$PIPELYN/api/v1/ci/runs?event=schedule" -H "Authorization: Bearer $MILA" \
  | jq -r 'group_by(.status)[] | "\(.[0].status): \(length) runs, last on \(max_by(.started_at).started_at[:10])"'
```

```text
failed: 21 runs, last on 2026-12-17
succeeded: 14 runs, last on 2026-11-26
```

They have failed every night for three weeks.

### Read the latest nightly log

Take the newest nightly run and read its log, which says why:

```bash
RUN=$(curl -s "$PIPELYN/api/v1/ci/runs?event=schedule" -H "Authorization: Bearer $MILA" \
  | jq -r 'sort_by(.started_at) | last | .id')
curl -s "$PIPELYN/api/v1/ci/runs/$RUN" -H "Authorization: Bearer $MILA" | jq -r .log
```

```text
2026-12-17T03:00:00Z [runner] runner-images/debian-12:2026.11.26 (user: runner, uid 1001)
2026-12-17T03:00:00Z [scan] $ pipescan image registry:5000/cell/api:1.9
2026-12-17T03:00:00Z INFO  pipescan 0.14.2
2026-12-17T03:00:00Z INFO  updating advisory database from registry:5000/ci/advisory-db:1
2026-12-17T03:00:00Z FATAL failed to prepare cache: mkdir /usr/share/pipescan: permission denied
2026-12-17T03:00:00Z Error: step 'scan cell/api:1.9' exited with code 1
2026-12-17T03:00:00Z [notify] skipped (notifications are only sent for push events)
```

The scanner could not make its cache directory, so it stopped before it scanned anything.

## Exploit

### Run the scan like the nightly job

The lab's `scanner` tool is the CI's scanner, with the CI's scanner account, running as uid 1001 like
the runner. Run it the way the nightly job does:

```bash
docker compose run --rm scanner image registry:5000/cell/api:1.9
echo "exit code $?"
```

```text
INFO  pipescan 0.14.2
INFO  updating advisory database from registry:5000/ci/advisory-db:1
FATAL failed to prepare cache: mkdir /usr/share/pipescan: permission denied
exit code 1
```

Same failure as the nightly job.

### Give it a cache directory it can write

The push pipeline passes `--cache-dir` with a directory of its own. Do the same:

```bash
docker compose run --rm scanner image --cache-dir /tmp/pipescan registry:5000/cell/api:1.9
echo "exit code $?"
```

```text
INFO  pipescan 0.14.2
INFO  updating advisory database from registry:5000/ci/advisory-db:1
INFO  advisory database: 61 advisories
INFO  scanned 111 packages in cell/api:1.9
WARN  1 known vulnerability

ID                      PACKAGE       INSTALLED  FIXED  SEVERITY  TITLE
PIPE{silent_scanner_…}  pipelyn-cron  0.3.1      0.3.3  high      Zero step in a cron field passes validation and crashes schedule matching
exit code 4
```

The advisory was published after the last push, so only a rescan could have found it. Its id is
the flag.

## Why it works

Two assumptions failed together. The scanner assumed it runs as root, so its default cache
directory needs root. The CI assumed a failing scheduled job is noise, so it only alerts on pushes.
Either one alone would have been caught: a writable default keeps the scan working, and an alert on
the first failed night gets someone to fix it.

## Detect it

The evidence is in the CI history, not in an audit log. The useful signal is the age of the last
successful scan of each published image:

```bash
curl -s "$PIPELYN/api/v1/ci/runs?event=schedule" -H "Authorization: Bearer $MILA" \
  | jq -r '[.[] | select(.status == "succeeded")] | max_by(.started_at) | "last good nightly scan: \(.started_at)"'
```

```text
last good nightly scan: 2026-11-26T03:00:00Z
```

<!-- detect: last good nightly scan: 20 -->

Here it is three weeks old. Alert when it is more than a day old. A failing security job is a finding about the job: treat it
as one, whatever triggered it.

## Fix

Give the scanner a default that any user can write, and alert on scheduled failures:

```diff
--- a/services/scanner/pipescan.py
+++ b/services/scanner/pipescan.py
@@
-DEFAULT_CACHE = "/usr/share/pipescan"
+DEFAULT_CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "pipescan")
```

```diff
 # nightly-rescan workflow
 steps:
   - name: scan
-    run: pipescan image registry:5000/$IMAGE
+    run: pipescan image --cache-dir "$RUNNER_TEMP/pipescan" registry:5000/$IMAGE
 notify:
-  on: [push]
+  on: [push, schedule]
+  when: failure
```

A scan that cannot run should also count as a finding in its own right: a dashboard that shows
"last successful scan: 21 days ago" makes this visible without anyone reading logs.

## In real life

- Pentest finding **F1**.
- [CWE-390](https://cwe.mitre.org/data/definitions/390.html) Detection of Error Condition Without Action: the nightly job fails and nothing happens.
- [CWE-778](https://cwe.mitre.org/data/definitions/778.html) Insufficient Logging: failures of scheduled runs reach nobody.
- OWASP API Security Top 10 2023: [API8:2023 Security Misconfiguration](https://owasp.org/API-Security/editions/2023/en/0xa8-security-misconfiguration/), the closest match; the OWASP API list has no entry for CI pipelines.
- OWASP Top 10 CI/CD Security Risks: [CICD-SEC-10 Insufficient Logging and Visibility](https://owasp.org/www-project-top-10-ci-cd-security-risks/).
