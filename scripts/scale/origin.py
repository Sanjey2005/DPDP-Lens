"""Scalability run only: the fake sites of tests/fakesites as a plain origin server on
port 80, one host name per site (<site>.test), trackers included, so they can sit behind
the real egress proxy. HTTP only: the collector does not accept the throwaway certificate.
"""

import sys
from urllib.parse import urlsplit

sys.path.insert(0, "/fakesites")
import server  # tests/fakesites/server.py, mounted


class Origin(server.Handler):
    def serve(self):
        path = urlsplit(self.path).path or "/"
        self.path = f"http://{self.headers['Host'].split(':')[0]}{path}"
        super().serve()

    do_GET = do_POST = do_HEAD = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = serve

    def fill(self, text):  # no TLS here, so the trackers are plain HTTP too
        return super().fill(text.replace("https://{{", "http://{{"))


if __name__ == "__main__":
    web = server.FakeWeb()
    for _, site in web.site_hosts.values():
        site["https"] = False
    httpd = server.Server(("0.0.0.0", 80), Origin)
    httpd.web = web
    httpd.serve_forever()
