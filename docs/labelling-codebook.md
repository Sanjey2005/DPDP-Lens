# Labelling codebook

How a person decides every check for one site. Task 1.8. Follows catalogue v0.1 (`obligations.md`), `fake-sites.md` and `checkpoints.md`. **Not legal advice**: a label says what you saw, not whether a site complies with the law.

Everything you need is in this file. If you still have to guess, answer `unclear` and write why in `notes`.

---

## 1. General rules

### 1.1 The four answers

Every check is worded so that **yes is the good result**.

| You write | Meaning | Tool verdict it is compared with |
|---|---|---|
| `yes` | the thing the check asks for holds | pass |
| `no` | it does not hold, and you looked in every place this file names | fail |
| `unclear` | you could not tell | cannot determine |
| `na` | the check does not apply to this site | not applicable |

Decide in this order: **na** (is the check's "N/A" condition true?), then **unclear**, then **yes / no**.

"Indicator" or "signal" in a check's title means it is a hint for a person to review. You label it the same way.

### 1.2 Words used below

- **The site**: the domain in the site list, including its subdomains.
- **The notice**: the page(s) where the site says how it handles personal data. Usually "Privacy Policy" or "Privacy Notice". Pages it links to on the same site that deal with one part of it (cookie policy, grievance page, rights page, other-language versions) are part of the notice. A PDF counts. Terms of use do **not** count, even if they have a privacy paragraph.
- **Personal data**: any information about a person: name, email, phone, address, date of birth, ID numbers, location, IP address, device or cookie identifiers, photos, passwords.
- **Personal-data form**: a form that asks for any personal data (sign-up, sign-in, newsletter, contact, enquiry, checkout). A site search box is not one.
- **Consent form**: a personal-data form that also asks you to **agree**: a box or switch asking you to allow a use of your data (including "Send me offers"), or words such as "By signing up you agree to…" or "I consent to…". A form with no such words (a plain contact form, an order, a sign-in) is not a consent form.
- **Consent banner**: a bar or pop-up about cookies, tracking or use of your data that appears on a first visit. Newsletter, app-install, location and login pop-ups are not consent banners.
- **Tracker request**: a request your browser sends to a **tracker domain** (section 3.4).
- **Tracking cookie**: a cookie set by a tracker domain, or one with a **tracker cookie name** (section 3.4), even if it sits on the site's own domain.

### 1.3 Setup

1. Use Google Chrome on a computer, on an ordinary Indian connection. **No VPN.**
2. For every visit use a **new Incognito window** (`Ctrl+Shift+N`; Mac `Cmd+Shift+N`). **Close all Incognito windows first**, so no cookie survives from earlier.
3. Extensions off in Incognito: `chrome://extensions` → each extension → Details → "Allow in Incognito" is off.
4. On the empty Incognito page, if there is a switch **"Block third-party cookies", turn it off**. Otherwise you will miss cookies.
5. Turn Chrome's page translation off, or never accept it (`chrome://settings/languages`).
6. Open developer tools **before** typing the address: `F12` or `Ctrl+Shift+I` (Mac `Cmd+Option+I`).
7. In the **Network** tab: tick **Preserve log** and **Disable cache**. Right-click the column headings and tick **Domain**.

### 1.4 What you may and may not do

- **Never type into a field. Never submit a form. Never log in or create an account. Never use the site's search box.** Typing in the address bar and in developer tools is fine.
- Click only: consent-banner and cookie-settings buttons and switches, ordinary links, menus, and the close button of other pop-ups. Never "Buy", "Delete", "Subscribe" and the like.
- Answer **Block** to any request for location, notifications, camera or microphone. Do not download files except opening a notice that is a PDF.
- If the site shows a CAPTCHA or blocks you, do not solve or get around it. Everything you could not see is `unclear`.
- Open **at most about 8 different pages** of the site: home, notice (and its sub-pages), contact, sign-up, sign-in, one or two other pages with forms.

### 1.5 Blind labelling (test sites)

Test labels are only worth something if the tool did not influence them.

- Do **not** run the tool, or open its reports, evidence, results, dashboard or code output for a test site. Do not use any other compliance or cookie scanner.
- If the project's labelling page (task 3.2) is available, you may record answers there instead of editing the CSV by hand. Use its **blind** mode only: it shows saved policy text and screenshots with no verdicts.
- `whotracks.me` (3.4) is a public list, not a scanner. Using it is allowed.
- Do not ask a chatbot or AI assistant for an answer.
- When two people label the same site, do not talk about it or look at each other's rows until both have saved.
- Never change a test label after seeing a tool result. If you find a mistake before that, correct it and say so in `notes`.
- Label test sites in the same week the tool scans them.

**Dev sites** are *assisted*: the tool's answer is shown and you mark it right or wrong using these same rules. Set `mode` to `assisted`. Dev labels are never reported as accuracy.

### 1.6 Time per site

Aim for **30 minutes** (an estimate, not yet measured). Stop at 45: mark what is undecided `unclear` and note "time limit".

| Step | About | Decides |
|---|---|---|
| 1. Visit A: no consent action (3.1) | 7 min | N1, C1, C3b, first look at C2 |
| 2. Read the notice (section 4) | 10 min | N2–N7, N9, K1, R1, B1, N5, N8 |
| 3. Contact and form pages (section 5) | 5 min | N8, C5, C6, X2 |
| 4. Visit B: reject (3.2) | 3 min | C4 |
| 5. Visit C: accept, then withdraw (3.3) | 3 min | C2, C3 |
| 6. HTTPS test (section 6) | 1 min | S1 |
| 7. Put things together (section 7) | 3 min | X1, X2, K2 |

### 1.7 When you are unsure

1. Re-read the check's **Yes**, **No** and **Does not count** lines. Apply the words; do not reward good intentions or punish a site for something the check does not ask.
2. Look once more in the places listed.
3. Still unsure: `unclear`, with one line in `notes` saying what you would need to know.

### 1.8 If the site or the notice cannot be read

- **Home page never loads** (error, block, CAPTCHA, endless redirect): every check is `unclear`, except K2, which is `na` if the site is not tagged child-directed.
- **Page never stops loading or freezes the browser:** C1, C2, C3, C3b, C4, K2 (if tagged) and X1 are `unclear`, unless you already saw something that decides a `no`. Decide the others from the pages you could read.
- **No notice found** (after looking at the home page, footer, menus, sign-up page and contact page): N1 is `no`. **N2, N3, N4, N5, N6, N7, N9, K1, R1, B1, X1, X2** are `unclear` (X2 stays `na` if there is no consent form). **N8 is still decided** from the other pages.
- **Notice found but not linked from the home page:** N1 is `no`; judge the other checks on that notice.
- **Notice in more than one language:** the English version decides N2–N6, N9, K1, R1, B1, X1 and X2.
- **Notice not in English:** N2–N6, N9, K1, R1, B1, X1, X2 are `unclear`, even if you can read the language. N8 is `unclear` unless an English page gives the contact.
- A robots.txt rule that would stop the tool does not stop you: label what a normal visitor sees.

---

## 2. Recording answers

One CSV file, **one row per site per check** (23 rows for a website: all checks except X3; one extra X3 row per app). Save it as `results/raw/labels/<yourname>.csv`, which git ignores. **Never commit it: it holds site names.** Easiest: fill it in a spreadsheet and export as CSV, which handles commas and quotes for you.

```csv
label_set,mode,labeller,date,domain,check_id,answer,evidence_url,evidence,found_in,notes
test,blind,asha,2027-01-05,example-shop.test,N1,yes,https://example-shop.test/,Footer link "Privacy Policy",page,
test,blind,asha,2027-01-05,example-shop.test,C1,no,https://example-shop.test/,Request to www.google-analytics.com before any click,runtime,
test,blind,asha,2027-01-05,example-shop.test,N5,yes,https://example-shop.test/privacy,"Email privacy@example-shop.test to access or erase your data",policy,named: access; erasure
test,blind,asha,2027-01-05,example-shop.test,K2,na,,,,not child-directed
```

| Column | What to write |
|---|---|
| `label_set` | `dev` or `test` |
| `mode` | `blind` or `assisted` |
| `labeller` | your first name |
| `date` | day you looked, `YYYY-MM-DD` |
| `domain` | as in the site list |
| `check_id` | `N1` … `X3` |
| `answer` | `yes`, `no`, `unclear`, `na` |
| `evidence_url` | page where you saw the proof; the home page if the proof is that something is absent; empty for `na` |
| `evidence` | a short exact quote, the request domain, the cookie **name**, or the form field. If the proof is that something is **absent** (any answer), write where you looked and what you saw, e.g. "visit A: own domain only". For `unclear`, what stopped you |
| `found_in` | `policy` (the notice), `page` (other page or form), `runtime` (requests, cookies, banner), `app`, or several joined by `+`. S1: `runtime`. Empty for `na` |
| `notes` | anything odd; why `unclear`. N5: `named: access; correction; erasure; nomination` (only those named). X3: start with `app=<name> <version>;` |

Rules: **never write or screenshot a cookie value**; names only. Never record anyone's personal data (a named officer's business email is fine). If a cell starts with `=`, `+`, `-` or `@`, put a `'` in front, so a spreadsheet does not run it.

