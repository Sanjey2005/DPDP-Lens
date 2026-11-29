"""A fake internet on 127.0.0.1: one HTTP proxy that serves every fake site and tracker.

Point a client at ``FakeWeb().proxy_url`` and it can reach ``http(s)://<site>.test/`` and
the tracker hosts in ``trackers.yaml``. Nothing is ever forwarded: an unknown host gets
502, and a request that does not come through the proxy gets 400. HTTPS uses a throwaway
certificate made at start-up, so clients must ignore certificate errors
(Playwright: ``ignore_https_errors=True``). Docs: docs/fake-sites.md.
"""

import functools
import mimetypes
import ssl
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).parent
SHARED = ROOT / "sites/_shared"
# Every cookie the fake web sets holds this, so a later test can search evidence for it.
COOKIE_SENTINEL = "fake-cookie-value-do-not-store"
ALWAYS_SHARED = ("robots.txt", "consent.js")


def load_sites() -> dict:
    return yaml.safe_load((ROOT / "sites.yaml").read_text(encoding="utf-8"))["sites"]


def load_trackers() -> dict:
    return yaml.safe_load((ROOT / "trackers.yaml").read_text(encoding="utf-8"))[
        "trackers"
    ]


@functools.cache
def tls_context() -> ssl.SSLContext:
    """A server context with a fresh self-signed certificate. No key is kept in git."""
    with tempfile.TemporaryDirectory() as tmp:
        key, cert = f"{tmp}/key.pem", f"{tmp}/cert.pem"
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt",
             "ec_paramgen_curve:prime256v1", "-nodes", "-days", "2",
             "-subj", "/CN=fake.test", "-keyout", key, "-out", cert],
            check=True,
            capture_output=True,
        )  # fmt: skip
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
    return context


@dataclass
class Hit:
    method: str
    scheme: str
    host: str
    path: str
    body_bytes: int
    user_agent: str


