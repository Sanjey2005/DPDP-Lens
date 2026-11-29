# Runtime collector (task 1.3)

Files: `dpdp_lens/collect/collector.py`, CLI `dpdp collect`, tests `tests/test_collector.py`.

## What it does

It opens a site's home page in a real browser (Chromium, through Playwright) the way a first-time visitor would, records what the browser does, and writes a scan folder:

```
<scan folder>/
  runtime.json    status, robots result, every page load and redirect hop, every request,
                  cookie names and flags, popups/dialogs/downloads refused, notes
  actions.json    the scanner's own log: each robots check, load, refusal, click, stop
  facts.json      the 1.1 facts (runtime block); trackers stay "could not tell" until 1.4
  evidence/<sha256>.png|html|txt   screenshot, page HTML, page text (named by content hash)
```

```bash
uv run dpdp collect https://example.in --out evidence/scans/x
```

## The one gate

Every page load, in every visit, passes one function (`Visit._gate`) **before** anything is fetched. It refuses the load, or ends the scan, unless all of these hold:

| Rule (masterplan 8.2) | How |
|---|---|
| robots.txt | Fetched once per origin with our user agent. 4xx = no rules; 5xx or unreachable = everything disallowed (RFC 9309). If nothing has been shown yet the scan ends as `robots`. |
| at most 8 page loads | A counter. Redirect hops and pages a script navigates to all count. Later loads are refused and logged. |
| 3 s between loads | The gate sleeps until 3 s after the previous load. |
| 5-minute limit | Checked before each load; every browser timeout is cut to the time left. Ends as `failed: time`. |
| deny list | Domains in `data/deny-list.txt` (not in git) end the scan as `denied` before any request. |
| no form submit | A navigation that is not a GET is never sent. |

**Redirects.** A browser follows redirects by itself, and Playwright's interception sees only the first URL. So the gate fetches with redirects switched off; if the answer is a 3xx it hands the browser an empty 3xx and the visit loads the next hop itself, through the gate again. A redirect loop therefore costs at most six counted, spaced loads and ends as `failed: redirects`.

**Only two interactions exist.** `follow_link` accepts only an `<a href>` to an http(s) page and loads it through the gate. `click_consent` accepts only a button-like element, not a submit control in a form, whose text is consent wording ("Accept all", "Reject", "Manage choices", Hindi equivalents). There is no type, fill, press or submit call anywhere. Task 1.5 uses `click_consent`. Task 1.6 loads its extra pages with `visit` (see `pages-forms-transport.md`).

## Other protections

- **Fresh browser context per visit**, fresh browser process per scan. Downloads off; service workers blocked; no permissions granted; dialogs dismissed; popups refused and closed.
- **Honest user agent**: the browser's real string plus `DPDP-Lens/<version> (+https://github.com/Sanjey2005/DPDP-Lens; academic research)`. A 401/403/429 or a challenge page ends the scan as `blocked`; it is never retried or worked around.
- **A memory-eating page** crashes its tab fast (the JS heap is capped at 512 MB) and the scan ends as `failed: resource`.
- **Caps**: requests recorded per visit (1000), URL length, text size, 10 MB per file, 50 MB per scan (`failed: evidence size`). Each cap leaves a note.
- **No personal data kept**: cookie values are never copied (name, domain, path, flags, expiry only); query-string values are dropped from every recorded URL (the keys stay, e.g. `collect?page=`); no headers or bodies are stored.
- **Browser-internal traffic** (Chromium's own update or account calls) is not page traffic, so Playwright never reports it and it never reaches the evidence.
- **Only this package imports a browser or HTTP client.** A test reads the import graph and fails otherwise (SEC-SCAN-08).

## How the tests stay fast and offline

All tests use the fake sites through the local proxy (`tests/fakesites/`). Time is injected: a fake clock moves only when the collector sleeps, so the 3-second gap is checked exactly without waiting. Security test IDs (`SEC-SCAN-01` to `10`, `SEC-BRW-03` to `08`, `SEC-EVID-01` to `03`, `SEC-AUDIT-03`) are in the test names.

## How to explain it

"Every page the tool loads goes through one checkpoint. Before anything is fetched, it checks robots.txt, the 8-page budget, the 3-second gap and the 5-minute clock. Redirects are followed one hop at a time through the same checkpoint, so they count too. The tool can only follow ordinary links and press consent buttons, it never types, and it writes down everything it did so a reviewer can check."

## Limits and open points

- First-party vs third-party uses a short list of two-part suffixes (`gov.in`, `co.in`, ...), not the full Public Suffix List.
- A document fetched by the gate is fetched by Playwright's own HTTP client, then shown in the browser. It goes through the same proxy and user agent. That client sends plain `http://` through the proxy as a `CONNECT` tunnel to port 80, so the egress proxy (task 2.6) must allow `CONNECT` to port 80 (Squid's default allows only 443).
- A PDF or other non-HTML document is treated as a download and refused. A privacy policy published only as a PDF needs handling in 1.6.
- Which third parties are trackers, and which cookies track, is task 1.4.
