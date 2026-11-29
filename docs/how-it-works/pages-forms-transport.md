# Page discovery, forms and transport signals (task 1.6)

Files: `dpdp_lens/pages/` (`scan.py` the plan and the facts, `match.py` the word lists, `dom.js` what is read from a page), tests `tests/test_pages.py`.

## What it does

After the home page has loaded, it picks the few other pages that matter, reads them, and fills three blocks of `facts.json`:

| Block | Facts | Checks |
|---|---|---|
| `page` | privacy links on the home page; languages the notice is offered in; contacts on other pages; forms (fields, ticked boxes, notice link); pages skipped and why | N1, N7, N8, C5, C6, later X2 |
| `policy` | task 1.7's patterns mode, run on the saved text of the notice | N2–N9, K1, R1, B1 |
| `transport` | does HTTP lead to HTTPS; HSTS; forms on or to plain HTTP; cookie flags | S1 |

```python
from dpdp_lens.pages import scan

scan("https://example.in/", "evidence/scans/x", reserve=2)
```

`dpdp collect` runs it between the consent visits, with 2 loads reserved (see `consent-flow.md`); task 1.10 adds `dpdp audit`. A caller that makes its own visits uses `read_pages(collector, home_visit, reserve=n)`.

## The page budget

A site gets 8 page loads, shared with the consent visits (task 1.5), and every redirect hop is one. `reserve` is the number of loads held back for the caller; the collector itself refuses anything beyond that, so redirects cannot eat into it. Pages are read in this order, so what is lost when the budget runs out is what matters least:

1. the privacy notice (a second link is tried only if the first is dead);
2. one form page: sign-up, else contact, else login;
3. an Indian-language version of the notice;
4. one request over plain HTTP, only if the scan did not start on `http://`. Its redirect is recorded and not followed, so it costs one load;
5. the remaining contact and login pages.

**Skipped is not absent.** Every page that could not be read is listed in `page.skipped` with the reason. A fact that depended on it stays `null` ("could not tell"). If the chosen form page was not read and no problem was found elsewhere, the form lists are `null`, so the check says "cannot determine" instead of "pass". A problem that *was* found is still reported.

## How each thing is decided

- **Privacy link** (N1): an ordinary `http(s)` link on the home page whose words or address mention privacy, in English or a major Indian language. Cookie "settings / preferences" controls do not count, nor do `javascript:` and `data:` links, nor Google's or Facebook's own policy linked from a captcha or widget. Same-site links are preferred; an off-site one counts only from the footer or with the words "privacy policy". A link answering 404 or 410 is dropped. A link is a short label: text of more than six words (a headline that happens to say "a lack of privacy") counts only if its address says privacy, and an address shaped like a news story or blog post (`/article123`, `.ece`, `/2024/05/`, a slug of six or more words) never counts. This came from a real news site, where a headline link was picked over the real notice on the owner's group domain and patterns mode then gave nine "fail"s on an article. **After loading**, the page must read as a notice: its title or heading names privacy (any supported language), or its text has at least 6 of 14 policy terms (personal data, collect, third party, retention, grievance, ...). Otherwise it is recorded as skipped, "policy link found but page is not a policy", the next link is tried, and if none is a notice N1 and every policy check are "cannot determine", never "fail". The five saved real policies pass this on their text alone. If the only thing that looks like a notice link is a button or script link we cannot follow, the answer is "cannot determine".
- **The notice text** (policy): the saved HTML is cleaned once (`policy.text.clean`), saved as `evidence/<sha256>.txt`, and patterns mode reads that file, so every quote is a character span in it. A PDF notice counts as published (N1) but is **found, not read**: no policy facts. A link that redirects back to the home page is treated the same way.
- **Indian-language version** (N7): candidates are the notice page's `hreflang` alternates, language-switcher links on it, and Indian-script privacy links on the home page. A candidate counts only after it is loaded, is mostly in an Indian script, and is the notice (a declared alternate, or its title, heading or address says privacy). A switcher to a Hindi *home page* does not count. A language menu we cannot follow (a dropdown) gives "cannot determine".
- **Contact** (N8): the same contact patterns are run on every other page read; a match counts only with an email address or phone number beside it.
- **Forms** (C5, C6): read from the live page, so a box ticked by a script is seen. Nothing is focused, typed, clicked or submitted. A field's kind comes from `autocomplete`, then `type`, then its label, placeholder, name and id. A box is a **consent box** if its words are about agreeing, marketing, updates, terms, privacy or sharing; "Remember me" and "Keep me signed in" are not. A form **asks consent** if it has such a box or says "I agree" / "by continuing you consent". The **notice link** must be in the form or right beside it on that page; a page footer link does not count. Inputs outside any `<form>` are grouped as one form per page.
- **HTTPS** (S1): enforced if plain HTTP redirects to HTTPS. A form counts as insecure if it asks for personal data and its page, or its action as written, is `http://`, whatever HSTS says. HSTS is reported, not scored. Cookie `Secure`, `HttpOnly` and `SameSite` flags are listed; no value is ever read.

## Why the violation lists are separate

The rule engine can only ask "is this list empty?". So the facts hold the list a rule needs: `consent_forms_without_notice` (C6), `preticked_consent_forms` (C5), `insecure_form_posts` (S1). The rule conditions proven against every fake site are at the top of `tests/test_pages.py`; task 1.9 copies them.

## Changes to the collector

Small additions; no limit is looser: `visit(..., follow=False)` stops at a redirect; `Visit.read(script)` runs our read-only DOM script; `Collector.reserved` lowers the page limit; `Collector.blocks` adds facts blocks to `facts.json`. A fetch error on a *later* page now only skips that page (before, it ended the scan as `failed: error`).

## How to explain it

"From the home page the tool picks the privacy notice, one form page and an Indian-language notice, all through the same gate that enforces the 8-page limit. It reads forms without touching them, saves the notice text so every quote can be traced, and checks that plain HTTP is redirected. Whatever it could not read, it says it could not tell."

## Limits and open points

- Word lists, not a model. The Indian-language words and the list of Eighth Schedule language codes are written from memory and not checked by a native speaker.
- C6 sees a link, not notice text printed inside a form without one.
- Not looked into: frames, shadow DOM, forms that appear only after a click, and a Hindi version offered only from the home page.
- A page that mixes English and a large amount of an Indian language reads as Indian-language, so its policy checks are "cannot determine".
- A notice page that is only a hub linking to the real policy is analysed as the notice.
- A 401, 403, 429 or challenge on any later page ends the scan as `blocked` (collector rule). Facts already read are kept, but `facts.json` then has no runtime block (task 1.3 writes it only for status `ok`).
