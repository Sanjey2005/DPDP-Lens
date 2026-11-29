"""Request-forgery checks (task 2.6): may DPDP-Lens fetch this URL at all?

The one definition of "not a public address" in the Python code. The API runs ``check``
and ``check_dns`` on every submitted URL; the collector runs them again before every
page load and redirect hop, and ``check`` on every sub-resource and WebSocket. The egress
proxy (deploy/squid/squid.conf) makes the same decision on the address it connects to,
and that is the binding one: a DNS answer can change between our check and its
connection (DNS rebinding). ``NOT_PUBLIC`` must equal Squid's ``to_private`` list; a test
compares them. Docs: docs/how-it-works/request-forgery.md.
"""

import ipaddress
import os
import re
import secrets
import socket
import struct
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from dpdp_lens import denylist

# Never a public website. Same ranges as squid.conf's to_private (tests/test_urlcheck.py).
NOT_PUBLIC = tuple(
    ipaddress.ip_network(n)
    for n in (
        "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
        "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.168.0.0/16",
        "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4",
        "240.0.0.0/4",
        # ::/96 holds ::, ::1 and the old IPv4-compatible form (::127.0.0.1).
        "::/96", "64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32",
        "fc00::/7", "fe80::/10",
        "2001:db8::/32", "ff00::/8",
    )
)  # fmt: skip
# Squid's internal_name and single-label rules; a compose service name has no dot.
INTERNAL_SUFFIXES = (".localhost", ".internal", ".local", ".home.arpa")
PORTS = (80, 443)
# Squid's refusal reasons (the X-DPDP-Refused header it adds) in our words.
PROXY_REASONS = {
    "port": "bad-port",
    "internal_name": "internal-name",
    "private_address": "private-address",
}
DNS_TIMEOUT_S = 4.0  # a slower answer counts as no address
LOOKUPS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="dns")
REFUSAL_IN_LOG = re.compile(r"^\s*- x-dpdp-refused: (\S+)\s*$", re.MULTILINE)

# Refused outright: Chromium and Python read these differently (http://a.test\@b.test/
# is b.test to Python, a.test to Chromium; %6d is decoded by Chromium only).
ODD_URL = re.compile(r"[\s\x00-\x1f\x7f]")
ODD_NETLOC = re.compile(r"[\\%]")
HOST = re.compile(r"[a-z0-9._-]+")  # Chromium accepts "_" too (my_shop.example.in)
# The parts of a numeric host, as the WHATWG URL standard (and so Chromium) reads them.
NUMBER = re.compile(r"0x[0-9a-f]*|0[0-7]*|[1-9][0-9]*")


class Blocked(Exception):
    """A URL we will not fetch. ``reason``: bad-url, bad-port, internal-name,
    private-address or no-address. ``address``: the kind of address, if one was seen."""

    def __init__(self, reason: str, address: str | None = None):
        super().__init__(reason)
        self.reason, self.address = reason, address