---

## 3. Looking at what the site does (runtime)

### 3.1 Visit A: no consent action

1. New Incognito window, developer tools set up (1.3). Type the home address.
2. **Touch nothing** for 30 seconds: no click, no scroll, no key. Look at the banner and screenshot it. Note which buttons are on it **now**.
3. **Network** tab: check each name in the **Domain** column against section 3.4 (click the column heading to sort). The filter box also works: type `doubleclick` and see if anything is left.
4. **Application** tab (it may be hidden behind `>>`) → Storage → **Cookies** → click **each** address listed. Read the **Name** and **Domain** columns and write down tracking cookie **names**. The table also shows values: do not copy or screenshot it.
5. Without touching the banner, open the notice and one other ordinary page (skip if there is none) by their links. Repeat steps 3–4. (If a banner blocks the links, stay on the home page and read the notice in a separate window afterwards.)

### 3.2 Visit B: reject

Only if the banner offers a way to refuse (C4).

1. New Incognito window as before. Load the home page. Write down the cookie names already there.
2. In the Network tab click **Clear** (the ⊘ icon). Then click the refuse button. If it is behind "Manage choices" or "Settings", open that, then click "Reject all", or switch every optional switch off and click "Save".
3. Wait 10 seconds and note any tracker requests. Reload the page, wait 30 seconds, open one other page (skip if there is none).
4. List all tracker requests since step 2, and tracking cookies that are **new** since step 1.

