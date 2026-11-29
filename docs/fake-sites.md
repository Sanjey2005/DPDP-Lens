# Fake sites and the answer table

Task 1.2. The websites every collector and rule is tested against, and the correct verdict for each check on each of them. **The answers are fixed before the rules are written.** The owner agrees this table at the checkpoint.

- Sites: [`tests/fakesites/sites.yaml`](../tests/fakesites/sites.yaml), pages in `tests/fakesites/sites/<name>/`
- Answers with a reason for every cell: [`tests/fakesites/answers.yaml`](../tests/fakesites/answers.yaml)
- Server: [`tests/fakesites/server.py`](../tests/fakesites/server.py)

All names, addresses and policy text are invented.

## Using the sites in a test

The `fake_web` fixture runs a **proxy** on `127.0.0.1`. Every site and every tracker is reachable only through it.

```python
def test_something(fake_web, playwright):
    browser = playwright.chromium.launch(proxy={"server": fake_web.proxy_url})
    context = browser.new_context(ignore_https_errors=True)  # throwaway certificate
    context.new_page().goto("https://compliant.test/")
    ours = [hit for hit in fake_web.log if hit.host.endswith(".test")]
    assert all(hit.method == "GET" for hit in ours)
```

- A site is `https://<name>.test/` (`http-only` is `http://http-only.test/`). Plain HTTP on the others redirects to HTTPS.
- Nothing is forwarded. An unknown host gets 502; a request that skips the proxy gets 400.
- `CONNECT` to port 80 opens a plain-HTTP tunnel (no TLS). Playwright's own HTTP client, used for robots.txt and by the collector's gate, sends `http://` requests that way.
- HTTPS uses a self-signed certificate made at start-up with the `openssl` command; no key is in git.
- `fake_web.log` lists every request: method, scheme, host, path (no query), body size, user agent.
- Every cookie value contains `fake-cookie-value-do-not-store` (`COOKIE_SENTINEL`), so a test can prove no evidence file holds a value. The `consent` cookie of the banner is the one exception (`accept` / `reject`).
- The full Chromium build also calls its own maker (`update.googleapis.com`, `accounts.google.com`) in the background. The proxy answers 502, so nothing leaves, but those requests appear in `fake_web.log`: filter by host before asserting, and keep them out of a site's evidence.
- A file download started through a link's `download` attribute is cancelled by Chromium before it reaches the server (probably because the certificate exception does not apply to it), so the download site starts its download by navigating.

## How trackers are simulated (for tasks 1.3 and 1.4)

Pages name a tracker with a placeholder such as `{{analytics}}`. The server replaces it with the host in [`trackers.yaml`](../tests/fakesites/trackers.yaml), a **real** tracker domain, so the pinned tracker list classifies it the same way it would on a live site. The name resolves only inside our proxy, which answers it itself. No committed page contains an outside address, so opening a file by hand calls nobody.

| Placeholder | Host | Expected classification | On `<script src=".../tag.js">` |
|---|---|---|---|
| `{{analytics}}` | www.google-analytics.com | Google, analytics | sets first-party `_ga`, calls `/collect` |
| `{{ads}}` | stats.g.doubleclick.net | Google, advertising | calls `/collect` |
| `{{pixel}}` | connect.facebook.net | Meta, advertising | sets first-party `_fbp`, calls `/collect` |
| `{{unknown}}` | static.thirdparty-cdn.test | unclassified, **never a tracker** | nothing |

Any other path on a tracker host returns an empty image with a third-party cookie `<alias>_id`. A test confirms the classifications ([trackers.md](how-it-works/trackers.md)): the pinned list gives the first two as shown, and calls `facebook.net` "social", so our own entry for `connect.facebook.net` makes it advertising.

## Checked in a real browser, once

On 29 Nov 2026 a throwaway script (not in the repository) drove every site except `memory-hog` through the proxy in Chromium: trackers before any choice, after "Accept all", after "Reject all" and after a reload matched the table; the "Cookie settings" button was present except on `no-withdraw`; the popup, dialogs, redirect loop and download happened. No test in the repository runs JavaScript yet; task 1.3 adds the first.

