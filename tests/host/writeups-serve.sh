#!/bin/sh
# Host-side checks for writeups/serve.py: the writeup site shows the lab's own
# name and ports (LAB_HOST, PORT_OFFSET), so a hosted team can paste its commands.
cd "$(dirname "$0")/../.." || exit 1
python3 - <<'PY'
import gzip, importlib.util, sys, tempfile
from pathlib import Path

print("== host/writeups-serve.sh")
fails = 0


def check(desc, ok):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'}  {desc}")
    fails += not ok


spec = importlib.util.spec_from_file_location("serve", "writeups/serve.py")
serve = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(serve)
except FileNotFoundError:
    check("writeups/serve.py exists", False)
    sys.exit(1)

tmp = Path(tempfile.mkdtemp())
site = tmp / "site"
(site / "search").mkdir(parents=True)
(site / "09.html").write_text('<code>PIPELYN=http://pipelyn.localhost:8080\nREGISTRY=http://pipelyn.localhost:5000\n'
                              'sftp://hr@pipelyn.localhost:2222 at pipelyn.localhost, not scoreboard.localhost:8100</code>')
(site / "search" / "search_index.json").write_text('{"text": "open http://pipelyn.localhost:8443/relay"}')
(site / "sitemap.xml.gz").write_bytes(gzip.compress(b"pipelyn.localhost:8080"))

hosted = {"LAB_HOST": "pipelyn.lab", "PORT_WEB": "8180", "PORT_REGISTRY": "5100", "PORT_SFTP": "2322",
          "PORT_RELAY": "8543"}
served = serve.prepare(site, tmp / "out", hosted)
page = (served / "09.html").read_text()
check("pages name the lab's host and ports",
      "http://pipelyn.lab:8180" in page and "http://pipelyn.lab:5100" in page and "sftp://hr@pipelyn.lab:2322" in page)
check("and the lab's bare name", "at pipelyn.lab," in page)
check("other addresses stay", "scoreboard.localhost:8100" in page and "pipelyn.localhost" not in page)
check("search finds the lab's addresses too",
      "http://pipelyn.lab:8543/relay" in (served / "search" / "search_index.json").read_text())
check("other files are copied as they are",
      gzip.decompress((served / "sitemap.xml.gz").read_bytes()) == b"pipelyn.localhost:8080")
check("the built site itself is untouched", "pipelyn.localhost:8080" in (site / "09.html").read_text())

check("a lab with the default name and ports serves the built site", serve.prepare(site, tmp / "out2", {}) == site)
odd = serve.prepare(site, tmp / "out3", {"LAB_HOST": 'x"><script>alert(1)</script>', "PORT_WEB": "80;rm"})
check("an odd LAB_HOST or port is ignored", odd == site)

# In a class the pages would give every answer away: closed, until someone opens them.
check("a lab of your own has its writeups open", serve.is_open({}) and serve.is_open({"BIND_ADDR": "127.0.0.1"}))
check("a lab that plays for a class has them closed", not serve.is_open({"CLASS_TEAM": "team-01"}))
check("so has a lab that is hosted for others", not serve.is_open({"BIND_ADDR": "10.8.3.1"}))
check("WRITEUPS_SITE=open opens them", serve.is_open({"CLASS_TEAM": "team-01", "BIND_ADDR": "10.8.3.1", "WRITEUPS_SITE": "open"}))
check("and WRITEUPS_SITE=closed closes them", not serve.is_open({"WRITEUPS_SITE": "closed"}))
check("the closed page says how to open them, and holds no writeup",
      "make writeups-open" in serve.CLOSED and "PIPELYN=" not in serve.CLOSED)

print("  -- host writeups-serve checks passed" if not fails else "")
sys.exit(1 if fails else 0)
PY
