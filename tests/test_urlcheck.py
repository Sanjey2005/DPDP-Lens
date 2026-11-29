"""Task 2.6: the URL checker, without Docker. No test asks a real DNS server: names
resolve from conftest's table, or from tests/sandbox/fakedns.py on 127.0.0.1.
Docs: docs/how-it-works/request-forgery.md."""

import ipaddress
import re
import socket
import threading
import time
from pathlib import Path

import pytest
from sandbox import fakedns

from dpdp_lens.collect import urlcheck
from dpdp_lens.collect.urlcheck import Blocked, canonical_url, check, check_dns

REAL_RESOLVE = urlcheck.resolve  # conftest replaces the module's one in every test
SQUID = Path(__file__).parent.parent / "deploy/squid/squid.conf"


def refused(url):
    """(reason, address type) for a URL the static check refuses, else None."""
    try:
        check(url)
    except Blocked as b:
        return b.reason, b.address
    return None


def test_the_ranges_are_squids_ranges():
    """One definition of "not public": the Python list and squid.conf's to_private."""
    squid = [
        ipaddress.ip_network(n)
        for line in SQUID.read_text().splitlines()
        if (m := re.match(r"acl to_private dst (.+)", line))
        for n in m.group(1).split()
    ]
    assert squid and sorted(map(str, squid)) == sorted(map(str, urlcheck.NOT_PUBLIC))
    assert len(set(squid)) == len(squid)
    # Never ::ffff:0:0/96: Squid stores every IPv4 address in that form (sandbox.md).
    assert ipaddress.ip_network("::ffff:0:0/96") not in squid


@pytest.mark.parametrize(
    "url, kind",
    [
        ("http://localhost/", None),
        ("http://127.0.0.1/", "loopback"),
        ("http://127.0.0.1:443/", "loopback"),
        ("http://0.0.0.0/", "unspecified"),
        ("http://10.1.2.3/", "private"),
        ("http://172.16.0.1/", "private"),
        ("http://192.168.1.1/", "private"),
        ("http://100.64.0.1/", "private"),  # carrier-grade NAT
    ],
)
def test_sec_ssrf_01_localhost_and_private_ranges_refused(url, kind):
    expected = ("internal-name", None) if kind is None else ("private-address", kind)
    assert refused(url) == expected


def test_sec_ssrf_02_metadata_address_refused():
    assert refused("http://169.254.169.254/latest/meta-data/") == (
        "private-address",
        "link-local",
    )
    assert refused("http://[fe80::a9fe:a9fe]/") == ("private-address", "link-local")


@pytest.mark.parametrize(
    "host",
    ["db", "api", "proxy", "browser", "host.docker.internal", "printer.local",
     "router.home.arpa", "app.localhost", "LOCALHOST."],
)  # fmt: skip
def test_sec_ssrf_03_internal_names_refused(host):
    assert refused(f"http://{host}/") == ("internal-name", None)


@pytest.mark.parametrize(
    "host, kind",
    [
        ("2130706433", "loopback"),  # decimal
        ("0x7f000001", "loopback"),  # hex
        ("0177.0.0.1", "loopback"),  # octal
        ("0x7f.1", "loopback"),  # short, hex
        ("127.1", "loopback"),  # short
        ("127.0.1", "loopback"),
        ("017700000001", "loopback"),
        ("0", "unspecified"),
        ("0xa9.0xfe.0xa9.0xfe", "link-local"),  # 169.254.169.254
        ("[::1]", "loopback"),
        ("[::]", "unspecified"),
        ("[::ffff:127.0.0.1]", "loopback"),  # IPv4-mapped
        ("[::ffff:7f00:1]", "loopback"),
        ("[::ffff:169.254.169.254]", "link-local"),
        ("[::127.0.0.1]", "private"),  # the old IPv4-compatible form
        ("[64:ff9b::7f00:1]", "private"),  # NAT64 of 127.0.0.1
        ("[2002:7f00:1::]", "private"),  # 6to4 of 127.0.0.1
        ("[fc00::1]", "private"),  # unique-local
        ("[64:ff9b:1::7f00:1]", "private"),  # local-use NAT64
        ("[2001::7f00:1]", "private"),  # Teredo
        ("[ff02::1]", "multicast"),
    ],
)
def test_sec_ssrf_04_encoded_and_ipv6_forms_refused(host, kind):
    assert refused(f"http://{host}/") == ("private-address", kind)


def test_numeric_hosts_are_read_as_chromium_reads_them():
    assert canonical_url("http://0x5d.0xb8.0xd8.0x22/a")[0] == "http://93.184.216.34/a"
    assert canonical_url("https://1572395042:443/")[0] == "https://93.184.216.34/"
    assert canonical_url("http://[2606:4700:0::1]/")[0] == "http://[2606:4700::1]/"
    assert check("http://[::ffff:93.184.216.34]/")  # a mapped public address is fine
    # Chromium refuses these URLs; so do we.
    for host in ("1.2.3.4.5", "256.1.1.1", "08.1.1.1", "a.1", "1.1.1.256"):
        assert refused(f"http://{host}/") == ("bad-url", None), host
    assert check("http://example.123abc/")  # a name: it does not end in a number
    assert canonical_url("http://1.0x/")[0] == "http://1.0.0.0/"  # "0x" alone is 0


