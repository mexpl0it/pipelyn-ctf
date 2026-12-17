"""The scanner's advisory database: one advisory that applies to cell/api:1.9,
and decoys that do not (packages that are not installed, or version ranges the
installed version is already past). Ids are flag-shaped, so the database alone
does not tell which one counts: matching it against the image does."""
import hashlib
import hmac
import re
from datetime import datetime, timedelta

REAL = ("pypi", "pipelyn-cron", "<0.3.3", "0.3.3", "high",
        "Zero step in a cron field passes validation and crashes schedule matching")

# Packages a typical image might carry but cell/api does not.
NOT_INSTALLED = [
    ("pypi", "requests", "<2.32.0", "2.32.0", "medium", "Certificate verification skipped after a failed first request"),
    ("pypi", "flask", "<2.3.2", "2.3.2", "high", "Session cookie cached by shared proxies"),
    ("pypi", "django", "<4.2.16", "4.2.16", "high", "Denial of service in the URL validator"),
    ("pypi", "jinja2", "<3.1.4", "3.1.4", "medium", "Attribute injection through xmlattr keys"),
    ("pypi", "werkzeug", "<3.0.3", "3.0.3", "high", "Debugger PIN bypass on untrusted hosts"),
    ("pypi", "urllib3", "<2.2.2", "2.2.2", "medium", "Proxy-Authorization header kept across origins"),
    ("pypi", "aiohttp", "<3.9.4", "3.9.4", "high", "Path traversal in static routes that follow symlinks"),
    ("pypi", "pillow", "<10.3.0", "10.3.0", "high", "Buffer overflow in image path handling"),
    ("pypi", "lxml", "<4.9.1", "4.9.1", "medium", "NULL pointer dereference in the HTML cleaner"),
    ("pypi", "sqlalchemy", "<1.2.18", "1.2.18", "high", "SQL injection through order_by strings"),
    ("pypi", "celery", "<5.2.2", "5.2.2", "critical", "Command execution through crafted task results"),
    ("pypi", "redis", "<4.5.4", "4.5.4", "medium", "Responses delivered to the wrong caller after a cancelled command"),
    ("pypi", "numpy", "<1.22.0", "1.22.0", "medium", "Buffer overflow in array comparison"),
    ("pypi", "pandas", "<1.5.0", "1.5.0", "low", "Unsafe deserialisation in read_pickle documentation example"),
    ("pypi", "gunicorn", "<22.0.0", "22.0.0", "high", "HTTP request smuggling through Transfer-Encoding"),
    ("pypi", "pyopenssl", "<24.0.0", "24.0.0", "medium", "Memory corruption with custom verify callbacks"),
    ("pypi", "setuptools", "<70.0.0", "70.0.0", "high", "Code execution through package index URLs"),
    ("pypi", "markdown", "<3.4.0", "3.4.0", "low", "Unbounded recursion in nested lists"),
    ("pypi", "pygments", "<2.15.0", "2.15.0", "low", "ReDoS in the SQL lexer"),
    ("pypi", "tornado", "<6.4.1", "6.4.1", "medium", "CRLF injection in cookie values"),
    ("pypi", "twisted", "<24.7.0", "24.7.0", "medium", "Pipelined requests answered out of order"),
    ("pypi", "boto3", "<1.20.0", "1.20.0", "low", "Credentials written to debug logs"),
    ("pypi", "certifi", "<2022.12.7", "2022.12.7", "medium", "Distrusted root certificate still included"),
    ("pypi", "pipelyn-sdk", "<1.2.0", "1.2.0", "medium", "API key sent in query strings on retries"),
    ("pypi", "pipelyn-agent", "<1.4.1", "1.4.1", "high", "Staged input bundle readable by other jobs"),
    ("pypi", "dnspython", "<2.6.1", "2.6.1", "medium", "Resolver accepts the first spoofed answer"),
    ("pypi", "python-multipart", "<0.0.7", "0.0.7", "high", "ReDoS in Content-Type parsing"),
    ("pypi", "orjson", "<3.9.15", "3.9.15", "medium", "Deeply nested input crashes the parser"),
    ("debian", "nginx", "<1.22.1-9", "1.22.1-9", "high", "Off-by-one in the resolver"),
    ("debian", "apache2", "<2.4.62-1", "2.4.62-1", "high", "Source disclosure of handler-mapped files"),
    ("debian", "curl", "<7.88.1-10", "7.88.1-10", "medium", "Cookie injection with none file"),
    ("debian", "wget", "<1.21.3-2", "1.21.3-2", "medium", "Credentials leaked on redirect to another host"),
    ("debian", "git", "<1:2.39.5-1", "1:2.39.5-1", "critical", "Code execution when cloning crafted submodules"),
    ("debian", "sudo", "<1.9.13p3-2", "1.9.13p3-2", "high", "Heap overflow in argument parsing"),
    ("debian", "openssh-server", "<1:9.2p1-2", "1:9.2p1-2", "critical", "Race in the signal handler of sshd"),
    ("debian", "imagemagick", "<8:6.9.11.60-2", "8:6.9.11.60-2", "high", "Arbitrary file read through crafted PNG"),
    ("debian", "ghostscript", "<10.0.0-3", "10.0.0-3", "critical", "Sandbox escape through PostScript operators"),
    ("debian", "postgresql-15", "<15.8-0", "15.8-0", "high", "Privilege escalation through security-restricted operations"),
    ("debian", "redis-server", "<5:7.0.15-1", "5:7.0.15-1", "high", "Integer overflow in the SETRANGE command"),
    ("debian", "vim", "<2:9.0.1378-2", "2:9.0.1378-2", "medium", "Use after free in the quickfix list"),
    ("debian", "exim4", "<4.96-16", "4.96-16", "critical", "Out-of-bounds write in SMTP authentication"),
    ("debian", "bind9", "<1:9.18.28-1", "1:9.18.28-1", "high", "Resolver CPU exhaustion through large answers"),
    ("debian", "samba", "<2:4.17.12-1", "2:4.17.12-1", "high", "Authentication bypass in the AD DC"),
    ("debian", "rsync", "<3.2.7-2", "3.2.7-2", "critical", "Heap overflow in checksum handling"),
    ("debian", "tcpdump", "<4.99.3-2", "4.99.3-2", "medium", "Out-of-bounds read in the SMB printer"),
    ("debian", "unzip", "<6.0-28", "6.0-28", "medium", "Heap overflow with crafted zip files"),
    ("debian", "libxml2", "<2.9.14-3", "2.9.14-3", "medium", "Use after free in the XML reader"),
    ("debian", "libcurl4", "<7.88.1-10", "7.88.1-10", "high", "SOCKS5 heap overflow with long host names"),
    ("debian", "openssl", "<0.9.8", "0.9.8", "critical", "Heartbeat read overrun"),
]