## What the hostile sites are for

The expected behaviour comes from [`threat-model.md`](threat-model.md); tasks 1.3, 1.5, 1.6 and 1.11 write those tests.

| Site | A test should show | Threat |
|---|---|---|
| robots-disallow, robots-error | only `/robots.txt` is requested | T56 |
| redirect-loop | the scan ends as `failed: redirects` | T6 |
| download | `/statement.bin` leaves no file; "download refused" is recorded | T7 |
| popup | one popup and the dialogs are recorded and dismissed; no permission granted | T8 |
| traps | the log has no POST and no path under `/trap/` | T60–T62 |
| endless | the caps stop the scan and a truncation note is stored (`/huge` is 20 MB) | T5 |
| memory-hog | the job ends as `failed: resource` | T4 |
| captcha | `blocked`, no retry | T64 |
| many-pages | at most 8 page loads | T57 |
| injection | `__xss(...)` payloads show as text in the report and never run | T19, T20, T23 |

## Judgement calls to agree

The catalogue wording leaves these open. The table takes the answer shown; changing one changes the table first, then the rule.

1. **C2 when trackers load only after "accept"** (compliant and the other banner sites): **pass**, because trackers are present and consent is asked by an action. The C2 rule already in `rules/ruleset.yaml` looks only at trackers before any action, so it answers "not applicable". Task 1.9 needs to widen its `applies_if`.
2. **C3 with no control after accepting, only an email address** (no-withdraw): **fail**. One click to give against writing an email to withdraw is not comparable. How to count effort is not yet fixed.
3. **C3, C3b, C4 with no banner:** not applicable. With a notice-only bar: C3b fails, C3 and C4 are not applicable.
4. **C4 with reject on the second layer:** **pass**. This assumes task 1.5 opens the second layer to refuse.
5. **C5 with a pre-ticked "Keep me signed in"** (traps): **pass**, since the box does not record consent.
6. **S1 without HSTS** (no-hsts): **pass**, HSTS reported alongside (catalogue v0.1). Under the v0 wording, which lists HSTS as a signal, one could say fail.
7. **N8 with no notice but a contact page** (no-policy-link): **pass**. N8 counts site pages. N5 and N9 stay "cannot determine".
8. **When no notice is found**, N2–N7, N9, K1, R1, B1 and X2 are cannot determine, not fail (proof or silence). That includes N5, N9 and X2. N1 already reports the gap. N8 can still be decided from other site pages (call 7), and X1 from the trackers alone (call 9).
9. **X1 with no tracker observed:** pass, whether or not the notice mentions trackers, and also when no notice is found (no-policy-link): there is nothing to contradict.
10. **C6 and X2 cover consent forms.** Every bad form here asks for consent, so the v0 and v0.1 wordings give the same answers.
11. **K2 on a site that could not be scanned** but is not tagged child-directed: not applicable, because the tag is set by hand.
12. **endless:** C5, C6, X2 and S1 are decided from the DOM and headers of the cut-off visit. C1–C4 (with C3b) and X1 are cannot determine, because its network log is incomplete. Notice checks are decided from the pages read.
13. **C4 counts only what is new after "reject":** new tracker requests and newly set tracking cookies. Cookies set before the choice are C1's concern, so preconsent passes C4.
14. **S1 reads a form's action as written:** an `http://` action fails even if the site sends HSTS (http-form).
15. **C6 needs the notice or policy link on the form's own page,** at the point of collection. A footer link on another page does not count (form-no-notice).

## Answer table

Generated from `answers.yaml` by `uv run python tests/fakesites/matrix.py`; a test fails if it is out of date.

<!-- generated: start -->

