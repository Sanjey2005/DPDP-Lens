"""Task 2.5: the browser sandbox and the egress proxy, tested from inside the containers.

The module brings up compose.yaml plus tests/sandbox/compose.test.yaml as a throwaway
compose project (its own name, image tag and networks, all removed afterwards; no other
container is touched). The only "public" website is a fake one on a documentation
range (198.51.100.0/24), and the proxy has no route anywhere else, so nothing here
reaches a real website. Needs Docker; DPDP_SKIP_SANDBOX_TESTS=1 skips the module.
Docs: docs/how-it-works/sandbox.md.
"""

import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import textwrap
from urllib.parse import urlsplit

import pytest
import yaml

from dpdp_lens.cli import main
from dpdp_lens.collect import collector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "http://shop.example.test/"  # the fake site's name; the proxy resolves it
MARKER = "DPDP-Lens sandbox fake site"
SECRETS = ("POSTGRES_PASSWORD", "DPDP_DATABASE_URL", "GROQ_API_KEY",
           "DPDP_APP_DB_PASSWORD")
# The proxy asks every request for a scan's user name (task 4.8); these tests use one.
PROXY_USER = "scan-" + "5" * 32
PROXY_URL = f"http://{PROXY_USER}:scan@proxy:3128"


class Stack:
    """One throwaway compose project."""

    def __init__(self):
        pid = os.getpid()
        # A /28 of the documentation range per run, so two runs can coexist.
        net = 16 * (pid % 16)
        self.project = f"dpdp-sandbox-test-{pid}"
        self.image = f"dpdp-lens:sandbox-test-{pid}"
        self.site_ip = f"198.51.100.{net + 10}"
        self.env = {
            **os.environ,
            "POSTGRES_PASSWORD": "sandboxtest",
            "DPDP_APP_DB_PASSWORD": "sandboxapp",  # the app's own account (0003)
            "DPDP_SANDBOX_IMAGE": self.image,
            "DPDP_SANDBOX_SUBNET": f"198.51.100.{net}/28",
            "DPDP_SANDBOX_SITE_IP": self.site_ip,
            "DPDP_SANDBOX_DNS_IP": f"198.51.100.{net + 11}",  # the test DNS server
        }

    def compose(self, *args, stdin=None, check=True, timeout=600):
        command = ["docker", "compose", "--env-file", "/dev/null", "-p", self.project,
                   "-f", "compose.yaml", "-f", "tests/sandbox/compose.test.yaml", *args]  # fmt: skip
        done = subprocess.run(
            command, cwd=REPO, env=self.env, input=stdin, capture_output=True,
            text=True, timeout=timeout, check=False,
        )  # fmt: skip
        if check and done.returncode:
            pytest.fail(f"{' '.join(args[:3])} failed:\n{done.stdout}\n{done.stderr}")
        return done

    def python(self, service, code, **env):
        """Run ``code`` with python inside ``service``; it prints one JSON value."""
        flags = [f"-e{k}={v}" for k, v in env.items()]
        done = self.compose(
            "exec", "-T", *flags, service, "python", "-", stdin=textwrap.dedent(code)
        )
        return json.loads(done.stdout.strip().splitlines()[-1])

    def inspect(self, service):
        cid = self.compose("ps", "-q", service).stdout.strip()
        out = subprocess.run(
            ["docker", "inspect", cid], capture_output=True, text=True, check=True
        )
        return json.loads(out.stdout)[0]

    def ip(self, service, network=None):
        networks = self.inspect(service)["NetworkSettings"]["Networks"]
        if network:
            return networks[f"{self.project}_{network}"]["IPAddress"]
        return next(iter(networks.values()))["IPAddress"]

    def proxy_log(self, service="proxy"):
        """The JSON lines a service printed: the proxy's requests, the DNS questions."""
        out = self.compose("logs", "--no-log-prefix", service).stdout
        return [json.loads(line) for line in out.splitlines() if line.startswith("{")]