# Packages cell/api does carry, with ranges its versions are already past.
OLD_RANGES = [
    ("pypi", "fastapi", "<0.65.2", "0.65.2", "high", "CSRF through JSON requests sent as text/plain"),
    ("pypi", "starlette", "<0.27.0", "0.27.0", "medium", "Path traversal in StaticFiles on Windows"),
    ("pypi", "cryptography", "<42.0.4", "42.0.4", "high", "NULL dereference when loading PKCS#12 data"),
    ("pypi", "pyjwt", "<2.4.0", "2.4.0", "critical", "Algorithm confusion with public keys as HMAC secrets"),
    ("pypi", "httpx", "<0.23.0", "0.23.0", "medium", "URL parsing differs from the server for some hosts"),
    ("pypi", "uvicorn", "<0.11.7", "0.11.7", "medium", "Log injection through the request path"),
    ("pypi", "pyyaml", "<5.4", "5.4", "critical", "Code execution through full_load"),
    ("pypi", "paramiko", "<3.4.0", "3.4.0", "medium", "Prefix truncation weakens SSH integrity (Terrapin)"),
    ("pypi", "idna", "<3.7", "3.7", "medium", "Quadratic time on long crafted labels"),
    ("pypi", "h11", "<0.16.0", "0.16.0", "critical", "Lenient chunked-encoding parsing allows request smuggling"),
    ("pypi", "anyio", "<4.4.0", "4.4.0", "low", "Thread race when a task group is cancelled"),
    ("pypi", "pydantic", "<1.10.13", "1.10.13", "medium", "ReDoS in email validation"),
    ("pypi", "pipelyn-cron", "<0.2.0", "0.2.0", "medium", "Day-of-week 7 never matches"),
]


def version_key(v: str) -> tuple:
    v = v.split(":", 1)[-1]
    return tuple(int(p) if p.isdigit() else p for p in re.findall(r"\d+|[a-z]+", v.lower()))


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _iso(t: datetime) -> str:
    return t.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build(now: datetime, installed: dict[tuple[str, str], str], flag: str, secret: str) -> dict:
    """`installed` maps (ecosystem, normalised name) to the version in the image."""
    def ident(n: int) -> str:
        return "PIPE{silent_scanner_" + hmac.new(secret.encode(), f"advisory/{n}".encode(), hashlib.sha256).hexdigest()[:8] + "}"

    def entry(adv_id, row, days):
        eco, pkg, affected, fixed, severity, title = row
        return {"id": adv_id, "package": pkg, "ecosystem": eco, "affected": affected, "fixed": fixed,
                "severity": severity, "title": title, "published": _iso(now - timedelta(days=days))}

    eco, pkg, *_ = REAL
    assert installed.get((eco, norm(pkg))) == "0.3.1", "cell/api must carry pipelyn-cron 0.3.1"
    out = [entry(flag, REAL, 9)]
    decoys = [r for r in NOT_INSTALLED if (r[0], norm(r[1])) not in installed]
    decoys += [r for r in OLD_RANGES
               if (r[0], norm(r[1])) in installed and version_key(installed[(r[0], norm(r[1]))]) >= version_key(r[3])]
    for n, row in enumerate(decoys):
        adv_id = ident(n)
        if adv_id != flag:
            out.append(entry(adv_id, row, 20 + (n * 37) % 700))
    out.sort(key=lambda a: a["id"])
    return {"updated": _iso(now.replace(hour=3, minute=0, second=0)), "advisories": out}