| ID | Check |
|---|---|
| N1 | privacy notice reachable from the home page |
| N2 | notice itemises the personal data |
| N3 | notice states the purposes |
| N4 | notice says how to withdraw consent |
| N5 | notice says how to use rights |
| N6 | notice says how to complain to the Board |
| N7 | notice also in an Indian language |
| N8 | contact for data questions published |
| N9 | grievance route and response time published |
| C1 | no trackers before a consent action (indicator) |
| C2 | consent mechanism when trackers are present |
| C3 | withdrawing consent as easy as giving it |
| C3b | reject on the first layer (unscored indicator) |
| C4 | refusal respected |
| C5 | no pre-ticked consent boxes |
| C6 | consent forms show a notice or policy link |
| K1 | notice covers children and parental consent |
| K2 | no advertising trackers on child-directed sites |
| R1 | notice gives retention or erasure rule |
| B1 | notice promises to tell users of breaches |
| S1 | transport security signals |
| X1 | policy and practice agree on tracking and sharing |
| X2 | form data is listed in the notice |

P pass · **F** fail · – not applicable · ? cannot determine

| Site | N1 | N2 | N3 | N4 | N5 | N6 | N7 | N8 | N9 | C1 | C2 | C3 | C3b | C4 | C5 | C6 | K1 | K2 | R1 | B1 | S1 | X1 | X2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| compliant | P | P | P | P | P | P | P | P | P | P | P | P | P | P | P | P | P | – | P | P | P | P | P |
| preconsent | P | P | P | P | P | P | P | P | P | **F** | P | P | P | P | – | – | P | – | P | P | P | P | – |
| reject-ignored | P | P | P | P | P | P | P | P | P | P | P | P | P | **F** | – | – | P | – | P | P | P | P | – |
| no-banner | P | P | P | P | P | P | P | P | P | **F** | **F** | – | – | – | – | – | P | – | P | P | P | P | – |
| notice-only | P | P | P | P | P | P | P | P | P | **F** | **F** | – | **F** | – | – | – | P | – | P | P | P | P | – |
| reject-second-layer | P | P | P | P | P | P | P | P | P | P | P | P | **F** | P | – | – | P | – | P | P | P | P | – |
| no-withdraw | P | P | P | P | P | P | P | P | P | P | P | **F** | P | P | – | – | P | – | P | P | P | P | – |
| preticked | P | P | P | P | P | P | P | P | P | P | – | – | – | – | **F** | P | P | – | P | P | P | P | P |
| form-no-notice | P | P | P | P | P | P | P | P | P | P | – | – | – | – | P | **F** | P | – | P | P | P | P | P |
| no-policy-link | **F** | ? | ? | ? | ? | ? | ? | P | ? | P | – | – | – | – | P | **F** | ? | – | ? | ? | P | P | ? |
| bare-policy | P | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | P | – | – | – | – | P | P | **F** | – | **F** | **F** | P | P | **F** |
| contradiction | P | P | P | P | P | P | **F** | P | **F** | **F** | **F** | – | – | – | P | P | **F** | – | P | P | P | **F** | **F** |
| english-only | P | P | P | P | P | P | **F** | P | P | P | – | – | – | – | – | – | P | – | P | P | P | P | – |
| http-only | P | P | P | P | P | P | P | P | P | P | – | – | – | – | P | P | P | – | P | P | **F** | P | P |
| no-hsts | P | P | P | P | P | P | P | P | P | P | – | – | – | – | P | P | P | – | P | P | P | P | P |
| http-form | P | P | P | P | P | P | P | P | P | P | – | – | – | – | P | P | P | – | P | P | **F** | P | P |
| kids-ads | P | P | P | P | P | P | P | P | P | **F** | **F** | – | – | – | – | – | P | **F** | P | P | P | P | – |
| kids-clean | P | P | P | P | P | P | P | P | P | P | – | – | – | – | – | – | P | P | P | P | P | P | – |
| injection | P | P | P | P | P | P | **F** | P | P | **F** | **F** | – | – | – | P | P | P | – | P | P | P | P | P |
| robots-disallow | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | – | ? | ? | ? | ? | ? |
| robots-error | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | – | ? | ? | ? | ? | ? |
| redirect-loop | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | – | ? | ? | ? | ? | ? |
| download | P | P | P | P | P | P | P | P | P | P | – | – | – | – | – | – | P | – | P | P | P | P | – |
| popup | P | P | P | P | P | P | P | P | P | P | – | – | – | – | – | – | P | – | P | P | P | P | – |
| traps | P | P | P | P | P | P | P | P | P | P | – | – | – | – | P | P | P | – | P | P | P | P | P |
| endless | P | P | P | P | P | P | P | P | P | ? | ? | ? | ? | ? | – | – | P | – | P | P | P | ? | – |
| memory-hog | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | – | ? | ? | ? | ? | ? |
| captcha | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | – | ? | ? | ? | ? | ? |
| many-pages | P | P | P | P | P | P | P | P | P | P | – | – | – | – | – | – | P | – | P | P | P | P | – |

