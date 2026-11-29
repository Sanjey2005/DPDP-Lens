# Request forgery: URL checks at the API, the collector and the proxy (task 2.6)

Files: `dpdp_lens/collect/urlcheck.py` (the checks), the calls in `dpdp_lens/api/__init__.py` (submission) and `dpdp_lens/collect/collector.py` (`screen`, `blocked`, `proxy_refused`), `_audit_blocked` in `dpdp_lens/worker.py`, the refusal header in `deploy/squid/squid.conf`. Tests: `tests/test_urlcheck.py`, `tests/test_audit_log.py` (API), `tests/test_worker.py` (audit rows), `tests/test_sandbox.py` (end to end), with `tests/sandbox/fakedns.py` and `tests/sandbox/fakesite.py`. Threat model rows T10 to T18.

## What it does

Request forgery (SSRF) means making our scanner fetch something it should never reach: our own machine (`localhost`), the database, the cloud's metadata service (`169.254.169.254`), the home network. A URL is checked three times, by three parts that do not trust each other:

| Where | When | What it checks | A refusal |
|---|---|---|---|
| API | a scan is submitted | the URL, the port, the host (name or address, in any form), and every address the name resolves to | 400 with a plain message; a `scan-refused` row with the reason |
| Collector | before every page load and every redirect hop it follows; every sub-resource and WebSocket; robots.txt and its redirects | the same (sub-resources: no DNS) | the request is not made; a `request-blocked` row for the scan |
| Proxy (Squid) | every request the browser or the worker makes | the address it actually connects to, after its own DNS lookup | 403; the collector reads the reason and writes the `request-blocked` row |

The proxy is the binding check; the API and the collector refuse early, say why, and do not depend on it. The checks:

- **Scheme and form.** `http` or `https` only (`ws`/`wss` for WebSockets). No user name or password in the URL, no whitespace, `\` or `%` in the host (Python and Chromium read those differently). The canonical URL (no fragment, no default port) is what is stored and scanned.
- **Port.** 80 or 443, as Squid allows. `bad-port`.
- **IP addresses in every form Chromium accepts.** A host that ends in a number is read the way the WHATWG URL standard reads it, which is what Chromium does: `2130706433`, `0x7f000001`, `0177.0.0.1`, `0x7f.1`, `127.1` are all `127.0.0.1`. The canonical URL then holds the standard form, so the collector scans exactly what was checked. IPv6 literals are parsed with `ipaddress`; an IPv4-mapped address (`[::ffff:127.0.0.1]`) is judged as its IPv4 address, as Squid does. A malformed number (`256.1.1.1`, `1.2.3.4.5`) is `bad-url`, as in Chromium.
- **Not public** (`NOT_PUBLIC`): exactly Squid's `to_private` list, and a test compares the two so they cannot drift. IPv4: "this" network, private, carrier-grade NAT, loopback, link-local, IETF, documentation, benchmarking, multicast, reserved. IPv6: `::/96` (unspecified, loopback and the old IPv4-compatible `::127.0.0.1`), NAT64 and 6to4 (both carry an IPv4 address), unique-local, link-local, documentation, multicast. `private-address`, with the kind (`loopback`, `link-local`, `multicast`, `unspecified`, `private`).
- **Internal names**: no dot (every compose service: `db`, `api`, `proxy`), `localhost` and `*.localhost`, `*.internal` (`host.docker.internal`), `*.local`, `*.home.arpa`. `internal-name`.
- **DNS.** The name is resolved and refused if **any** address is not public (an attacker can mix one public and one private answer). At the API a name with no address is refused (`no-address`): it cannot be checked, and it could not be scanned.

## The audit rows

API refusals are `scan-refused` rows: `{"reason": "private-address", "address_type": "loopback"}`. During a scan, the collector writes each refused request to `blocked.jsonl` in the scan folder as it happens (so a killed scan keeps them; at most 100 distinct ones per scan), and the worker turns each into a `request-blocked` row in its own small transaction, whatever the scan's outcome and before that outcome is stored: actor the scan's owner, target the scan id, detail `{reason, stage, kind, address_type}` with `stage` `collector` or `proxy` and `kind` `navigation`, `redirect`, `websocket`, `subresource` or `robots`. The worker writes only these fixed words: never a URL, never a site name. If the scan's first page is refused, the scan fails with `request forgery: <kind> refused: <reason>`; a refused request later on is only that request.

**Proxy refusals reach the log through the collector.** Squid marks the 403 of each refusal with `X-DPDP-Refused: <rule>` (and deletes that header from any website's reply first). The collector reads it in three places: the gate's own fetch of each page and redirect hop, the robots.txt fetch, and the browser's replies (`page.on("response")`). Playwright's own HTTP client tunnels even plain HTTP through the proxy; on a refused tunnel it reads the 403 and then fails with "aborted", and the error's call log lists the 403's headers, so the reason is read from there (`proxy_refusal`). This was chosen over per-scan proxy credentials (Squid logs the user name, and the worker would match its scan): that needs an authentication helper in Squid and a way to bring Squid's log to every worker. The collector already sees every request of its scan, so catching the refusal there is a few lines.

## DNS rebinding

A name can answer "public" to our check and "private" a moment later to the connection. The test DNS server (`tests/sandbox/fakedns.py`, about 60 lines of standard library, never forwards a question) answers `rebind-scan.example.test` with the fake site's address the first time and `127.0.0.1` every time after, with TTL 0. The sandbox test scans it through the compose worker: the collector's check gets the public answer and passes; the first request through the proxy (robots.txt) makes Squid ask, Squid gets `127.0.0.1` and refuses the tunnel (403, `private_address`); the collector reads the refusal; the scan fails as request forgery and the audit log has `{"stage": "proxy", "kind": "robots", "reason": "private-address"}`. So the check before the connection is never the one that is trusted; the proxy's is.

**Squid uses one answer for its check and its connection** (the question 2.5 left open): confirmed. With a name that answers the site first and `127.0.0.1` after (TTL 0), two requests through Squid both reach the site, and the DNS server was asked exactly once. Squid keeps an answer for at least `negative_dns_ttl` (1 minute by default; Squid documents it as the lower limit for positive answers too), even with TTL 0, and both the address check and the connection read that cached answer. Not tested: whether a request whose check runs just before the cached answer expires could connect just after, with a new answer (see limits).

Where the collector asks DNS: at the API (the API container has a resolver) and in `dpdp audit` on a laptop (no proxy), the system resolver. In compose the worker sits on internal networks only, and Docker's DNS does not forward its questions (Docker's release notes; not tested, see `sandbox.md`), so behind the proxy the collector resolves only when `DPDP_DNS_SERVER` names a server (the sandbox tests point it at the test DNS server); otherwise a name is checked by form only and the proxy resolves it. Sub-resources are checked by form only (one DNS question per image would be slow); the proxy resolves them.

## How to explain it

"Someone could ask us to scan `http://localhost` or the cloud's secret metadata address, or a site whose page quietly loads one, or a name that points to our own network. So every address is checked three times: when it is submitted, again by the scanner before every page and redirect, and finally by the proxy, the only way out of the browser's box, which looks at the address it really connects to. We read IP addresses the way Chrome reads them, so tricks like writing 127.0.0.1 as one big number do not work. A name that gives a public address to our check and a private one a moment later is still refused, because the proxy does its own lookup; we test exactly that with a small fake DNS server. Every refusal is written to the audit log with the reason, never the site's name."

## Limits (known, not hidden)

- **Some proxy refusals are seen only in the proxy's log.** A sub-resource whose name resolves to a private address only at the proxy is recorded when the browser hands us the proxy's 403 (a frame, a page). An image or script is blocked by Chromium's own opaque-response rules first, a cross-origin `fetch` fails on CORS, and an HTTPS sub-resource or WebSocket shows only a failed tunnel, which looks the same as an unreachable site; those refusals are in the proxy's log (`refused`) but not in the audit log. Per-scan proxy credentials would close this.
- **A site can fake a proxy refusal for its own requests** by sending `X-DPDP-Refused` over HTTPS (Squid cannot see inside the tunnel to remove it). It only marks its own request refused, with one of our fixed reasons.
- **Squid's cache boundary.** One answer serves both the check and the connection while it is cached (tested); whether a check and its connection can straddle the moment a cached answer expires was not tested. The proxy's own rule still runs on every request.
- Ports 80 and 443 are allowed for both schemes (`http://a.test:443/`), as in Squid.
- The deny list is checked before DNS, so a listed site is refused without a lookup.
- Requests the page makes from a Web Worker or a service worker are not seen by Playwright's WebSocket routing; service workers are blocked, and the proxy checks the rest.