A cookie that was already there before you refused does not count here (C1 covers it); a **new request** that carries on after refusing does.

### 3.3 Visit C: accept, then withdraw

1. New Incognito window. Load the home page. Click "Accept" / "Accept all" / "OK". Count the clicks (usually 1).
2. Wait 30 seconds, open one other page (skip if there is none). Note tracker requests and tracking cookies (needed for C2, X1, K2).
3. Go back to the home page. Look for a way to change your choice, such as "Cookie settings" or "Privacy choices": a button or small floating icon, the footer, the menus, and links inside the notice or cookie policy.
4. If there is one, use it to refuse. Count every click from the home page until the refusal is saved.

If there is no banner, do steps 1–2 as a plain browse: nothing to accept.

### 3.4 Which domains and cookies are trackers

A **tracker** is a third party (not the site itself) doing **advertising, analytics (visitor measurement), session recording, or social-media tracking**.

| Domain contains | Kind |
|---|---|
| `google-analytics.com`, `analytics.google.com` | analytics |
| `doubleclick.net`, `googleadservices.com`, `googlesyndication.com`, `google.com/pagead` (look at the full address) | advertising |
| `connect.facebook.net`, `facebook.com/tr` | advertising |
| `criteo`, `taboola`, `outbrain`, `adnxs.com`, `amazon-adsystem.com`, `bat.bing.com`, `ads.linkedin.com`, `snap.licdn.com`, `analytics.tiktok.com`, `ads-twitter.com`, `analytics.twitter.com` | advertising |
| `clarity.ms`, `hotjar` | session recording |
| `mixpanel`, `amplitude`, `segment.io`, `segment.com`, `scorecardresearch`, `chartbeat`, `clevertap`, `webengage`, `moengage`, `appsflyer`, `branch.io` | analytics / marketing |

Tracker cookie names: `_ga`, `_ga_…`, `_gid`, `_gat`, `_gcl_…`, `_fbp`, `_fbc`, `IDE`, `_clck`, `_clsk`, `_hj…`, `_uetsid`, `_uetvid`.

