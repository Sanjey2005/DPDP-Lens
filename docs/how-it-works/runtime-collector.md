# Runtime collector (task 1.3)

Files: `dpdp_lens/collect/collector.py`, `dpdp_lens/collect/robots.py`, CLI `dpdp collect`, tests `tests/test_collector.py`, `tests/test_robots.py`.

## What it does

It opens a site's home page in a real browser (Chromium, through Playwright) the way a first-time visitor would, records what the browser does, and writes a scan folder:

```
<scan folder>/
  runtime.json    status, robots result, every page load and redirect hop, every request,
                  cookie names and flags, popups/dialogs/downloads refused, notes
  actions.json    the scanner's own log: each robots check, load, refusal, click, stop
  facts.json      the facts (runtime block); trackers are named by trackers.py
  evidence/<sha256>.png|html|txt   screenshot, page HTML, page text (named by content hash)
```

```bash
uv run dpdp collect https://example.in --out evidence/scans/x
```

## The one gate

Every page load, in every visit, passes one function (`Visit._gate`) **before** anything is fetched. It refuses the load, or ends the scan, unless all of these hold:

| Rule (masterplan 8.2) | How |
|---|---|
| robots.txt | Fetched once per origin with our user agent, only after the budget and gap checks pass, and for at most 8 origins. 4xx = no rules; 5xx or unreachable = everything disallowed. Matched as RFC 9309 says (`robots.py`): groups for `DPDP-Lens` merged (else the `*` groups), longest rule wins, `Allow` wins a tie, `*` and `$` wildcards. Python's `urllib.robotparser` does none of these. If nothing has been shown yet the scan ends as `robots`. |
| at most 8 page loads | A counter. Redirect hops and pages a script navigates to all count. Later loads are refused and logged. |
| 3 s between loads | The gate sleeps until 3 s after the previous load. |
| 5-minute limit | Checked before each load; every browser timeout is cut to the time left. A watchdog timer also kills the Playwright driver and browser processes at the deadline, because a page running `while(true){}` can hang `page.title()` for ever. Ends as `failed: time`. |
| deny list | Domains in `data/deny-list.txt` (not in git; `#` comments; a domain also covers its subdomains) end the scan as `denied` before any request. The collector reads the file itself when no list is passed, so no caller can skip it (`dpdp_lens/denylist.py`, shared with the API). |
| request forgery (task 2.6) | Every page load and redirect hop, robots.txt and its redirects, every sub-resource and WebSocket: no private or internal address, name or port (`screen`, with `urlcheck.py`). A refusal, or the proxy's, goes to `blocked.jsonl` and from there to the audit log; a refused first page ends the scan as `failed: request forgery`. See `request-forgery.md`. |
| no form submit | A navigation that is not a GET is never sent, in the page or in any iframe. |
| documents over 10 MB | Refused by their declared size before the browser sees them (see limits below). |

**Iframes.** An iframe document is part of the page that embeds it, like an image: it does not count toward the 8 loads, but it must be a GET and a visit gets at most 20 of them, so a page cannot reload frames for ever. **Prefetch** requests (`Sec-Purpose: prefetch`, e.g. `<link rel=prefetch>`) are aborted. **Speculation rules** (`<script type="speculationrules">`, `Speculation-Rules` header) are neutralised: stripped from every document the gate serves, and refused by an init script when a page script sets that script type. On the pinned Chromium some speculative requests never reach Playwright, the feature switches tried did not stop them, and adding `--disable-features` would replace Playwright's own list (all checked).

**Redirects.** A browser follows redirects by itself, and Playwright's interception sees only the first URL. So the gate fetches with redirects switched off; if the answer is a 3xx it hands the browser an empty 3xx and the visit loads the next hop itself, through the gate again. A redirect loop therefore costs at most six counted, spaced loads and ends as `failed: redirects`.

**Only two interactions exist.** `follow_link` accepts only an `<a href>` to an http(s) page and loads it through the gate. `click_consent` accepts only a button-like element, not a submit control in a form, whose text is consent wording ("Accept all", "Reject", "Manage choices", Hindi equivalents). It must also be given the banner container (`banner=` a Locator, ElementHandle or selector, not `body`), sit inside it, not belong to a form as a submit/reset control (`e.form`, so `<button form="x">` counts), and carry no danger word (buy, pay, order, delete, account, sign in, subscribe, card…). There is no type, fill, press or submit call anywhere. Task 1.5 uses `click_consent`; task 1.6 loads its extra pages with `visit` (see `pages-forms-transport.md`).

