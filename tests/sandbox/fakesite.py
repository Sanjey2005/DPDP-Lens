"""Sandbox tests only: the fake "public" site. Serves tests/sandbox/site/ on port 80,
plus, for the request-forgery tests (task 2.6), a redirect to the cloud metadata
address and a page that fakes the proxy's refusal header."""

import functools
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

REDIRECTS = {"/to-metadata": "http://169.254.169.254/latest/meta-data/"}


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in REDIRECTS:
            self.send_response(302)
            self.send_header("Location", REDIRECTS[self.path])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/forged-refusal":  # the proxy must remove this header
            self.send_response(200)
            self.send_header("X-DPDP-Refused", "private_address")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        super().do_GET()


if __name__ == "__main__":
    handler = functools.partial(Handler, directory=sys.argv[1])
    ThreadingHTTPServer(("0.0.0.0", 80), handler).serve_forever()