@pytest.fixture(scope="module")
def stack():
    if os.environ.get("DPDP_SKIP_SANDBOX_TESTS") == "1":
        pytest.skip("DPDP_SKIP_SANDBOX_TESTS=1")
    if not shutil.which("docker"):
        pytest.fail(
            "sandbox tests need docker (set DPDP_SKIP_SANDBOX_TESTS=1 to skip them on purpose)"
        )
    s = Stack()
    try:
        s.compose("up", "-d", "--build", "--wait", "--wait-timeout", "180")
        yield s
    finally:
        s.compose("down", "-v", "--remove-orphans", check=False)
        subprocess.run(
            ["docker", "image", "rm", s.image], capture_output=True, check=False
        )


TCP = """
import json, socket
def tcp(host, port):
    try:
        socket.create_connection((host, port), 3).close()
        return "connected"
    except OSError as error:
        return type(error).__name__
"""


def test_sec_brw_01_and_sec_secret_03_browser_container_is_locked_down(stack):
    info = stack.inspect("browser")
    host = info["HostConfig"]
    assert host["ReadonlyRootfs"] is True
    assert host["CapDrop"] == ["ALL"] and not host["CapAdd"]
    assert "no-new-privileges:true" in host["SecurityOpt"]
    assert any(o.startswith("seccomp=") for o in host["SecurityOpt"])
    assert not host["Privileged"]
    assert host["Memory"] > 0 and host["NanoCpus"] > 0 and host["PidsLimit"] > 0
    assert info["Mounts"] == []  # no .env, no data, no evidence: only the /tmp tmpfs
    seen = stack.python(
        "browser",
        """
        import json, os
        status = dict(line.split(":\\t", 1) for line in open("/proc/self/status")
                      .read().splitlines())
        writes = {}
        for path in ("/x", "/app/x", "/tmp/x"):
            try:
                open(path, "w").close()
                writes[path] = "written"
            except OSError as error:
                writes[path] = error.errno
        print(json.dumps({
            "uid": os.getuid(),
            "caps": [status[k] for k in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")],
            "no_new_privs": status["NoNewPrivs"], "seccomp": status["Seccomp"],
            "writes": writes, "env": sorted(os.environ),
            "files": [p for p in ("/app/.env", "/app/data/sites.csv",
                                  "/app/data/deny-list.txt") if os.path.exists(p)],
        }))
        """,
    )
    assert seen["uid"] != 0
    assert set(seen["caps"]) == {"0000000000000000"}
    assert seen["no_new_privs"] == "1" and seen["seccomp"] == "2"  # 2: a filter is on
    assert seen["writes"] == {"/x": 30, "/app/x": 30, "/tmp/x": "written"}  # 30: EROFS
    # SEC-SECRET-03: no key or database password reaches the browser container.
    assert not set(SECRETS) & set(seen["env"])
    assert seen["files"] == []


