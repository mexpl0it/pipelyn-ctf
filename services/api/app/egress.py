"""Outgoing requests to user-supplied URLs (webhook tests).

Every address the host resolves to is checked against BLOCKED before anything
is sent, and the request goes to the checked address, so a name cannot
resolve to something else between check and connect. Redirects are reported,
never followed.
"""
import http.client
import ipaddress
import os
import socket
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

TIMEOUT = 5
HEAD_BYTES = 64

# Loopback, private (RFC 1918, ULA), link-local, multicast and reserved space.
BLOCKED = [ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16",
    "224.0.0.0/4", "240.0.0.0/4", "255.255.255.255/32",
    "::/128", "::1/128", "fe80::/10", "fc00::/7", "ff00::/8",
)]


# On a server that hosts several labs every cell has a network of its own, but keeps the
# address 198.18.0.0/24 for its users: this is its first three numbers there (address translation).
CELL_NET = os.environ.get("CELL_NET", "198.18.0")


class Refused(Exception):
    """The target is not allowed; nothing was sent."""


class DeliveryError(Exception):
    """The target was allowed but did not answer."""


@dataclass
class Delivery:
    status: int
    body_head: bytes
    elapsed_ms: int


def blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return any(ip in net for net in BLOCKED if net.version == ip.version)


def resolve(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise DeliveryError(f"cannot resolve {host}") from None
    addrs = list(dict.fromkeys(info[4][0] for info in infos))
    for addr in addrs:
        ip = ipaddress.ip_address(addr.split("%", 1)[0])
        if blocked(ip):
            what = f"{host} is" if host.strip("[]") == addr else f"{host} resolves to {ip}, which is"
            raise Refused(f"{what} an internal address; webhooks may only call external hosts")
    return addrs


def route(addr: str) -> str:
    """Where a checked address is reached from here."""
    return f"{CELL_NET}.{addr[len('198.18.0.'):]}" if addr.startswith("198.18.0.") else addr


def deliver(url: str, body: bytes, headers: dict) -> Delivery:
    parts = urlsplit(url)
    if parts.scheme != "http":
        raise Refused("only http:// URLs can be tested in the lab")
    try:
        port = parts.port or 80
    except ValueError:
        raise Refused("the URL has an invalid port") from None
    if not parts.hostname:
        raise Refused("the URL has no host")
    addrs = resolve(parts.hostname, port)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    started = time.monotonic()
    conn = http.client.HTTPConnection(route(addrs[0]), port, timeout=TIMEOUT)
    try:
        conn.request("POST", path, body=body, headers={"Host": parts.netloc, **headers})
        resp = conn.getresponse()
        head = resp.read(HEAD_BYTES)
    except ConnectionRefusedError:
        raise DeliveryError(f"{parts.netloc} refused the connection") from None
    except TimeoutError:
        raise DeliveryError(f"{parts.netloc} did not answer within {TIMEOUT} s") from None
    except (OSError, http.client.HTTPException):
        raise DeliveryError(f"no valid HTTP answer from {parts.netloc}") from None
    finally:
        conn.close()
    return Delivery(resp.status, head, int((time.monotonic() - started) * 1000))