## Other protections

- **Fresh browser context per visit**, fresh browser process per scan, started only by `open_browser`; with `DPDP_BROWSER_WS` set (the compose workers) that is a fresh Chromium in the sandboxed browser container, driven remotely ([sandbox.md](sandbox.md)). Downloads off; service workers blocked; no permissions granted; dialogs dismissed; popups refused and closed; WebRTC may use no UDP outside the proxy (`--force-webrtc-ip-handling-policy=disable_non_proxied_udp`), so a page finds no candidate address; QUIC is off (`--disable-quic`), so all traffic is TCP to the proxy.
- **Honest user agent**: the browser's real string plus `DPDP-Lens/<version> (+https://github.com/Sanjey2005/DPDP-Lens; academic research)`. A 401/403/429 or a challenge page ends the scan as `blocked`; it is never retried or worked around.
- **A memory-eating page** crashes its tab fast (the JS heap is capped at 512 MB) and the scan ends as `failed: resource`.
- **Caps**: requests recorded per visit (1000), URL length, text size, 10 MB per file and per document, 50 MB per scan (`failed: evidence size`), 5000 entries in `actions.json` and in each visit's events. Each cap leaves a note.
- **No personal data kept**: cookie values are never copied (name, domain, path, flags, expiry only), and any value of 8 or more characters that a page writes into its own HTML or text is replaced by `[cookie value]` before saving. Query-string values, bare query tokens and `user:password@` are dropped from every recorded URL, including URLs inside error messages (the keys stay, e.g. `collect?page=`). No headers or bodies are stored.
- **Browser-internal traffic** (Chromium's own update or account calls) is not page traffic, so Playwright never reports it and it never reaches the evidence.
- **Only this package imports a browser or HTTP client.** A test reads the import graph and fails otherwise (SEC-SCAN-08).

## How the tests stay fast and offline

All tests use the fake sites through the local proxy (`tests/fakesites/`). Time is injected: a fake clock moves only when the collector sleeps, so the 3-second gap is checked exactly without waiting. Security test IDs (`SEC-SCAN-01` to `10`, `SEC-BRW-03` to `08`, `SEC-EVID-01` to `03`, `SEC-AUDIT-03`) are in the test names.

## How to explain it

"Every page the tool loads goes through one checkpoint. Before anything is fetched, it checks robots.txt, the 8-page budget, the 3-second gap and the 5-minute clock. Redirects are followed one hop at a time through the same checkpoint, so they count too. The tool can only follow ordinary links and press consent buttons, it never types, and it writes down everything it did so a reviewer can check."

## Limits and open points

- First-party vs third-party compares registrable domains by the Public Suffix List ([trackers.md](trackers.md)).
- A document fetched by the gate is fetched by Playwright's own HTTP client, then shown in the browser. It goes through the same proxy and user agent. That client sends plain `http://` through the proxy as a `CONNECT` tunnel to port 80, so the egress proxy allows `CONNECT` to port 80 as well as 443 ([sandbox.md](sandbox.md)). In the sandbox this fetch runs in the browser container's Playwright server, robots.txt in the worker; both go through the proxy.
- A PDF or other non-HTML document is treated as a download and refused. A privacy policy published only as a PDF needs handling in 1.6.
- Which third parties are trackers, and which cookies track, is decided by [trackers.md](trackers.md).
- Playwright reads a whole reply into memory before we can measure it. A declared size over the cap is refused unread; a chunked reply is measured after the fact. The egress proxy caps plain-HTTP replies at 50 MB; inside an HTTPS tunnel it cannot see the reply, so there only these caps hold.
- The watchdog finds the driver through `/proc` (Linux) and assumes one scan per process. Elsewhere only the soft deadline holds.
- The speculation-rules init script can be got around by a script that builds the element through `document.write` or `createContextualFragment`; the egress proxy is the backstop.
- Short cookie values (under 8 characters) are not redacted from saved HTML: they identify nobody, and replacing them would garble the page.