**A domain not in the table:** search its main part (`ads.metrics.example.com` → `example.com`; keep three parts for endings like `.co.in`) on `whotracks.me`. It is a tracker only if the service listed there is for advertising, visitor analytics, session recording or social media (the site's category names may be worded a little differently). **Not found, or any other kind** (hosting, CDN, fonts, payments, CAPTCHA, maps, video, chat help, error pages): **not a tracker**. Write it in `notes`.

Also not trackers: the site's own domain (even its own analytics, unless the cookie name is in the list), a tag manager on its own (`googletagmanager.com` counts only through what it then loads), and background calls by Chrome itself (`update.googleapis.com`, `accounts.google.com` with no sign-in button on the page).

(The table comes from general knowledge and has not been compared with the tool's pinned tracker list.)

---

## 4. Notice checks

"Class A" is decided from observed facts; "Class B" needs reading of meaning. In the report a failed Class B check reads "Likely gap, check by hand".

### N1. A privacy notice is reachable from the home page
Class A. Also an RQ2 question: **"Can a visitor reach a privacy notice from the home page?"**
- **Look:** home page header, footer, menus (open them; opening a menu does not count as a click), consent banner.
- **Yes:** a link **on the home page itself** (one click) opens a working notice.
- **No:** no such link; the link is broken or empty; it opens only terms of use; the notice is only two or more clicks away (e.g. Home → "Legal" → Privacy).
- **Unclear:** the home page cannot be read, or the link is blocked to you.
- **Does not count:** a "Privacy" link that opens account settings or a sales page; a `javascript:` link that does nothing; a link only on another page.
- **Examples:** yes: footer "Privacy Policy" opens the policy. no: footer has only "Contact" and "Terms".

### N2. The notice itemises the personal data
Class B.
- **Look:** the notice, usually "Information we collect".
- **Yes:** it names the actual kinds of data collected (at least one concrete kind, such as name, email, IP address), in a list or in sentences. "Such as name and email, among others" is enough.
- **No:** only general phrases: "information you provide", "personal information", "and other details".
- **Unclear:** it itemises data for only one corner (say, cookies) and says nothing about the data the site's forms obviously take.
- **Does not count:** data named only in "we do not collect…"; the legal definition of personal data copied without saying the site collects it.
- **Examples:** yes: "We collect your name, phone number and delivery address." no: "We collect information that you give us."
- Whether the list is **complete** is not asked here (see X2).

### N3. The notice states the purposes
Class B.
- **Look:** "How we use your information".
- **Yes:** at least one concrete use tied to a service or activity: to deliver orders, create your account, send a newsletter, prevent fraud, show advertisements.
- **No:** no purpose, or only empty ones: "for business purposes", "to improve your experience" alone, "as permitted by law".
- **Does not count:** "you will be told the purpose later"; "used for the purpose for which you gave it".
- **Examples:** yes: "We use your address to deliver your order." no: "We may use data for our purposes."

### N4. The notice says how to withdraw consent
Class B.
- **Yes:** it mentions withdrawing (or revoking) consent **and** gives a means: a link, button, settings path, email, form or postal address. "Write to us at the address below" counts if the address is there.
- **No:** nothing about withdrawal; or "you may withdraw your consent" with no means.
- **Does not count:** only cookie-preference or browser-cookie instructions; only "unsubscribe" from marketing mail; deleting your account with no mention of consent.
- **Examples:** yes: "To withdraw consent, email privacy@shop.test." no: "You have the right to withdraw consent."

### N5. The notice gives a way to use your rights
Class B.
- **Look:** the notice, and any rights or "your data" page on the site.
- **Yes:** it speaks of at least one right (see, correct, update, erase data, nominate someone, or "your rights under the Act") **and** gives a means to ask: email, form, account settings, officer's address.
- **No:** no rights described, or rights with no means.
- **Does not count:** "You have rights under applicable law" and nothing else; "contact us with any questions" with no word about rights; only the right to withdraw consent (that is N4) or to unsubscribe.
- You do not need all rights. List the named ones in `notes`. They are reported, not scored.
- **Examples:** yes: "You can correct or erase your data under Account → Privacy." no: "We respect your rights."

### N6. The notice says how to complain to the Data Protection Board
Class B.
- **Look:** search the notice (`Ctrl+F`) for "Board".
- **Yes:** it says you can complain to the **Data Protection Board** (of India). Saying you must raise a grievance with the company first is fine. Detailed steps are not needed.
- **No:** no such statement.
- **Does not count:** "Board of Directors"; "the authorities" or "a regulator" unnamed; naming the Board without saying you can complain to it.
- **Examples:** yes: "If unresolved, you may complain to the Data Protection Board of India." no: "You may approach the relevant authority."

### N7. The notice can be read in an Indian language besides English (indicator)
Class B.
- **Look:** a language choice or links such as "हिन्दी" or "தமிழ்" on the notice page and around the link to it.
- Languages that count (Eighth Schedule; list from general knowledge, not checked against the official text): Assamese, Bengali, Bodo, Dogri, Gujarati, Hindi, Kannada, Kashmiri, Konkani, Maithili, Malayalam, Manipuri, Marathi, Nepali, Odia, Punjabi, Sanskrit, Santhali, Sindhi, Tamil, Telugu, Urdu.
- **Yes:** the site itself offers the notice's **text** in at least one of them, besides English. Open it: the body (not only menus and headings) must be in that language and cover at least what data is collected and why. It may be shorter than the English one. If you cannot read it, compare headings, lists and length, or ask someone who can.
- **No:** English only, even if the home page or menus exist in Hindi; or the other-language page is only a heading or a pointer back to English.
- **Unclear:** the only option is a machine-translate widget on the page; the notice is only in a non-English language; no notice.
- **Does not count:** your browser's translation; a language switch that leaves the notice in English.
- **Examples:** yes: a "हिन्दी" link opens the notice in Hindi. no: home page has a Hindi version, notice does not.

### N8. A contact for data questions is published
Class B. Also an RQ2 question: **"Does the site publish a business contact for questions about personal data?"**
- **Look:** the notice **and** the contact page, footer and "about" pages.
- **Yes:** an email, phone, postal address or contact form that the site says is for privacy or personal-data questions; **or** a named role for it: Data Protection Officer, Privacy Officer, Grievance Officer (with a way to reach them).
- **No:** none; or only general, sales, order or press contacts with nothing about data.
- **Does not count:** an officer's title with no way to reach them; an email given only for copyright or abuse reports. A general "contact us" counts only if the page or notice says to use it for privacy or data questions.
- **Examples:** yes: "Questions about your data: dpo@shop.test." no: "For bulk orders write to sales@shop.test."

### N9. A grievance route and a response period are published
Class B. Both parts are needed.
- **Look:** the notice and any grievance page.
- **Yes:** (1) a way to raise a complaint or grievance with the site (officer, email, form), **and** (2) a stated time in which it **responds to or resolves** grievances, **90 days or less**. Count a month as 30 days; "15 working days" is fine.
- **No:** either part missing; or the period is over 90 days.
- **Does not count:** "as soon as possible", "reasonable time", "within the period set by law"; a time only for **acknowledging** receipt; a time given only for rights requests when no grievance route is named.
- If different periods are given, use the final response or resolution period.
- **Examples:** yes: "Write to grievance@shop.test; we reply within 30 days." no: "We reply within 180 days."

### K1. The notice says how children's data (under 18) is handled (indicator)
Class B.
- **Look:** search for "child", "minor", "18", "parent", "guardian".
- **Yes:** it says what happens to data of people under 18: parental or guardian consent is required; or it does not knowingly collect it, or deletes it; or minors may use the service only under a parent's consent or supervision.
- **No:** silent; or only an age rule with nothing about data or parents ("You must be 18 to use this site"); or only about children under 13 (or another age below 18), leaving older children out.
- If it speaks of "children" or "minors" without giving an age, that counts.
- **Does not count:** "Children's Day" offers; "dependent children" as data collected; a statement only in terms of use.
- **Examples:** yes: "We need a parent's verifiable consent for anyone under 18." no: "Kids will love our toys."

### R1. The notice says how long data is kept, or when it is erased (indicator)
Class B.
- **Yes:** a period or an end condition for keeping personal data: "5 years", "while your account is open", "until you ask us to delete it", "as long as needed for the purpose". Adding "or longer if law requires" is fine.
- **No:** nothing about duration or erasure.
- **Does not count:** "we retain the right to…"; how long **cookies** last, and nothing else; "we store data securely"; only "you may ask us to delete your data".
- **Examples:** yes: "We erase your data 90 days after you close your account." no: "We retain the right to change this policy."

### B1. The notice says users will be told of a breach (indicator)
Class B.
- **Look:** search for "breach", "incident", "notify".
- **Yes:** a commitment to inform affected users of a data breach or security incident, or to make the notifications the law requires after one.
- **No:** nothing; or only "we will report to the authorities"; or breaches mentioned only as a risk.
- **Unclear:** only "we **may** inform you", with no promise and no "as required by law".
- **Does not count:** "breach of contract / of these terms"; "we will notify you of changes to this policy"; asking **you** to report breaches.
- **Examples:** yes: "If a breach affects you, we will tell you without delay." no: "We cannot guarantee there will be no breach."

---

## 5. Banner and form checks

### C1. No tracker requests or tracking cookies before any consent action (indicator)
Class A. Uses visit A.
- **Yes:** nothing from section 3.4 in Network or Cookies.
- **No:** at least one tracker request **or** tracking cookie.
- **Unclear:** the pages could not be loaded or never settled (1.8).
- **Does not count:** the site's own session or consent cookie; non-tracker third parties.
- A notice-only banner does not excuse anything.
- **Examples:** yes: only the shop's own files and a font host load. no: `_ga` appears before you click.

### C2. When trackers are present, consent is asked through a user action
Class A. Uses visits A, B and C.
- **N/A:** no tracker request or tracking cookie in **any** visit.
- **Yes:** a banner or consent request asks for a choice by your action: either (a) it offers both accept and refuse (anywhere in its layers), or (b) it offers only "Accept/Agree" and trackers load **only after** you click it.
- **No:** trackers but no consent request; or a **notice-only** banner, meaning it has **no way to refuse** and either says that continuing, browsing or using the site means you agree, or has trackers running before you click anything (whatever its buttons say: "OK", "Accept", "Learn more", "✕").
- **Unclear:** consent seems to be handled by an outside Consent Manager service you cannot see into.
- Trackers loading too early under a banner that has accept and refuse is **yes** here (C1 records the early load).
- **Does not count:** a footer cookie-policy link; a consent checkbox on a sign-up form (it is not asked of every visitor).
- **Examples:** yes: "Accept all / Reject all" banner. no: "By browsing you agree to cookies. [OK]".

### C3. Withdrawing consent is about as easy as giving it
Class B. Uses visit C.
- **N/A:** no banner, or only a notice-only banner (see C2): there is no consent given by clicking to withdraw.
- **Yes:** after accepting, a control **on the site** is reachable from the home page, and refusing again takes **no more than 2 clicks more than accepting took** (accept in 1 click → withdraw in at most 3), with no typing, email or login.
- **No:** no such control; withdrawal only by email, letter or form; only "change your browser settings" or other companies' opt-out pages; or more clicks than the limit.
- **Unclear:** the control exists but clicking it does nothing, shows an error, or offers no way you can find to refuse because the page is broken.
- This check judges **ease only**. Whether trackers actually stop after withdrawing is not part of it.
- Scrolling does not count as a click. A link in the footer is fine. Each switch you must turn off is a click.
- **Examples:** yes: "Cookie settings" button → "Reject all" (2 clicks). no: after "Accept" nothing remains; the notice says "email us to withdraw".

### C3b. Reject is offered on the first layer (unscored indicator)
Class B. Uses visit A.
- **N/A:** no consent banner at all.
- **Yes:** the first screen of the banner has a button that refuses all optional cookies in one click ("Reject all", "Decline", "Only necessary").
- **No:** refusing needs "Manage", "Settings" or another screen; or there is no refusal (including a notice-only bar).
- **Does not count:** a "✕" or "Close" button; a "Learn more" link.
- **Examples:** yes: "Accept all | Reject all". no: "Accept all | Manage choices".

### C4. Refusal is respected (indicator)
Class A. Uses visit B.
- **N/A:** no banner, or no way to refuse at any layer.
- **Yes:** after refusing, no tracker request and no new tracking cookie.
- **No:** any tracker request or new tracking cookie after refusing, including "cookieless" pings to a tracker domain.
- **Unclear:** the refuse button does not work, or the page never settles.
- **Does not count:** the site's own cookie that remembers your choice; a tracking cookie that was already there before you clicked and causes no new request.
- A "✕" button is not a refusal.
- **Examples:** yes: after "Reject all" only the shop's own files load. no: `facebook.com/tr` fires after "Reject all".

### How to inspect forms (C5, C6, X2)
Open the sign-up page, sign-in page, contact page, newsletter box and any other form you met. **Look only.** For hidden details, right-click a field → **Inspect** and read the highlighted HTML; do not edit it. If a form appears only after typing or logging in, you cannot see it: do not try.

### C5. No pre-ticked consent boxes
Class A.
- **N/A:** no personal-data form on any page you could see.
- **Yes:** forms exist and none has a consent box or switch already on (forms with no boxes count as yes).
- **No:** any box already ticked that records **consent to use personal data**: marketing messages, sharing with partners, "I agree to the privacy policy".
- **Unclear:** you cannot tell what a ticked box is for.
- **Does not count:** "Keep me signed in", "billing address same as delivery", other convenience options; **switches inside the cookie banner** (note them, but this check is about forms).
- **Examples:** yes: marketing box empty. no: "☑ Send me partner offers".

### C6. Consent forms show the notice or a link to it (indicator)
Class B.
- **N/A:** no **consent form** (1.2).
- **Yes:** **every** consent form has, inside it or right beside it (visible together with its button), a link to the notice, or a short notice that **names** the data and says why it is used. A notice shown just before the form in the same flow also counts.
- **No:** at least one consent form has neither.
- **Does not count:** a link only in the page footer far from the form; a link to terms of use only; the consent box's own sentence ("I consent to the processing of these details to receive offers") with no link or list of the data.
- **Examples:** yes: "I agree to receive offers. See our Privacy Policy" under the button. no: a consent box with no link or explanation near it.

---

## 6. Transport check

### S1. Pages that collect personal data use only HTTPS (signal)
Class A.
- **Step 1, redirect.** Chrome upgrades addresses by itself, so use a terminal (this prints headers only). On Windows type `curl.exe` and `NUL` instead of `/dev/null`:

```bash
curl -sS -D - -o /dev/null http://example-shop.test/
```

  Good: the first line shows 301, 302, 307 or 308 and `Location:` starts with `https://`. If `Location:` is another `http://` address, or starts with `/` (still http), run the command on that address. Bad: `200` over `http://`. **Not known:** an error message or a 4xx/5xx number.
- **Step 2, forms.** On each personal-data form: Inspect a field, move up the highlighted HTML to the `<form …>` line, read `action`. Bad: it starts with `http://`. No `action`, or one like `/subscribe`, uses the page's own protocol. If there is no `<form>` line (the page sends data by script), judge by the page address and note it.
- **Step 3, HSTS.** Network tab → click the page's own request whose address starts `https://` and whose status is 200 (not a 301 or 307 row) → Headers → Response headers → `strict-transport-security`. Write `HSTS: yes` or `HSTS: no` in `notes`. **It does not change the answer.**
- **Yes:** HTTPS works, plain HTTP redirects to it, personal-data pages are on `https://`, and no form posts to `http://`. A site with no forms is judged on HTTPS and the redirect.
- **No:** no HTTPS; plain HTTP serves the page without redirect; a page with a personal-data form is on `http://`; or a form's `action` is `http://`.
- **Unclear:** step 1 is not known and nothing else already makes it `no`.
- **Does not count:** missing HSTS; an `http://` link to another site; certificate details.
- **Examples:** yes: `301 → https://` and forms post to `/signup`. no: an https page whose form says `action="http://…"`.

---

## 7. Checks that join two kinds of evidence

For the RQ2 questions, **use everything you have** (notice, pages, forms, requests) and give one true answer. The tool is compared against it three ways: each source alone, then both. Write in `found_in` what you needed.

| Check | RQ2 question | Sources |
|---|---|---|
| N1 | Can a visitor reach a privacy notice from the home page? | site structure, page text |
| N8 | Does the site publish a business contact for questions about personal data? | notice, other pages |
| X1 | Does what the site does fit what its notice says about tracking and sharing? | notice, runtime |
| X2 | Is every kind of data its consent forms ask for listed in the notice? | notice, forms |
| X3 | Is the data the app's permissions and tracker libraries can collect covered by the notice? | notice, app |

### X1. Practice does not contradict the notice on tracking and sharing (indicator)
Class B. Uses trackers from visits A, B and C, and the notice.
- **Look:** search the notice for "cookie", "track", "analytics", "advertis", "share", "sell", "third".
- **No:** a statement is **contradicted** by what you saw. For example: "we do not use cookies / trackers / analytics" and a tracker or tracking cookie appears; "we do not use third-party cookies" and a tracking cookie appears whose **Domain** is not the site's; "we never share / disclose your data" or "we do not use data for advertising" and an **advertising or social-media** tracker fires.
- **Yes** (only with a readable notice): no tracker seen at all (whatever the notice says); or trackers seen and nothing in the notice contradicts them. A notice **silent** about them is yes; write "silent" in `notes`. Not naming the ad company is not a contradiction.
- **Unclear:** no notice; the visits failed; or the wording could be read both ways, e.g. "we never share data" with only analytics trackers; "shared only with service providers" with advertising trackers; "never without your consent" with trackers before consent; "we collect **only** your name and email" while trackers run; "no third-party cookies" while the only tracker cookies sit on the site's own domain.
- **Does not count:** "we do not **sell** your data" against ordinary ad trackers.
- **Examples:** no: "We share nothing with anyone", and `doubleclick.net` loads. yes: "We use Google Analytics and ad partners", and both load.

### X2. Data asked for in consent forms is listed in the notice (indicator)
Class B.
- **N/A:** no consent form (1.2). Check this first.
- **Unclear:** no notice (1.8), or you cannot tell what a field asks for.
- **How:** list every field of every consent form (visible labels; ignore the consent box itself, search, CAPTCHA, one-time-code and hidden technical fields). Tick off each against the notice **or** a notice shown at that form.
- **A field is covered** if the notice names it, or names a clear group that obviously includes it: "contact details" covers email, phone and address; "government ID" or "identity documents" covers PAN, Aadhaar, passport; "age" covers date of birth; "login details / credentials" covers password. A notice at the form covers a field only if it names it or its group.
- **Yes:** all fields covered. **No:** any field not covered.
- **Does not count as covering:** "information you provide", "personal information", "other details", "these details".
- **Examples:** yes: form asks name and email; notice lists both. no: form asks date of birth; notice lists only name and email.

### K2. No tracking or ad targeting on a child-directed site (indicator)
Class B.
- **Look:** the `child_directed` column of the site list (set by hand; do not judge it yourself). Trackers from all three visits.
- **N/A:** `child_directed` is false, **even if the site could not be loaded**.
- **Yes:** tagged true and no tracker request or tracking cookie in any visit.
- **No:** tagged true and any advertising, social-media, session-recording or analytics tracker, before or after accepting. Consent does not change this.
- **Unclear:** the site is run by a school or other educational institution and the only trackers are analytics or session recording (an education or safety exemption may apply); or the visits failed.
- **Does not count:** non-tracker third parties.
- **Examples:** yes: a children's quiz site loads only its own files. no: it loads `doubleclick.net`.

### X3. The app's data collection is covered by the notice (indicator, apps only)
Class B. One row per app: `domain` = the matching site; write the app's name and version in `notes`.
1. **Permissions:** use both lists together: the Exodus report (step 2) and the phone the APK came from (Settings → Apps → the app → Permissions, including "All permissions" if there is such a menu; wording differs between phones). If you do not have that phone, ask its owner. Do not open an account in the app.
2. **Tracker libraries:** search the app on `reports.exodus-privacy.eu.org` and open the report. Compare its version with yours; note a difference. (Exodus is an outside public report, not our tool.)
3. **Notice:** the one linked from the app's Play Store page. If it differs from the website's notice, use the app's and note it.
4. List what each can collect:

| Permission | Data |
|---|---|
| Location | location |
| Camera; Photos, media or files | photos, videos, files |
| Microphone | audio |
| Contacts; accounts on the device | contacts; account details |
| Phone; Call logs | phone number, device identifiers; call history |
| SMS | messages |
| Calendar | calendar entries |
| Body sensors; physical activity | health and activity data |
| Advertising ID | advertising identifier |

Ignore permissions that give no personal data (internet, vibrate, notifications, keep awake). Bluetooth / nearby devices and **any permission not in the table:** note only. Tracker libraries: **analytics** → app use and device identifiers; **advertising** → advertising or device identifiers, for advertising; **crash reporting** → device and crash details; **identification or profiling** → identifiers and app use; **location** → location; any other kind → as analytics. For advertising libraries the notice must also say advertising is a purpose.

- **Yes:** every item is covered by the notice's data list (same grouping rule as X2; "usage data" covers app use, "device information" covers device identifiers and crash details).
- **No:** at least one item not covered.
- **Unclear:** the app's notice is missing, unreachable or not in English; no Exodus report and no item already uncovered; you cannot get the permission list.
- **N/A:** you have the Exodus report, and none of the permissions or libraries collects personal data.
- **Does not count:** the Play Store "Data safety" box.
- **Examples:** yes: app has Location; notice says "we collect your location". no: app reads Contacts; notice never mentions contacts.

---

## 8. Not labelled

These cannot be checked from outside and have no row: whether data is really necessary, legitimate-use claims, accuracy, contracts with processors, internal security, breach reporting in practice, actual erasure, duties of Significant Data Fiduciaries, whether parental consent works, transfers abroad.

## 9. Scoring, for reference

You label all checks. In the tool, C1, C3b, C6, K1, R1, B1 and S1 are **unscored indicators**; the others count towards the score. That changes nothing about how you label.

---

## Choices made here

The catalogue, `fake-sites.md` and `checkpoints.md` left these open. **The owner should agree them**; task 1.9 rules must match, or this file changes first.

**General**
1. Four answers map one to one to the tool's verdicts; every check is worded so yes = pass.
2. "The notice" includes same-site sub-pages it links to; a privacy paragraph inside terms of use is not a notice.
3. A notice not linked from the home page fails N1 but is still read for the other checks.
4. A non-English notice makes the text checks `unclear`, even if the labeller reads that language.
5. Human labellers label what a normal visitor sees even where robots.txt would stop the tool.
6. Up to about 8 pages; 30-minute target and 45-minute limit (estimates).
7. Labellers may close non-consent pop-ups.

**Runtime**
8. Trackers are decided by the table in 3.4, then `whotracks.me`; unknown means not a tracker. Tag managers alone do not count. Task 1.4's pinned list may differ.
9. 30 seconds without scrolling before recording visit A; up to two more pages with the banner untouched.
10. C2: an accept-only banner passes only if trackers wait for the click; informing-only and "by continuing" banners fail.
11. C3: comparable means at most 2 clicks more than accepting, on the site, no typing, email or login. Applies only where a banner takes consent by a click.
12. C3b: "✕" is not a reject.
13. C4: any request to a tracker domain after refusing fails, including cookieless pings; older cookies alone do not.
14. K2: analytics and session recording count as well as advertising (catalogue v0.1 wording; the short title says "advertising"); school-run sites with only those are `unclear`.

**Pages and forms**
15. A consent form needs a consent box or "by … you agree" wording; a bare subscribe or contact form is not one.
16. C5 is `yes` when forms exist with no pre-ticked consent box, `na` when no form; banner switches are excluded.
17. C6: the link or notice must be at the form; a footer link, or the consent box's own sentence, does not count.
18. S1: redirect tested with `curl`, because Chrome upgrades by itself.

**Notice text**
19. N2: one concrete kind of data is enough; one-corner lists are `unclear`.
20. N3: vague purposes alone fail.
21. N4: cookie preferences or marketing unsubscribe alone fail.
22. N6: saying you may complain to the Board is enough; no steps needed.
23. N7: a machine-translate widget is `unclear`; a shorter translation counts if it covers data and purposes. Where versions differ, English decides the text checks.
24. N8: a general contact counts only when tied to data questions; a Grievance Officer with contact details counts.
25. N9: acknowledgement times and rights-request-only times do not count; a month = 30 days.
26. K1: a bare age rule or an under-13-only statement fails; unnamed-age "children/minors" statements count.
27. R1: "as long as needed for the purpose" counts; cookie lifetimes alone do not.
28. B1: "notify as the law requires" passes; "may inform" alone is `unclear`.
29. X1: silence passes; only the listed contradictions fail; borderline wording is `unclear`.
30. X2: the group words that cover a field are fixed in X2.
31. X3: uses the Play Store-linked notice, phone settings and Exodus reports. Tasks 3.8 and 4.7 must read the same notice.