def address_type(ip) -> str | None:
    """None for a public address, else what kind it is (for the audit log)."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped  # as Squid does: ::ffff:127.0.0.1 is 127.0.0.1
    if any(ip in net for net in allowed()):
        return None
    if not any(ip in net for net in NOT_PUBLIC):
        return None
    for kind in ("loopback", "link_local", "multicast", "unspecified"):
        if getattr(ip, f"is_{kind}"):
            return kind.replace("_", "-")
    return "private"


def allowed() -> list:
    """Extra allowed networks, ``DPDP_ALLOW_NETWORKS`` (comma-separated). Empty in
    production; the sandbox tests allow their fake site's range, as Squid's local.conf."""
    raw = os.environ.get("DPDP_ALLOW_NETWORKS", "")
    return [ipaddress.ip_network(n.strip()) for n in raw.split(",") if n.strip()]


def numeric_host(host: str):
    """The address of a host that ends in a number (2130706433, 0x7f.1, 0177.0.0.1,
    127.1), read as Chromium reads it. None for a name. Raises Blocked("bad-url") when
    Chromium would refuse the URL."""
    parts = host.split(".")
    if len(parts) > 1 and parts[-1] == "":
        parts.pop()
    if not (parts[-1].isdigit() or re.fullmatch(r"0x[0-9a-f]*", parts[-1])):
        return None
    if len(parts) > 4 or not all(NUMBER.fullmatch(p) for p in parts):
        raise Blocked("bad-url")
    numbers = [
        int(p[2:] or "0", 16)
        if p.startswith("0x")
        else int(p, 8 if p[0] == "0" else 10)
        for p in parts
    ]
    *head, last = numbers
    if any(n > 255 for n in head) or last >= 256 ** (5 - len(numbers)):
        raise Blocked("bad-url")
    value = last + sum(n << (8 * (3 - i)) for i, n in enumerate(head))
    return ipaddress.IPv4Address(value)


def canonical_url(url: str, schemes=("http", "https")) -> tuple[str, str] | None:
    """(canonical URL, host) for a plain http(s) address, else None.

    No user name, password, fragment or default port. An IP address in any form is
    written the standard way (http://2130706433/ becomes http://127.0.0.1/), so what is
    stored and scanned is exactly what was checked.
    """
    if ODD_URL.search(url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:  # a bad port or an unclosed [ipv6
        return None
    if parts.scheme not in schemes or ODD_NETLOC.search(parts.netloc):
        return None
    if parts.netloc.rpartition("@")[2].startswith("["):
        try:  # an IPv6 literal; urlsplit has already refused a malformed one
            host = f"[{ipaddress.IPv6Address(parts.hostname)}]"
        except ValueError:
            return None
    else:
        host = denylist.normalize(parts.hostname or "")
        if not HOST.fullmatch(host):
            return None
        try:
            ip = numeric_host(host)
        except Blocked:
            return None
        host = str(ip) if ip else host
    default = {"http": 80, "https": 443, "ws": 80, "wss": 443}[parts.scheme]
    netloc = host if port in (None, default) else f"{host}:{port}"
    query = f"?{parts.query}" if parts.query else ""
    return f"{parts.scheme}://{netloc}{parts.path or '/'}{query}", host


def literal(host: str):
    """The address, if ``host`` (from ``canonical_url``) is an IP address; else None."""
    try:
        return ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return None


def check(url: str, schemes=("http", "https")) -> tuple[str, str]:
    """(canonical URL, host), or raise Blocked. No DNS: see ``check_dns``."""
    checked = canonical_url(url, schemes)
    if checked is None:
        raise Blocked("bad-url")
    url, host = checked
    port = urlsplit(url).port
    if port is not None and port not in PORTS:
        raise Blocked("bad-port")
    ip = literal(host)
    if ip is not None:
        if kind := address_type(ip):
            raise Blocked("private-address", kind)
    elif "." not in host or any(
        host == s[1:] or host.endswith(s) for s in INTERNAL_SUFFIXES
    ):
        raise Blocked("internal-name")
    return url, host


def check_dns(
    host: str, resolver=None, need_address=True, timeout=DNS_TIMEOUT_S
) -> None:
    """Resolve ``host`` and raise Blocked if any address is not public.

    ``need_address=False`` (the collector behind the proxy): a name that does not
    resolve here is left to the proxy, which resolves it itself. A lookup that takes
    longer than ``timeout`` seconds counts as no address.
    """
    if literal(host) is not None:
        return
    try:
        # The system resolver cannot be interrupted, so it runs in a pool thread that
        # is left to finish on its own. ponytail: 4 threads; if all hang, later
        # lookups time out too, which is the safe answer.
        addresses = LOOKUPS.submit(resolver or resolve, host).result(timeout)
    except (OSError, TimeoutError):
        addresses = []
    if not addresses:
        if need_address:
            raise Blocked("no-address")
        return
    for address in addresses:
        if kind := address_type(ipaddress.ip_address(address)):
            raise Blocked("private-address", kind)


def resolve(host: str) -> list[str]:
    """Every address of ``host``: from ``DPDP_DNS_SERVER`` (a name or IPv4 address, with
    an optional :port) when it is set, else from the system resolver."""
    server = os.environ.get("DPDP_DNS_SERVER")
    if server:
        name, _, port = server.partition(":")
        family, *_, address = socket.getaddrinfo(
            name, int(port or 53), type=socket.SOCK_DGRAM
        )[0]
        return ask(family, address, host, 1) + ask(family, address, host, 28)
    found = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return sorted({info[4][0].split("%")[0] for info in found})


def ask(family, server, host: str, qtype: int) -> list[str]:
    """One DNS question (1: A, 28: AAAA) over UDP; the addresses in the answer."""
    qid = secrets.randbits(16)
    name = b"".join(bytes([len(p)]) + p.encode() for p in host.split(".")) + b"\0"
    question = name + struct.pack("!HH", qtype, 1)
    with socket.socket(family, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        s.sendto(struct.pack("!6H", qid, 0x0100, 1, 0, 0, 0) + question, server)
        reply = s.recv(4096)
    rid, flags, _, count = struct.unpack("!4H", reply[:8])
    if rid != qid or flags & 0x000F:  # not our answer, or NXDOMAIN / SERVFAIL
        return []
    pos, out = 12 + len(question), []
    for _ in range(count):
        while reply[pos] and reply[pos] < 0xC0:  # the record's name: labels...
            pos += reply[pos] + 1
        pos += 2 if reply[pos] >= 0xC0 else 1  # ...ending in a pointer or a zero
        rtype, _, _, size = struct.unpack("!HHIH", reply[pos : pos + 10])
        pos += 10
        if rtype == qtype:
            af = socket.AF_INET if qtype == 1 else socket.AF_INET6
            out.append(socket.inet_ntop(af, reply[pos : pos + size]))
        pos += size
    return out


def proxy_refusal(reply: dict | str) -> str | None:
    """Our reason, if this reply is the egress proxy refusing the request.

    Squid adds ``X-DPDP-Refused: <rule>`` to the 403 it sends for a refusal (squid.conf).
    ``reply``: the reply's headers, or a Playwright error. Playwright's own HTTP client
    (the gate's fetch, robots.txt) tunnels through the proxy; when the tunnel is refused
    it reads the 403, then fails with "aborted", and the error's call log lists the
    403's headers. Over HTTPS a site could send the header itself; it would only mark its
    own request refused.
    """
    if isinstance(reply, str):
        found = REFUSAL_IN_LOG.search(reply)
        value = found.group(1) if found else ""
    else:
        value = reply.get("x-dpdp-refused", "")
    return PROXY_REASONS.get(value.strip())