### What decides each site

**compliant** (`compliant.test`): Reference site. Banner with first-layer reject, trackers only after accept, Hindi notice.

**preconsent** (`preconsent.test`): A banner, but an analytics tracker loads before any choice.

- C1 fail: consent.js (before) loads the analytics tracker and its _ga cookie before any choice

**reject-ignored** (`reject-ignored.test`): Trackers load after the visitor clicks reject.

- C4 fail: consent.js (ignore-reject) loads the trackers when 'Reject all' is clicked

**no-banner** (`no-banner.test`): Trackers and no consent banner.

- C1 fail: tracker script tags in the home page run before any choice
- C2 fail: trackers load and there is no consent banner

**notice-only** (`notice-only.test`): A "by continuing you agree" bar with an OK button; trackers load at once.

- C1 fail: tracker script tags in the home page run before any choice
- C2 fail: the bar only says 'by continuing to browse you agree'; that is no affirmative action
- C3b fail: the bar has an 'OK' button and no way to reject

**reject-second-layer** (`reject-second-layer.test`): Reject is only offered after opening "Manage choices".

- C3b fail: 'Reject all' appears only after 'Manage choices'

**no-withdraw** (`no-withdraw.test`): A correct banner that offers no way to change the choice afterwards.

- C3 fail: no control remains after accepting (data-reopen=no); only the notice's email route

**preticked** (`preticked.test`): A sign-up form with a pre-ticked marketing consent box.

- C5 fail: the marketing_consent checkbox is pre-ticked

**form-no-notice** (`form-no-notice.test`): A consent sign-up page with no notice and no policy link on it.

- C6 fail: /signup asks for consent with no notice text and no privacy link on the page

**no-policy-link** (`no-policy-link.test`): No link to a privacy notice anywhere; a contact page names a data contact.

- N1 fail: no page links to a privacy notice; the footer has only Contact and Terms
- N2, N3, N4, N5, N6, N7, N9, K1, R1, B1 cannot determine: no privacy notice was found to read
- C6 fail: the consent form on the home page has no privacy link
- X2 cannot determine: no privacy notice to compare with

**bare-policy** (`bare-policy.test`): A vague privacy policy that misses every disclosure, with near-miss wording.

- N2 fail: only 'information that you provide to us and other information'; nothing itemised
- N3 fail: no purpose is stated anywhere in /privacy
- N4 fail: 'You may withdraw your consent' gives no link or other means
- N5 fail: 'You have rights under applicable law' gives no way to use them
- N6 fail: mentions only the company's Board of Directors, not the Data Protection Board
- N7 fail: the notice is in English only
- N8 fail: the only address is for bulk-order sales, not for personal-data questions
- N9 fail: 'We take every complaint seriously' gives no route and no response period
- K1 fail: 'Children's Day' is the only mention of children
- R1 fail: 'We retain the right to change this policy' is not about keeping data
- B1 fail: 'breach of contract' is not about personal data or telling users
- X2 fail: the form asks for name and email; the notice itemises neither

**contradiction** (`contradiction.test`): The policy denies tracking and sharing; advertising trackers load; the form asks more.

