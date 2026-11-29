# Consent flow (task 1.5)

Files: `dpdp_lens/collect/consent.py`, pinned banner rules `dpdp_lens/collect/cmp_rules.json` (rebuilt by `scripts/pin_cmp_rules.py`), tests `tests/test_consent.py`.

## What it does

It answers the questions behind C1–C4 and C3b: is there a consent banner, can you say no on its first screen, does the site respect "no", and can you change your mind later?

`scan_site(url, out)` (behind `dpdp collect`) runs **three fresh visits** to the home page, each through the one collector (so each is a counted page load, 3 s apart, under robots.txt and the 8-load budget):

| Visit | What it does | Decides |
|---|---|---|
| `no-action` | looks only: finds the banner, screenshots it | C1 (trackers before any choice), banner found, reject on first layer (C3b) |
| `reject` | clicks "reject" on the first layer; if there is none, opens the second layer ("Manage choices") with a consent button and looks again | C4: what is **new** after the click (requests, cookies) |
| `accept` | clicks "accept", then looks for a control that stays ("Cookie settings"), opens it and counts the clicks to reach "reject" | C2 (trackers present), C3 (withdrawal) |

It writes `consent.json` next to `runtime.json` (what was found and clicked in each visit) and adds the `consent` block to `facts.json` through `Collector.blocks`.

## One scan, 8 page loads

`dpdp collect <url>` runs every collector in one scan, in this order (every redirect hop is a load too):

1. **home page, no action**: the consent banner, and the runtime block (C1) from this visit;
2. **task 1.6's pages** (notice, form page, Indian-language notice, HTTP probe, contact, login) with 2 loads held back (`RESERVE`), so the consent visits always get theirs;
3. **reject visit**, 4. **accept visit**, both on the address the home page ended on, so a redirect is not paid twice.

Why this order: the notice decides the most checks (N1–N9, K1, R1, B1), so it goes early; the reserve still guarantees C3b, C4, C2 and C3 their two visits. With pages switched off (`pages=False`) the scan is the three consent visits alone.

## Finding the banner

1. **Known products.** `cmp_rules.json` is extracted from [Consent-O-Matic](https://github.com/cavi-au/Consent-O-Matic) (MIT licence, Aarhus University), pinned at a commit with a hash of the rule files; the licence text is inside the file. For each of about 200 banner products we keep only the CSS selectors that say "this banner is on screen". We do not use its click scripts.
2. **General rule.** Otherwise, the first visible element that is fixed, sticky, a dialog, or has cookie/consent in its id or class, contains consent wording, asks for no typing (no text fields), and has a button whose words are accept / reject / manage.

Buttons are sorted by their words: **reject** ("Reject all", "Only necessary", "अस्वीकार"), then **accept** ("Accept", "OK", "स्वीकार"), then **more** ("Manage", "Settings"). The collector's `click_consent` still checks each click: only buttons, never a form submit, never a link that leaves the page.

## Proof or silence

- A visit that could not run (budget, time limit, blocked site) leaves its facts `None`.
- A visit whose network log was cut off (`requests truncated`) leaves its facts `None` (the `endless` site).
- A banner-like element with no accept button, or one that mentions a Consent Manager (DPDP s.6(7)–(9)), gives `banner_found: None`: a person must look.
- "By continuing you agree" with no reject anywhere is `affirmative_action: false` (notice only).
- Which hosts and cookies track is task 1.4's call (`dpdp_lens.trackers`). As there, an empty list from a visit whose network never went quiet is `None`, not "none found". C1's lists live in the runtime block only, filled by the collector from the no-action visit.

## Facts added (schema 1.2; 1.1 was task 1.6's)

`banner.reject_layer` (1, 2 or None), `tracking_cookies_after_reject`, `withdrawal_found`, `withdrawal` (text, in-page or a link, `steps_to_withdraw`, `steps_to_accept`).

## A collector fix

After a click the collector used to wait for "network idle", but the browser reports that state once per page load, so it returned at once and the snapshot missed cookies set by the click. `Visit._settle` now waits until no request has started for 0.5 s (at most `settle_s`). Every click names its container (`click_consent(..., banner=)`): the banner, or for the withdraw control its parent element; a control placed straight in `<body>` is not clicked.

## How to explain it

"We visit three times as a stranger: once to look, once saying no, once saying yes. Saying no and then seeing trackers fire is the proof for C4. Each visit starts with no cookies, so one choice cannot leak into the next."

## Known limits

- Banners inside shadow DOM are not seen; banners in iframes are (every frame is searched).
- Withdrawal effort is counted, not judged: compliant is 1 click to accept and 2 to withdraw, reject-second-layer 1 and 3. The answer table passes both; the threshold is task 1.9's.
- A "Cookie settings" link to another page is recorded (`in_page: false`) but not followed, so its steps are `None`.