class Handler(BaseHTTPRequestHandler):
    timeout = 10
    tunnel_host = None  # set once a CONNECT tunnel is open
    tunnel_scheme = "https"

    def log_message(self, *args):
        pass

    def finish(self):
        super().finish()
        if self.tunnel_host:  # the server only closes the unwrapped socket
            self.connection.close()

    def do_CONNECT(self):
        host, port = self.path.rsplit(":", 1)
        web = self.server.web
        plain = port == "80"  # Playwright's own HTTP client tunnels http:// too
        known = host in web.tracker_hosts or (
            host in web.site_hosts
            and (plain or web.site_hosts[host][1].get("https", True))
        )
        if not known:
            self.send_error(502, "no such fake host")
            return
        self.send_response(200, "Connection established")
        self.end_headers()
        if plain:
            self.tunnel_scheme = "http"
        else:
            self.connection = tls_context().wrap_socket(
                self.connection, server_side=True
            )
        self.rfile = self.connection.makefile("rb")
        self.wfile = self.connection.makefile("wb", buffering=0)
        self.tunnel_host = host
        self.close_connection = False  # now read the request inside the tunnel

    def serve(self):
        if self.tunnel_host:
            scheme, host, path = (
                self.tunnel_scheme,
                self.tunnel_host,
                urlsplit(self.path).path,
            )
        else:
            url = urlsplit(self.path)
            scheme, host, path = url.scheme, url.hostname, url.path or "/"
            if scheme != "http" or not host:
                self.send_error(400, "this server is a proxy")
                return
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        web = self.server.web
        agent = self.headers.get("User-Agent", "")
        web.log.append(Hit(self.command, scheme, host, path, length, agent))
        if host in web.tracker_hosts:
            self.serve_tracker(web.tracker_hosts[host], path)
        elif host in web.site_hosts:
            self.serve_site(scheme, host, path, *web.site_hosts[host])
        else:
            self.send_error(502, "no such fake host")

    do_GET = do_POST = do_HEAD = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = serve

    def serve_tracker(self, alias, path):
        if path.endswith(".js"):
            body = (ROOT / f"sites/_trackers/{alias}.js").read_text(encoding="utf-8")
            self.reply(200, self.fill(body), "text/javascript")
        else:
            cookie = f"{alias}_id={COOKIE_SENTINEL}; Path=/; Secure; SameSite=None"
            self.reply(200, b"", "image/gif", [("Set-Cookie", cookie)])

    def serve_site(self, scheme, host, path, name, site):
        https = site.get("https", True)
        if https and scheme == "http":
            self.reply(301, b"", headers=[("Location", f"https://{host}{path}")])
            return
        route = site.get("routes", {}).get(path, {})
        headers = list(route.get("headers", {}).items())
        if scheme == "https" and site.get("hsts", True):
            headers.append(("Strict-Transport-Security", "max-age=31536000"))
        if path == "/":
            headers += [
                ("Set-Cookie", cookie.replace("{value}", COOKIE_SENTINEL))
                for cookie in site.get("cookies", [])
            ]
        status = route.get("status", 200)
        if "size" in route:
            self.reply(status, b"x" * route["size"], "text/plain", headers)
        elif "body" in route:
            self.reply(status, route["body"], None, headers)
        elif (file := self.find(name, site, route.get("file", path))) is not None:
            kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            switch = '<a href="/privacy-hi" hreflang="hi" lang="hi">हिन्दी में पढ़ें</a>'
            if "privacy-hi.html" not in site.get("shared", []):
                switch = ""
            text = self.fill(file.read_text("utf-8")).replace("{{hindi}}", switch)
            self.reply(status, text, kind, headers)
        else:
            self.reply(status if status != 200 else 404, b"", "text/plain", headers)

    def find(self, name, site, path):
        """The site's own file, or a shared one the site is allowed to use."""
        wanted = path.strip("/") or "index.html"
        if "/" in wanted or wanted.startswith("."):
            return None
        for candidate in (wanted, f"{wanted}.html"):
            versions = self.server.web.versions
            folder = (
                ROOT / "versions" / versions[name]
                if name in versions
                else ROOT / "sites" / name
            )
            own = folder / candidate
            if own.is_file():
                return own
            if candidate in (*ALWAYS_SHARED, *site.get("shared", [])):
                return SHARED / candidate
        return None

    def fill(self, text):
        for host, alias in self.server.web.tracker_hosts.items():
            text = text.replace(f"{{{{{alias}}}}}", host)
        return text

    def reply(self, status, body, kind=None, headers=()):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        if kind:
            charset = "; charset=utf-8" if kind.startswith("text/") else ""
            self.send_header("Content-Type", kind + charset)
        for key, value in headers:
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass  # a client that hangs up mid-reply is normal for the hostile sites


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


@dataclass
class Reply:
    status: int
    headers: object  # http.client.HTTPMessage
    body: bytes


class FakeWeb:
    """Context manager running the fake web in a thread. ``log`` lists every request."""

    def __init__(self):
        self.log: list[Hit] = []
        self.site_hosts = {f"{n}.test": (n, s) for n, s in load_sites().items()}
        self.tracker_hosts = {t["host"]: a for a, t in load_trackers().items()}
        # Site name -> a folder under versions/ served instead of sites/<name>/, so one
        # address can change between two scans (task 3.3). Set it between scans.
        self.versions: dict[str, str] = {}

    def __enter__(self):
        tls_context()
        self.server = Server(("127.0.0.1", 0), Handler)
        self.server.web = self
        self.proxy_url = f"http://127.0.0.1:{self.server.server_port}"
        serve = functools.partial(self.server.serve_forever, poll_interval=0.02)
        threading.Thread(target=serve, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    # A small client for tests. It follows no redirects.

    def _open(self, request):
        unverified = ssl._create_unverified_context()  # our own throwaway certificate
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler(
                {"http": self.proxy_url, "https": self.proxy_url}
            ),
            urllib.request.HTTPSHandler(context=unverified),
            NoRedirect,
        )
        try:
            with opener.open(request, timeout=10) as reply:
                return Reply(reply.status, reply.headers, reply.read())
        except urllib.error.HTTPError as error:
            return Reply(error.code, error.headers, error.read())

    def get(self, url):
        return self._open(urllib.request.Request(url))

    def post(self, url, data: bytes):
        return self._open(urllib.request.Request(url, data=data, method="POST"))