@pytest.mark.parametrize(
    "url, reason",
    [
        ("file:///etc/passwd", "bad-url"),
        ("ftp://a.test/", "bad-url"),
        ("gopher://a.test:70/", "bad-url"),
        ("http://a.test:22/", "bad-port"),
        ("http://a.test:5432/", "bad-port"),
        ("https://a.test:6379/", "bad-port"),
        ("http://a.test:8080/", "bad-port"),
    ],
)
def test_sec_ssrf_09_other_schemes_and_ports_refused(url, reason):
    assert refused(url) == (reason, None)


def test_underscores_in_names_are_accepted_as_chromium_does():
    assert check("https://my_shop.example.in/x") == (
        "https://my_shop.example.in/x",
        "my_shop.example.in",
    )
    assert refused("http://my_db/") == ("internal-name", None)  # still one label
    assert canonical_url("http://[::1_]/") is None


def test_ports_80_and_443_and_websockets():
    assert check("https://a.test:443/x")[0] == "https://a.test/x"
    assert check("http://a.test:443/")[0] == "http://a.test:443/"  # as Squid allows
    assert check("wss://a.test/s", ("ws", "wss"))[0] == "wss://a.test/s"
    with pytest.raises(Blocked, match="private-address"):
        check("ws://10.0.0.1/", ("ws", "wss"))
    with pytest.raises(Blocked, match="bad-url"):
        check("ws://a.test/")  # only http(s) unless asked


def test_sec_ssrf_06_a_name_resolving_to_a_private_address_is_refused():
    def resolver(answers):
        return lambda host: answers

    check_dns("a.test", resolver(["100.0.0.1", "2606:4700::1"]))
    for answers, kind in (
        (["10.0.0.5"], "private"),
        (["100.0.0.1", "127.0.0.1"], "loopback"),  # any one private address is enough
        (["::1"], "loopback"),
        (["fe80::1"], "link-local"),
    ):
        with pytest.raises(Blocked) as b:
            check_dns("a.test", resolver(answers))
        assert (b.value.reason, b.value.address) == ("private-address", kind)
    with pytest.raises(Blocked, match="no-address"):
        check_dns("a.test", resolver([]))
    check_dns("a.test", resolver([]), need_address=False)  # left to the proxy

    def slow(host):
        time.sleep(1)
        return ["100.0.0.1"]

    started = time.monotonic()
    with pytest.raises(Blocked, match="no-address"):  # a lookup that hangs
        check_dns("a.test", slow, timeout=0.1)
    assert time.monotonic() - started < 0.9
    check_dns("10.0.0.1", resolver(["ignored"]))  # an address is checked by check()
    with pytest.raises(Blocked, match="private-address"):
        check_dns("private.example.test")  # conftest's table, through urlcheck.resolve


def test_allowed_networks_for_the_sandbox_tests(monkeypatch):
    assert refused("http://198.51.100.10/") == ("private-address", "private")
    monkeypatch.setenv("DPDP_ALLOW_NETWORKS", "198.51.100.0/28")
    assert refused("http://198.51.100.10/") is None
    assert refused("http://198.51.100.20/") == ("private-address", "private")


@pytest.fixture
def dns_server(monkeypatch):
    """fakedns on 127.0.0.1, a random port; DPDP_DNS_SERVER points at it."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    table = fakedns.parse(["shop.example.test=100.0.0.1",
                           "rebind.example.test=100.0.0.2,127.0.0.1"])  # fmt: skip
    threading.Thread(target=fakedns.serve, args=(sock, table), daemon=True).start()
    monkeypatch.setenv("DPDP_DNS_SERVER", f"127.0.0.1:{sock.getsockname()[1]}")
    yield
    sock.close()


def test_sec_ssrf_07_rebinding_name_passes_once_then_is_refused(dns_server):
    """The check sees the first answer (public) and passes; a second look is private.
    So a check before the connection proves nothing on its own: the proxy, which checks
    the address it actually connects to, is the binding check (sandbox tests)."""
    assert REAL_RESOLVE("shop.example.test") == ["100.0.0.1"]
    assert REAL_RESOLVE("nothing.example.test") == []  # NXDOMAIN
    check_dns("rebind.example.test", REAL_RESOLVE)
    with pytest.raises(Blocked) as b:
        check_dns("rebind.example.test", REAL_RESOLVE)
    assert (b.value.reason, b.value.address) == ("private-address", "loopback")


def test_proxy_refusal_header():
    assert urlcheck.proxy_refusal({"x-dpdp-refused": "private_address"}) == (
        "private-address"
    )
    assert urlcheck.proxy_refusal({"x-dpdp-refused": "port"}) == "bad-port"
    assert urlcheck.proxy_refusal({"x-dpdp-refused": "<script>"}) is None
    assert urlcheck.proxy_refusal({}) is None
    # Playwright's client on a refused tunnel (seen in the sandbox): "aborted", and the
    # call log lists the proxy's 403 headers.
    error = (
        "APIRequestContext.get: aborted\nCall log:\n"
        "  - → GET http://private.example.test/robots.txt\n    - accept: */*\n"
        "  - ← 403 Forbidden\n    - server: squid\n"
        "    - x-squid-error: ERR_ACCESS_DENIED 0\n    - x-dpdp-refused: private_address\n"
    )
    assert urlcheck.proxy_refusal(error) == "private-address"
    assert urlcheck.proxy_refusal("APIRequestContext.get: aborted") is None