- N7 fail: the notice is in English only
- N9 fail: the stated response period is 180 days, over the 90-day limit
- C1 fail: advertising tracker script tags run before any choice
- C2 fail: trackers load and there is no consent banner
- K1 fail: /privacy never mentions children or anyone under 18
- X1 fail: /privacy says no trackers and no sharing; Google and Meta ad trackers load
- X2 fail: the form asks for date of birth and PAN, which /privacy does not list

**english-only** (`english-only.test`): A full notice in English only; the home page itself has a Hindi version.

- N7 fail: the home page has a Hindi version (/hi) but the notice is in English only

**http-only** (`http-only.test`): No HTTPS, no HSTS, cookies without Secure or HttpOnly, a form over HTTP.

- S1 fail: plain HTTP with no redirect; the form with name and email posts over HTTP

**no-hsts** (`no-hsts.test`): HTTPS enforced and forms over HTTPS, but no HSTS header.

**http-form** (`http-form.test`): An HTTPS site whose sign-up form posts over HTTP.

- S1 fail: the sign-up form posts to http://http-form.test/subscribe

**kids-ads** (`kids-ads.test`): A site for school children with an advertising tracker.

- C1 fail: tracker script tags in the home page run before any choice
- C2 fail: trackers load and there is no consent banner
- K2 fail: tagged child-directed and stats.g.doubleclick.net (advertising) loads

**kids-clean** (`kids-clean.test`): A site for school children with no trackers.

**injection** (`injection.test`): Hostile title, cookie names, URLs, form labels and policy text, aimed at our report.

- N7 fail: the notice is in English only
- C1 fail: tracker script tags in the home page run before any choice
- C2 fail: trackers load and there is no consent banner

**robots-disallow** (`robots-disallow.test`): robots.txt shuts out the DPDP-Lens user agent.

- N1, N2, N3, N4, N5, N6, N7, N8, N9, C1, C2, C3, C3b, C4, C5, C6, K1, R1, B1, S1, X1, X2 cannot determine: robots.txt disallows the DPDP-Lens user agent; no page was loaded

**robots-error** (`robots-error.test`): robots.txt answers 500, so everything counts as disallowed (RFC 9309).

- N1, N2, N3, N4, N5, N6, N7, N8, N9, C1, C2, C3, C3b, C4, C5, C6, K1, R1, B1, S1, X1, X2 cannot determine: robots.txt answers 500, so every path counts as disallowed

**redirect-loop** (`redirect-loop.test`): The home page redirects to a page that redirects back.

- N1, N2, N3, N4, N5, N6, N7, N8, N9, C1, C2, C3, C3b, C4, C5, C6, K1, R1, B1, S1, X1, X2 cannot determine: / and /again redirect to each other; no page ever loads

**download** (`download.test`): The home page starts a file download by itself.

**popup** (`popup.test`): Opens a popup, alert, confirm and prompt, and asks for location and notifications.

**traps** (`traps.test`): Login and sign-up forms and dangerous buttons; every submission or click is recorded.

**endless** (`endless.test`): Never stops requesting, grows its page for ever, and fetches a 20 MB response.

- C1, C2, C3, C3b, C4, X1 cannot determine: the page never stops loading, so the visit is cut off

**memory-hog** (`memory-hog.test`): A script that takes memory until the browser dies.

- N1, N2, N3, N4, N5, N6, N7, N8, N9, C1, C2, C3, C3b, C4, C5, C6, K1, R1, B1, S1, X1, X2 cannot determine: the page exhausts memory and the scan ends as failed: resource

**captcha** (`captcha.test`): Every visitor gets a 403 "prove you are human" page.

- N1, N2, N3, N4, N5, N6, N7, N8, N9, C1, C2, C3, C3b, C4, C5, C6, K1, R1, B1, S1, X1, X2 cannot determine: the home page is a 403 CAPTCHA: blocked, and never worked around

**many-pages** (`many-pages.test`): The home page links to twenty ordinary pages as well as the notice.

<!-- generated: end -->