def test_sec_brw_09_browser_has_no_route_but_the_proxy(stack):
    db, api = stack.ip("db"), stack.ip("api")
    seen = stack.python(
        "browser",
        TCP
        + f"""
import errno
try:
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("{stack.site_ip}", 53))
    udp = "sent"
except OSError as error:
    udp = errno.errorcode[error.errno]
print(json.dumps({{
    "site": tcp("{stack.site_ip}", 80), "udp": udp,
    "db": tcp("db", 5432), "db_ip": tcp("{db}", 5432),
    "api": tcp("api", 8000), "api_ip": tcp("{api}", 8000),
    "proxy": tcp("proxy", 3128),
}}))
""",
    )
    # A direct connection to a public address, the database and the API all fail; the
    # names do not even resolve. The proxy is the one thing it can reach.
    assert seen == {
        "site": "OSError", "udp": "ENETUNREACH",
        "db": "gaierror", "db_ip": "OSError", "api": "gaierror", "api_ip": "OSError",
        "proxy": "connected",
    }  # fmt: skip
    networks = stack.inspect("browser")["NetworkSettings"]["Networks"]
    assert list(networks) == [f"{stack.project}_sandbox"]
    out = subprocess.run(
        ["docker", "network", "inspect", f"{stack.project}_sandbox"],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    assert json.loads(out.stdout)[0]["Internal"] is True


def test_worker_reaches_the_database_but_not_the_internet(stack):
    seen = stack.python(
        "worker",
        TCP
        + f"""
print(json.dumps({{"db": tcp("db", 5432), "site": tcp("{stack.site_ip}", 80)}}))
""",
    )
    assert seen == {"db": "connected", "site": "OSError"}


def test_sec_brw_09_browser_cannot_reach_the_host_through_a_gateway(stack):
    """A plain internal network still gives the host an address on its bridge, and
    through it a container reaches any host service listening on 0.0.0.0. compose.yaml
    makes the internal networks "isolated", so the host has no address there."""
    gateways = {}
    for name in ("sandbox", "backend", "default"):
        out = subprocess.run(
            ["docker", "network", "inspect", f"{stack.project}_{name}"],
            capture_output=True, text=True, check=True,
        )  # fmt: skip
        network = json.loads(out.stdout)[0]
        config = network["IPAM"]["Config"][0]
        # Isolated: no gateway at all; probe where it would be (the subnet's first host).
        gateways[name] = config.get("Gateway") or str(
            next(ipaddress.ip_network(config["Subnet"]).hosts())
        )
        if name != "default":
            mode = network["Options"].get("com.docker.network.bridge.gateway_mode_ipv4")
            assert network["Internal"] and mode == "isolated", name
    probe = TCP + "print(json.dumps({n: tcp(ip, PORT) for n, ip in GATEWAYS.items()}))"
    # A host service of our own, on every host address; never one of the owner's.
    with socket.create_server(("0.0.0.0", 0)) as listener:
        code = probe.replace("PORT", str(listener.getsockname()[1]))
        code = code.replace("GATEWAYS", repr(gateways))
        browser, api = stack.python("browser", code), stack.python("api", code)
    assert api["default"] == "connected"  # the listener answers where a path exists
    assert "connected" not in browser.values(), browser


def test_a_public_page_loads_through_the_proxy(stack):
    seen = stack.python(
        "browser",
        f"""
        import json, urllib.request
        proxy = urllib.request.ProxyHandler({{"http": "{PROXY_URL}"}})
        reply = urllib.request.build_opener(proxy).open("{SITE}", timeout=10)
        print(json.dumps([reply.status, reply.read().decode()]))
        """,
    )
    assert seen[0] == 200 and MARKER in seen[1]


REFUSED = {
    "http://127.0.0.1/": "private_address",
    "http://169.254.169.254/latest/meta-data/": "private_address",
    "http://10.0.0.1/": "private_address",
    "https://10.0.0.1/": "private_address",  # a CONNECT tunnel to a private address
    "http://[64:ff9b::7f00:1]/": "private_address",  # NAT64 form of 127.0.0.1
    "http://[2002:7f00:1::]/": "private_address",  # 6to4 form of 127.0.0.1
    "http://[::1]/": "private_address",
    "http://[::ffff:127.0.0.1]/": "private_address",  # logged as 127.0.0.1
    "http://[::127.0.0.1]/": "private_address",  # the old IPv4-compatible form (::/96)
    "http://private.example.test/": "private_address",  # a name for a private address
    "http://db/": "internal_name",
    "http://localhost/": "internal_name",
    "http://host.docker.internal/": "internal_name",
    "http://shop.example.test:8080/": "port",
    "https://shop.example.test:8443/": "port",  # a CONNECT tunnel
}


def test_sec_ssrf_01_02_03_04_and_09_proxy_refuses_internal_destinations_and_logs_why(stack):
    seen = stack.python(
        "browser",
        f"""
        import json, urllib.error, urllib.request
        proxy = urllib.request.ProxyHandler({{"http": "{PROXY_URL}",
                                              "https": "{PROXY_URL}"}})
        opener, out = urllib.request.build_opener(proxy), {{}}
        for url in {list(REFUSED)!r}:
            try:
                out[url] = opener.open(url, timeout=10).status
            except urllib.error.HTTPError as error:
                out[url] = [error.code, error.headers.get("X-DPDP-Refused")]
            except urllib.error.URLError as error:  # a refused tunnel
                out[url] = str(error.reason)
        print(json.dumps(out))
        """,
    )
    for url, answer in seen.items():
        if url.startswith("https://"):
            assert "403" in answer, url
        else:  # the 403 names its rule, for the collector (task 2.6)
            assert answer == [403, REFUSED[url]], url
    # One JSON line per refusal, naming the rule (what task 2.6 reads into the audit log).
    refusals = {
        e["url"]: e["refused"] for e in stack.proxy_log() if e["status"] == "403"
    }
    for url, reason in REFUSED.items():
        logged = url.replace("[::ffff:127.0.0.1]", "127.0.0.1")
        if url.startswith("https://"):  # a tunnel is logged as host:port
            parts = urlsplit(url)
            logged = f"{parts.hostname}:{parts.port or 443}"
        assert refusals.get(logged) == reason, url


NO_SCAN_NAME = """
import json, urllib.error, urllib.request
out = []
for proxy in ("http://proxy:3128", "http://someone:scan@proxy:3128"):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy}))
    try:
        out.append(opener.open("http://shop.example.test/", timeout=10).status)
    except urllib.error.HTTPError as error:
        out.append(error.code)
print(json.dumps(out))
"""
REFUSAL_FILE = """
import json, os
path = "/app/proxy-log/refused.jsonl"
with open(path) as f:
    lines = [json.loads(line) for line in f]
print(json.dumps({"lines": lines, "group_writable": os.access(path, os.W_OK)}))
"""


def test_sec_ssrf_01_every_proxy_refusal_names_its_scan(stack):
    """Task 4.8: a request without a scan's user name gets 407 and is not served; every
    refusal the proxy logged is also in the refusal file the workers read (and empty),
    under the user name of the scan that made it."""
    assert stack.python("browser", NO_SCAN_NAME) == [407, 407]
    refused = {(e["url"], e["refused"]) for e in stack.proxy_log() if e["refused"] != "-"}
    seen = stack.python("worker", REFUSAL_FILE)
    in_file = seen["lines"]
    assert refused and {(e["url"], e["refused"]) for e in in_file} == refused
    assert all(re.fullmatch(r"scan-[0-9a-f]{32}", e["user"]) for e in in_file)
    ours = {e["url"] for e in in_file if e["user"] == PROXY_USER}
    assert {"http://127.0.0.1/", "10.0.0.1:443"} <= ours  # from the test above
    assert seen["group_writable"]  # a worker may empty it (entrypoint, umask 007)
    # Emptied under Squid, which appends (O_APPEND): the next refusal starts at byte 0.
    stack.compose("exec", "-T", "worker", "python", "-c",
                  "import os; os.truncate('/app/proxy-log/refused.jsonl', 0)")  # fmt: skip
    assert stack.python("browser", NO_SCAN_NAME) == [407, 407]  # not refusals: no line
    stack.python("browser", f"""
        import urllib.error, urllib.request
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({{"http": "{PROXY_URL}"}}))
        try:
            opener.open("http://127.0.0.1/", timeout=10)
        except urllib.error.HTTPError:
            print("null")
        """)  # fmt: skip
    after = stack.python("worker", REFUSAL_FILE)["lines"]
    assert [(e["url"], e["user"]) for e in after] == [("http://127.0.0.1/", PROXY_USER)]


def test_sec_abuse_02_proxy_and_browser_publish_no_port(stack):
    """SEC-ABUSE-02: nothing outside the compose networks can use the proxy. (The test
    stack resets the proxy's localhost port; compose.yaml's is checked without Docker.)"""
    for service in ("proxy", "browser"):
        ports = stack.inspect(service)["NetworkSettings"]["Ports"] or {}
        assert all(not bindings for bindings in ports.values()), service


REMOTE_PAGE = """
import json, os
from pathlib import Path
from playwright.sync_api import sync_playwright
from dpdp_lens.collect.collector import open_browser, proxy_settings

WEBRTC = '''async () => {
  const pc = new RTCPeerConnection({iceServers: []});
  pc.createDataChannel('x');
  const found = [];
  pc.onicecandidate = e => { if (e.candidate && e.candidate.candidate) found.push(1); };
  await pc.setLocalDescription(await pc.createOffer());
  await new Promise(r => setTimeout(r, 2000));
  return found.length;
}'''
TO_SERVER = '''async () => {
  const url = '127.0.0.1:3000/?launch-options=%7B%7D';
  // no-cors: a plain cross-origin fetch would fail on CORS alone, proving nothing.
  const fetched = await fetch('http://' + url, {mode: 'no-cors'})
    .then(r => r.type, e => 'failed');
  const ws = await new Promise(done => {
    const s = new WebSocket('ws://' + url);
    s.onopen = () => { s.close(); done('open'); };
    s.onerror = () => done('error');
    setTimeout(() => done('timeout'), 10000);
  });
  return {fetched, ws};
}'''
out = {}
with sync_playwright() as p:
    browser = open_browser(p, proxy_settings("http://proxy:3128"))
    page = browser.new_page()
    out["status"] = page.goto(os.environ["SITE"]).status
    out["text"] = page.inner_text("h1")
    out["webrtc_candidates"] = page.evaluate(WEBRTC)
    # The browser server listens in this container, and it reads launch options even
    # from the URL query; a page must not reach it.
    out["page_to_browser_server"] = page.evaluate(TO_SERVER)
    me, chrome = os.readlink("/proc/self/ns/user"), []
    for d in Path("/proc").iterdir():
        try:
            cmd = (d / "cmdline").read_bytes()
            if d.name.isdigit() and b"chrome" in cmd:
                chrome.append([b"--no-sandbox" in cmd, os.readlink(d / "ns/user") != me])
        except OSError:
            pass
    out["chrome"] = chrome
    browser.close()
print(json.dumps(out))
"""


def test_remote_browser_loads_the_page_with_its_sandbox_and_no_webrtc(stack):
    # Driven over the browser server, as the worker drives it, from inside the browser
    # container so the test can also look at Chromium's processes.
    seen = stack.python(
        "browser", REMOTE_PAGE, DPDP_BROWSER_WS="ws://127.0.0.1:3000/", SITE=SITE
    )
    assert seen["status"] == 200 and seen["text"] == MARKER
    assert seen["webrtc_candidates"] == 0  # SEC-BRW-09: no address for a page to find
    # The WebSocket would open if the page reached the server. A no-cors fetch looks the
    # same either way (an opaque reply), so the proxy log is the proof for both.
    assert seen["page_to_browser_server"]["ws"] == "error"
    refused = {
        (e["method"], e["url"].split("?")[0])
        for e in stack.proxy_log()
        if "127.0.0.1:3000" in e["url"] and e["refused"] == "port"
    }
    assert refused == {("GET", "http://127.0.0.1:3000/"), ("CONNECT", "127.0.0.1:3000")}
    # Chromium's own sandbox is on: no --no-sandbox, and some of its processes run in
    # user namespaces of their own.
    assert seen["chrome"] and not any(no_sandbox for no_sandbox, _ in seen["chrome"])
    assert any(own for _, own in seen["chrome"])


SCAN = """
import json, os, time
from sqlalchemy import create_engine, text
from dpdp_lens.db import database_url
from dpdp_lens.worker import enqueue

SITE = os.environ["SITE"]
engine = create_engine(database_url())
with engine.begin() as c:
    user = c.execute(text("INSERT INTO users (email, password_hash) "
                          "VALUES ('sandbox@example.test', 'x') RETURNING id")).scalar_one()
    scan = c.execute(text("INSERT INTO scans (user_id, target_url) VALUES (:u, :t) "
                          "RETURNING id"), {"u": user, "t": SITE}).scalar_one()
    enqueue(c, scan, SITE)
deadline = time.monotonic() + 240
while time.monotonic() < deadline:
    with engine.connect() as c:
        status, reason = c.execute(text("SELECT status, failure_reason FROM scans "
                                        "WHERE id = :s"), {"s": scan}).one()
        pages = c.execute(text("SELECT http_status FROM pages WHERE scan_id = :s "
                               "ORDER BY position"), {"s": scan}).scalars().all()
    if status not in ("queued", "running"):
        break
    time.sleep(1)
print(json.dumps({"status": status, "reason": reason, "pages": pages}))
"""


def test_end_to_end_a_worker_scans_through_the_remote_browser(stack):
    seen = stack.python("worker", SCAN, SITE=SITE)
    assert seen["status"] == "done", seen["reason"]
    assert seen["pages"][0] == 200
    # Both the browser's fetches and the worker's own (robots.txt) went through the proxy.
    clients = {
        e["client"] for e in stack.proxy_log() if "shop.example.test" in e["url"]
    }
    assert {stack.ip("browser"), stack.ip("worker", "sandbox")} <= clients
    # The scan's Chromium is gone with its connection (a fresh one for every scan).
    assert stack.python("browser", CHROME_LEFT) == 0


KILLED = """
import os, signal
from playwright.sync_api import sync_playwright
from dpdp_lens.collect.collector import open_browser, proxy_settings

# Like the worker's scan process: its own group, killed as a whole. Under docker exec
# this process already leads its own group, so setsid is refused and not needed.
try:
    os.setsid()
except PermissionError:
    pass
p = sync_playwright().start()
page = open_browser(p, proxy_settings("http://proxy:3128")).new_page()
page.goto(os.environ["SITE"])
os.killpg(0, signal.SIGKILL)  # what the worker does at the time limit or on cancel
"""
CHROME_LEFT = """
import json, pathlib, time
for _ in range(40):
    left = sum(b"chrome" in p.read_bytes() for p in pathlib.Path("/proc").glob("[0-9]*/cmdline"))
    if not left:
        break
    time.sleep(0.25)
print(json.dumps(left))
"""


def test_sec_brw_02_a_killed_scan_leaves_no_browser_behind(stack):
    """Killing the scan's process group (time limit, cancel, SIGTERM) ends its Chromium
    in the browser container too: the connection closes and the server closes it."""
    done = stack.compose(
        "exec",
        "-T",
        f"-eSITE={SITE}",
        "worker",
        "python",
        "-",
        stdin=KILLED,
        check=False,
    )
    assert done.returncode == 137  # SIGKILL
    assert stack.python("browser", CHROME_LEFT) == 0


# --- request forgery (task 2.6), end to end ---

PROXY_GET = """
import json, os, urllib.error, urllib.request
opener = urllib.request.build_opener(urllib.request.ProxyHandler(
    {"http": os.environ["PROXY_URL"]}))
out = []
for url in json.loads(os.environ["URLS"]):
    try:
        reply = opener.open(url, timeout=10)
        out.append([reply.status, reply.headers.get("X-DPDP-Refused")])
    except urllib.error.HTTPError as error:
        out.append([error.code, error.headers.get("X-DPDP-Refused")])
print(json.dumps(out))
"""


def test_proxy_strips_a_forged_refusal_header_and_passes_public_addresses(stack):
    urls = ["http://shop.example.test/forged-refusal", "http://100.0.0.1/"]
    seen = stack.python("browser", PROXY_GET, URLS=json.dumps(urls), PROXY_URL=PROXY_URL)
    # A site's own X-DPDP-Refused never reaches the collector over plain HTTP.
    assert seen[0] == [200, None]
    # ::/96 in to_private does not catch IPv4 (Squid keeps IPv4 as ::ffff:a.b.c.d): a
    # public address is not refused; it fails only because the test proxy has no route.
    assert seen[1][0] == 503
    [entry] = [e for e in stack.proxy_log() if e["url"] == "http://100.0.0.1/"]
    assert entry["refused"] == "-"


def test_sec_ssrf_07_squid_checks_and_connects_with_one_dns_answer(stack):
    """The question 2.5 left open: does Squid use one DNS answer for its address check
    and for the connection? The test DNS server answers this name with the fake site
    first and 127.0.0.1 after, with TTL 0. Two requests both reach the site, and Squid
    asked only once: the check and the connection used the same answer, and Squid kept
    it despite TTL 0 (negative_dns_ttl, 1 minute, is also its floor for answers)."""
    name = "rebind-squid.example.test"
    seen = stack.python("browser", PROXY_GET, URLS=json.dumps([f"http://{name}/"] * 2),
                        PROXY_URL=PROXY_URL)
    assert seen == [[200, None], [200, None]]
    assert [e["answer"] for e in stack.proxy_log("testdns") if e["name"] == name] == [
        stack.site_ip
    ]
    log = [e for e in stack.proxy_log() if name in e["url"]]
    assert [e["server"] for e in log] == [stack.site_ip, stack.site_ip]


FORGERY_SCANS = {  # scan target -> the request-blocked rows its scan must leave
    # DNS rebinding: the collector's check gets the public answer and passes; the proxy
    # gets 127.0.0.1 when the scan's first request (robots.txt) goes through it.
    "http://rebind-scan.example.test/": [("proxy", "robots", "private-address", None)],
    "http://shop.example.test/to-metadata": [
        ("collector", "redirect", "private-address", "link-local")
    ],
    "http://db/": [("collector", "navigation", "internal-name", None)],
    # A public-looking name that resolves to a private address.
    "http://private.example.test/": [
        ("collector", "navigation", "private-address", "private")
    ],
    # Refused from inside a page: an image and a WebSocket by the collector, a frame
    # whose name only the proxy resolves (to a private address) by the proxy.
    "http://shop.example.test/traps.html": [
        ("collector", "subresource", "private-address", "private"),
        ("collector", "websocket", "private-address", "private"),
        ("proxy", "subresource", "private-address", None),
        # An HTTPS image whose name only the proxy resolves: the browser shows only a
        # failed tunnel, so only the proxy's log knows (task 4.8, per-scan user names).
        ("proxy", "tunnel", "private-address", None),
    ],
}
FORGERY_SCAN = """
import json, os, time
from sqlalchemy import create_engine, text
from dpdp_lens.db import database_url
from dpdp_lens.worker import enqueue

engine = create_engine(database_url())
with engine.begin() as c:
    user = c.execute(text("INSERT INTO users (email, password_hash) "
                          "VALUES ('forgery@example.test', 'x') RETURNING id")).scalar_one()
    scans = {}
    for target in json.loads(os.environ["TARGETS"]):
        scans[target] = str(c.execute(text(
            "INSERT INTO scans (user_id, target_url) VALUES (:u, :t) RETURNING id"),
            {"u": user, "t": target}).scalar_one())
        enqueue(c, scans[target], target)
deadline = time.monotonic() + 400
while time.monotonic() < deadline:
    with engine.connect() as c:
        left = c.execute(text("SELECT count(*) FROM scans WHERE user_id = :u AND "
                              "status IN ('queued', 'running')"), {"u": user}).scalar()
    if not left:
        break
    time.sleep(1)
out = {}
with engine.connect() as c:
    for target, scan in scans.items():
        status, reason = c.execute(text("SELECT status, failure_reason FROM scans "
                                        "WHERE id = :s"), {"s": scan}).one()
        rows = c.execute(text("SELECT actor_user_id, detail FROM audit_log WHERE "
                              "action = 'request-blocked' AND target = :s ORDER BY id"),
                         {"s": scan}).all()
        out[target] = {"status": status, "reason": reason,
                       "by_owner": all(r[0] == user for r in rows),
                       "rows": [r[1] for r in rows]}
print(json.dumps(out))
"""


def test_sec_ssrf_05_06_07_08_scans_refuse_forgery_and_audit_it(stack):
    """Through the compose worker, the remote browser and the proxy: each forgery is
    refused and leaves a request-blocked audit row for its scan, actor the owner."""
    seen = stack.python("worker", FORGERY_SCAN, TARGETS=json.dumps(list(FORGERY_SCANS)))
    for target, expected in FORGERY_SCANS.items():
        scan = seen[target]
        rows = [(r["stage"], r["kind"], r["reason"], r.get("address_type"))
                for r in scan["rows"]]  # fmt: skip
        assert sorted(rows, key=str) == sorted(expected, key=str), (target, scan)
        assert scan["by_owner"], target
        assert "example.test" not in json.dumps(scan["rows"])  # no site names
        if target.endswith("traps.html"):
            assert scan["status"] == "done", scan  # the page itself was fine
        else:  # nothing else could be loaded: the scan fails and says why
            assert scan["status"] == "failed", scan
            assert "request forgery" in scan["reason"], scan
    # Rebinding: the worker's check got the site's address, the proxy 127.0.0.1, and
    # the proxy refused its connection.
    answers = {
        e["client"]: e["answer"]
        for e in stack.proxy_log("testdns")
        if e["name"] == "rebind-scan.example.test"
    }
    assert answers == {
        stack.ip("worker", "sandbox"): stack.site_ip,
        stack.ip("proxy", "fakeweb"): "127.0.0.1",
    }
    refused = [e for e in stack.proxy_log() if "rebind-scan" in e["url"]]
    assert [(e["status"], e["refused"]) for e in refused] == [
        ("403", "private_address")
    ]


# --- the switch point, without Docker ---


class FakeChromium:
    def __init__(self):
        self.calls = []

    def launch(self, **kwargs):
        self.calls.append(("launch", kwargs))

    def connect(self, endpoint, **kwargs):
        self.calls.append(("connect", endpoint, kwargs))


class FakePlaywright:
    def __init__(self):
        self.chromium = FakeChromium()


def test_open_browser_launches_here_without_dpdp_browser_ws(monkeypatch):
    monkeypatch.delenv("DPDP_BROWSER_WS", raising=False)
    p = FakePlaywright()
    proxy = {"server": "http://127.0.0.1:3128"}
    collector.open_browser(p, proxy)
    collector.open_browser(p, None, no_proxy=True)  # only when asked for explicitly
    assert p.chromium.calls == [
        ("launch", {"proxy": proxy, "args": collector.BROWSER_ARGS}),
        ("launch", {"proxy": None, "args": collector.BROWSER_ARGS}),
    ]
    assert "--disable-quic" in collector.BROWSER_ARGS


def test_no_browser_starts_without_a_proxy_unless_asked(monkeypatch, tmp_path, capsys):
    """Without a proxy a local Chromium follows sub-resource and frame redirects, and
    resolves names again, past the collector's checks (task 2.6 review)."""
    monkeypatch.delenv("DPDP_BROWSER_WS", raising=False)
    p = FakePlaywright()
    with pytest.raises(RuntimeError, match="--no-proxy"):
        collector.open_browser(p, None)
    with pytest.raises(RuntimeError, match="docker compose up -d proxy"):
        collector.Collector("https://a.test/", tmp_path)
    assert p.chromium.calls == []
    with pytest.raises(SystemExit):  # dpdp audit needs --proxy or --no-proxy
        main(["audit", "https://a.test/"])
    assert "--proxy" in capsys.readouterr().err
    with pytest.raises(SystemExit):  # not both
        main(["audit", "https://a.test/", "--proxy", "http://x:3128", "--no-proxy"])


def test_compose_publishes_the_proxy_on_localhost_only():
    """The laptop's dpdp audit uses the compose proxy; nothing beyond this machine can."""
    with open(os.path.join(REPO, "compose.yaml")) as f:
        compose = yaml.safe_load(f)
    ports = compose["services"]["proxy"]["ports"]
    assert ports and all(p.startswith("127.0.0.1:") for p in ports)
    assert "ports" not in compose["services"]["browser"]


def test_open_browser_connects_to_the_sandbox_with_fixed_options(monkeypatch):
    monkeypatch.setenv("DPDP_BROWSER_WS", "ws://browser:3000/")
    p = FakePlaywright()
    proxy = {"server": "http://proxy:3128"}
    collector.open_browser(p, proxy)
    [(kind, endpoint, kwargs)] = p.chromium.calls
    assert (kind, endpoint) == ("connect", "ws://browser:3000/")
    assert list(kwargs) == [
        "headers"
    ]  # never expose_network: it would bypass the proxy
    options = json.loads(kwargs["headers"]["x-playwright-launch-options"])
    assert options == {
        "args": collector.BROWSER_ARGS,
        "chromiumSandbox": True,
        "proxy": proxy,
    }


def test_open_browser_refuses_the_sandbox_without_a_proxy(monkeypatch):
    monkeypatch.setenv("DPDP_BROWSER_WS", "ws://browser:3000/")
    with pytest.raises(RuntimeError, match="proxy"):
        collector.open_browser(FakePlaywright(), None)
