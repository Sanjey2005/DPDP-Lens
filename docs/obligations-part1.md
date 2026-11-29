# DPDP obligations, part 1: commencement dates and the N, C and K checks

Task 0.4. Read on 29 Nov 2026 from the official Gazette text. **Not legal advice.** This file finds and quotes the text. It does not decide whether anyone complies.

How to read it:
- Quote lines (`>`) are verbatim, copied from text extracted from the official PDFs. Line breaks are joined and `[…]` marks a cut. Everything else is our own note.
- Page numbers are the Gazette's printed page numbers; for these PDFs they equal the PDF page index.
- The Rules Gazette is bilingual: pages 1–23 are Hindi and pages 24–41 are English. All quotes are from the English text.
- "Derived" means we calculated it; the text does not state it.

## Sources (all official, fetched 29 Nov 2026)

| Key | Instrument | Gazette issue | eGazette ID | Pages |
|---|---|---|---|---|
| [ACT] | Digital Personal Data Protection Act, 2023 (No. 22 of 2023) | Extraordinary, Part II Sec. 1, No. 25, Friday 11 Aug 2023 | CG-DL-E-12082023-248045 | 21 |
| [COM] | G.S.R. 843(E), dated 13 Nov 2025: commencement of the Act (under s.1(2)) | Extraordinary, Part II Sec. 3(i), No. 757, Thursday 13 Nov 2025 | CG-DL-E-14112025-267647 | 2 |
| [BRD] | G.S.R. 844(E), dated 13 Nov 2025: establishes the Board (s.18). See also [BRD2], G.S.R. 845(E): the Board has four members (s.19) | Nos. 758 and 759, 13 Nov 2025 | …-267648, …-267649 | 2 each |
| [RULES] | G.S.R. 846(E), dated 13 Nov 2025: Digital Personal Data Protection Rules, 2025 | Extraordinary, Part II Sec. 3(i), No. 760, Thursday 13 Nov 2025 | CG-DL-E-14112025-267650 | 41 |
| [CORR] | G.S.R. 892(E), dated 10 Dec 2025: corrigenda to G.S.R. 846(E) | Extraordinary, Part II Sec. 3(i), No. 806, Thursday 11 Dec 2025 | CG-DL-E-12122025-268455 | 1 |
| [ROD] | S.O. 5458(E), dated 5 Oct 2026: Digital Personal Data Protection (Removal of Difficulties) Order, 2026 (under s.43(1)) | Extraordinary, Part II Sec. 3(ii), No. 5248, Tuesday 6 Oct 2026 | CG-DL-E-07102026-276885 | 3 |

The MeitY copies of the Act ([ACT-M]), the Rules ([RULES-M]) and the corrigendum ([CORR-M]) are byte-identical to the eGazette files (same SHA-256).

Fetch note for task 0.5: `egazette.gov.in` serves its certificate without the Let's Encrypt intermediate (YR1), so a plain `curl` fails with "unable to get local issuer certificate". The files were fetched with certificate checking still on, by adding that intermediate from its published address (`http://yr1.i.lencr.org/`).

Searched for and not found (web search, 29 Nov 2026): any amendment to the Rules, or any change to the commencement dates, after G.S.R. 892(E). Commentary reports a January 2026 consultation on shortening the 18-month period. We did not search the eGazette index itself, so this absence is **not proven**.

---

## A. Commencement dates

### A1. 13 or 14 November 2025?

| Evidence | Points to |
|---|---|
| Each notification's date line: "New Delhi, the 13th November, 2025" ([COM], [BRD], [RULES] p.24) | 13 Nov |
| Gazette masthead of [COM] and [RULES]: "NEW DELHI, THURSDAY, NOVEMBER 13, 2025" | 13 Nov |
| Date part of the eGazette IDs (CG-DL-E-**14112025**-…) | 14 Nov |
| Digital signature on the eGazette PDFs: [COM] 2025.11.14 10:37:23 IST; [RULES] 2025.11.14 10:43:53 IST | 14 Nov |
| PIB press release ([PIB]), posted 14 Nov 2025 at 3:42 PM, which says the Rules were notified on that day | 14 Nov (official, but not the Gazette) |
| The Act shows the same pattern: masthead and assent 11 Aug 2023, eGazette ID CG-DL-E-**12082023**-248045 | ID date = upload date |

**Settled from the Gazette:** the issue carrying the Rules and the commencement notification is dated **Thursday 13 November 2025**. 14 November 2025 is when the e-Gazette copies were signed and uploaded, and when PIB announced them.
**Unverified (a legal question):** which of the two counts as "the date of publication" for the one-year and 18-month periods. The tables below use 13 Nov, with 14 Nov in brackets.

### A2. Dates table

| What | Source and clause | Date in the text | Calendar date |
|---|---|---|---|
| President's assent | [ACT] p.1 | 11 Aug 2023 | 11 Aug 2023 |
| Act published in the Gazette | [ACT] p.1 masthead | Gazette No. 25 of 11 Aug 2023 | 11 Aug 2023 |
| How the Act commences | [ACT] s.1(2), p.1 | dates set by notification | see the rows below |
| Act s.1(2), 2, 18–26, 35, 38–43, 44(1) and 44(3) | [COM] clause (a) | date of publication | 13 Nov 2025 [14 Nov] |
| Board established | [BRD] | date of publication | 13 Nov 2025 [14 Nov] |
| Act s.6(9) (Consent Manager registration) and 27(1)(d) | [COM] clause (b) | one year from publication | 13 Nov 2026 [14 Nov] (derived) |
| Act s.3–5, 6(1)–(8), 6(10), 7–10, 11–17, 27 except 27(1)(d), 28–34, 36, 37 and 44(2) | [COM] clause (c) | eighteen months from publication | 13 May 2027 [14 May] (derived) |
| Rules notified | [RULES] p.24 | dated 13 Nov 2025, Gazette No. 760 of 13 Nov 2025 | 13 Nov 2025 |
| Rules 1, 2 and 17–21 (title, definitions, Board) | [RULES] r.1(2) | date of publication | 13 Nov 2025 [14 Nov] |
| Rule 4 (Consent Managers) | [RULES] r.1(3), as corrected by [CORR] | one year after publication | 13 Nov 2026 [14 Nov] (derived) |
| Rules 3, 5–16, 22 and 23 | [RULES] r.1(4), as corrected by [CORR] | eighteen months after publication | 13 May 2027 [14 May] (derived) |
| Corrigendum to the Rules | [CORR] | dated 10 Dec 2025, Gazette of 11 Dec 2025 | 11 Dec 2025 |
| Removal of Difficulties Order, which changes the wording of s.9(1) and s.10(2)(c)(ii) | [ROD] para 1(2) | date of publication; Gazette dated 6 Oct 2026, signed 2026.10.07 | 6 Oct 2026 [7 Oct]. The sections it changes still commence under [COM] (c). |

- The derived dates add one year or 18 months to the publication date. Whether the anniversary day itself is the first day in force is not stated (we did not check this against the General Clauses Act, 1897).
- [COM] does not name s.1(1) (short title).
- **For this project:** every provision behind the N, C and K checks (Act s.4–9; Rules 3, 10 and 12) is in [COM] (c) or Rule 1(4), so none applies before 13 [14] May 2027. On 29 Nov 2026 the only provisions that took effect at the one-year mark are the Consent Manager ones (s.6(9), s.27(1)(d), Rule 4). So the tool measures **readiness**, as `masterplan.md` section 4 says.

### A3. Commencement clauses, verbatim

> [ACT p.1][ACT] · assent: “The following Act of Parliament received the assent of the President on the 11th August, 2023 and is hereby published for general information:—”

> [ACT p.1][ACT] · s.1(2): “(2) It shall come into force on such date as the Central Government may, by notification in the Official Gazette, appoint and different dates may be appointed for different provisions of this Act and any reference in any such provision to the commencement of this Act shall be construed as a reference to the coming into force of that provision.”

> [COM p.2][COM] · G.S.R. 843(E): “G.S.R. 843(E).–––In exercise of the powers conferred by sub-section (2) of section 1 of the Digital Personal Data Protection Act, 2023 (22 of 2023), the Central Government hereby appoints— (a) the date of publication of this notification in the Official Gazette as the date on which the provisions of sub-section (2) of section 1, section 2, sections 18 to 26 sections 35, 38, 39, 40, 41, 42, 43, and sub-sections (1) and (3) of section 44 of the said Act shall come into force; (b) one year from the date of publication of this gazette on which the provisions of sub-section (9) of section 6 and clause (d) of sub-section (1) of section 27 of the said Act shall come into force. (c) eighteen months from the date of publication of this gazette, on which the provision of sections 3 to 5, sub-sections (1) to (8) and (10) of section 6,sections 7 to 10, sections 11 to 17, section 27 except clause (d) of sub-section (1) of the said section, sections 28 to 34, 36, 37 and sub-section (2) of section 44 of the said Act shall come into force.”

> [BRD p.2][BRD] · G.S.R. 844(E): “the Central Government hereby establishes, the Data Protection Board of India, to exercise the powers conferred on, and to perform the functions assigned to it under the said Act, with effect from the date of publication of this notification in the Official Gazette.”

> [RULES p.24][RULES] · r.1(2)–(4), as printed: “(2) Rules 1, 2 and 17 to 21 shall come into force on the date of their publication in the Official Gazette. (3) Rule 4 shall come into force one year after the date of publication of this Gazette. (4) Rules 3, 5 to 16, 22 and 23 shall come into force eighteen months after the date of publication of this Gazette.”

> [CORR p.1][CORR] · G.S.R. 892(E), item (i): “(i) in page 24,– (a) line 22, for “of this Gazette”, read “in the Official Gazette"; (b) line 24, for "of this Gazette", read "in the Official Gazette";”

On page 24 of [RULES], counting the text lines below the running head, line 22 is Rule 1(3) and line 24 is the last line of Rule 1(4). We counted the lines ourselves; the corrigendum does not name the rules. So as corrected, both clauses end "after the date of publication in the Official Gazette". The date does not change.

> [ROD p.3][ROD] · para 1(2): “(2) It shall come into force on the date of its publication in the Official Gazette.”

> [ROD p.3][ROD] · para 2(i): “(i) in section 9, in sub-section (1), for the words “ child or a person with disability,” the words “child or of a person with disability ”shall be substituted;”

---

## B. The checks

Statuses: `supported by text` = the text states what the check tests. `interpretation` = the check applies or extends the text, as the note explains. `unverified` = no official text found.

### N1. Privacy notice exists and is reachable from the home page
Section 7 cites: Act s.5; Rule 3. **Correct basis:** Act s.5(1); Rules 3(a) and 3(c).

> [ACT p.4][ACT] · s.5(1): “5. (1) Every request made to a Data Principal under section 6 for consent shall be accompanied or preceded by a notice given by the Data Fiduciary to the Data Principal, informing her,— (i) the personal data and the purpose for which the same is proposed to be processed; (ii) the manner in which she may exercise her rights under sub-section (4) of section 6 and section 13; and (iii) the manner in which the Data Principal may make a complaint to the Board, in such manner and as may be prescribed.”

> [RULES p.24][RULES] · r.3(a): “(a) be presented and be understandable independently of any other information that has been, is or may be made available by such Data Fiduciary;”

**What the text requires and how far the check goes.**
- The duty is to give a notice with, or before, each request for consent. Neither text mentions a privacy policy, a home page or a link, so "reachable from the home page" is our proxy for "the site has a notice at all".
- No notice is required where processing rests on a legitimate use (s.7) rather than consent.
- Rule 3(a) wants a notice that stands on its own. A policy page that mixes the notice into terms and conditions may be reachable and still fail Rule 3(a).
- Rule 3(c) requires the notice to give "the particular communication link" for the website or app (quoted under N4).

**Rewording:** "A privacy notice is published and reachable from the home page. This is a proxy for the notice that s.5(1) requires with or before each consent request; Rule 3(a) requires the notice to be understandable on its own."
**Status:** `interpretation`.

### N2. Notice lists the personal data collected
Section 7 cites: s.5(1); Rule 3. **Correct basis:** s.5(1)(i); Rule 3(b)(i).

> [ACT p.4][ACT] · s.5(1)(i): “(i) the personal data and the purpose for which the same is proposed to be processed;”

> [RULES p.24][RULES] · r.3(b)(i): “(b) give, in clear and plain language, a fair account of the details necessary to enable the Data Principal to give specific and informed consent for the processing of her personal data, which shall include, at the minimum, — (i) an itemised description of such personal data; and”

**Note.** The Rule sets the bar at "an itemised description", which is stricter than "lists". A generic phrase such as "information you provide" would not be itemised. The duty applies to the notice that goes with a consent request.
**Rewording:** "The notice gives an itemised description of the personal data (s.5(1)(i); Rule 3(b)(i))."
**Status:** `supported by text`.

### N3. Notice states the purposes
Section 7 cites: s.5(1); Rule 3. **Correct basis:** s.5(1)(i); Rule 3(b)(ii); and the definition in s.2(za).

> [RULES p.24][RULES] · r.3(b)(ii): “(ii) the specified purpose or purposes of, and specific description of the goods or services to be provided or uses to be enabled by, such processing; and”

> [ACT p.3][ACT] · s.2(za): “(za) “specified purpose” means the purpose mentioned in the notice given by the Data Fiduciary to the Data Principal in accordance with the provisions of this Act and the rules made thereunder; and”

**Note.** The Rule asks for two things: the purposes, and a specific description of the goods, services or uses the processing enables. The check covers only the first. By s.2(za), the purposes in the notice become the "specified purpose" against which consent (s.6(1)) is limited.
**Rewording:** "The notice states the specified purpose(s) and describes the goods, services or uses the processing enables (s.5(1)(i); Rule 3(b)(ii))."
**Status:** `supported by text`.

### N4. Notice explains how to withdraw consent
Section 7 cites: s.5(1), s.6(4). **Correct basis:** s.5(1)(ii), s.6(4) and Rule 3(c)(i). Rule 3(c)(i) is missing from section 7.

> [ACT p.4][ACT] · s.5(1)(ii): “(ii) the manner in which she may exercise her rights under sub-section (4) of section 6 and section 13; and”

> [ACT p.5][ACT] · s.6(4): “(4) Where consent given by the Data Principal is the basis of processing of personal data, such Data Principal shall have the right to withdraw her consent at any time, with the ease of doing so being comparable to the ease with which such consent was given.”

> [RULES p.24–25][RULES] · r.3(c)(i): “(c) give, the particular communication link for accessing the website or app, or both, of such Data Fiduciary, and a description of other means, if any, using which such Data Principal may— (i) withdraw her consent, with the ease of doing so being comparable to that with which such consent was given;”

**Note.**
- The notice must say how to withdraw consent, giving the link and any other means.
- Whether withdrawing really is "comparable" in ease to consenting is a question about practice, not about what the notice says; see C3.
- s.5(1)(ii) also requires the notice to explain the grievance route under s.13. That belongs to N9 in part 2.

**Rewording:** "The notice gives the link or other means by which consent can be withdrawn (s.5(1)(ii); Rule 3(c)(i))."
**Status:** `supported by text`.

### N6. Notice says how to complain to the Data Protection Board
Section 7 cites: s.5(1). **Correct basis:** s.5(1)(iii) and Rule 3(c)(iii). The Rule is missing from section 7; s.13(3) is related.

> [ACT p.4][ACT] · s.5(1)(iii): “(iii) the manner in which the Data Principal may make a complaint to the Board,”

> [RULES p.25][RULES] · r.3(c)(iii): “(iii) make a complaint to the Board.”

> [ACT p.10][ACT] · s.13(3): “(3) The Data Principal shall exhaust the opportunity of redressing her grievance under this section before approaching the Board.”

**Note.** The text is direct: the notice must say how to complain to the Board. A notice that also says the grievance route must be used first (s.13(3)) is consistent with the law, so the check must not fail it for saying so. Spotting the words "Data Protection Board" is easy; deciding whether "the manner" of complaining is actually explained takes a reading of meaning, which bears on section 7 marking N6 as Class A.
**Rewording:** "The notice explains how to complain to the Data Protection Board of India (s.5(1)(iii); Rule 3(c)(iii))."
**Status:** `supported by text`.

### N7. Notice offered in an Indian language as well as English
Section 7 cites: s.5(3), s.6(3). **Correct basis:** the same. No rule adds to it.

> [ACT p.5][ACT] · s.5(3): “(3) The Data Fiduciary shall give the Data Principal the option to access the contents of the notice referred to in sub-sections (1) and (2) in English or any language specified in the Eighth Schedule to the Constitution.”

> [ACT p.5][ACT] · s.6(3): “(3) Every request for consent under the provisions of this Act or the rules made thereunder shall be presented to the Data Principal in a clear and plain language, giving her the option to access such request in English or any language specified in the Eighth Schedule to the Constitution and providing the contact details of a Data Protection Officer, where applicable, or of any other person authorised by the Data Fiduciary to respond to any communication from the Data Principal for the purpose of exercise of her rights under the provisions of this Act.”

**Note.**
- The text gives the person an *option* to read the notice, and the consent request, "in English or any language specified in the Eighth Schedule". It can be read two ways: (a) she may pick any listed language, which means all of them must be offered; or (b) offering any one of them is enough.
- The check ("an Indian language as well as English") sits between the two. Under (a) passing the check is necessary but not sufficient. Under (b) English alone might satisfy the text, so a fail would overstate the gap. The text never says "as well as English".
- We did not fetch the Eighth Schedule, so which languages it lists is `unverified` here.
- s.6(3) applies the same language option to the consent request itself, such as a consent banner.

**Rewording:** "Indicator: the notice can be read in at least one Eighth Schedule language besides English (s.5(3); s.6(3)). The Act does not settle whether every listed language must be offered."
**Status:** `interpretation`.

### C1. No tracker requests or tracking cookies before any consent action
Section 7 cites: s.4, s.6(1). **Correct basis:** s.4(1) and s.6(1), read with the definitions in s.2(i), s.2(t) and s.2(x), and with s.7, where no listed use fits.

> [ACT p.4][ACT] · s.4(1): “4. (1) A person may process the personal data of a Data Principal only in accordance with the provisions of this Act and for a lawful purpose,— (a) for which the Data Principal has given her consent; or (b) for certain legitimate uses.”

> [ACT p.5][ACT] · s.6(1): “6. (1) The consent given by the Data Principal shall be free, specific, informed, unconditional and unambiguous with a clear affirmative action, and shall signify an agreement to the processing of her personal data for the specified purpose and be limited to such personal data as is necessary for such specified purpose.”

> [ACT p.3][ACT] · s.2(t): “(t) “personal data” means any data about an individual who is identifiable by or in relation to such data;”

> [ACT p.3][ACT] · s.2(x): “(x) “processing” in relation to personal data, means a wholly or partly automated operation or set of operations performed on digital personal data, and includes operations such as collection, recording, organisation, structuring, storage, adaptation, retrieval, use, alignment or combination, indexing, sharing, disclosure by transmission, dissemination or otherwise making available, restriction, erasure or destruction;”

> [ACT p.2][ACT] · s.2(i): “(i) “Data Fiduciary” means any person who alone or in conjunction with other persons determines the purpose and means of processing of personal data;”

**What the check rests on.** The Act never mentions cookies, trackers, devices, online identifiers or banners. C1 depends on a chain of four steps, and each one is our reading, not the text:
1. The tracker request or cookie carries data about an identifiable individual (s.2(t)). The text does not say whether a cookie ID, an IP address or a device fingerprint makes someone "identifiable". This is the weakest step.
2. Sending the request or setting the cookie is processing (s.2(x): "collection", "sharing", "disclosure by transmission").
3. No legitimate use in s.7 applies. s.7(a) covers only data the person "voluntarily provided" for the specified purpose, which background tracking arguably is not.
4. So consent is needed, and consent needs "a clear affirmative action" (s.6(1)). No such action exists before the user has done anything.

Two further limits:
- Who is the Data Fiduciary, the site or the tracker vendor, or both "in conjunction" (s.2(i))? The check does not decide this.
- s.3(b) brings in processing outside India that is connected with offering goods or services in India. Its fit to foreign trackers is also our interpretation.

**Rewording:** keep it as an indicator. "Indicator: tracker requests or tracking cookies before any consent action. This may show personal data processed without consent (s.4(1), s.6(1)), if the tracker processes personal data and no s.7 use applies; a person must judge both."
**Status:** `interpretation`.

### C2. A consent mechanism exists when trackers are present
Section 7 cites: s.6. **Correct basis:** s.4(1)(a), s.5(1), s.6(1) and s.6(3), with s.6(7) (Consent Managers) and s.6(10) (burden of proof).

> [ACT p.5][ACT] · s.6(1), the operative words: “free, specific, informed, unconditional and unambiguous with a clear affirmative action”

> [ACT p.6][ACT] · s.6(7): “(7) The Data Principal may give, manage, review or withdraw her consent to the Data Fiduciary through a Consent Manager.”

> [ACT p.6][ACT] · s.6(10): “(10) Where a consent given by the Data Principal is the basis of processing of personal data and a question arises in this regard in a proceeding, the Data Fiduciary shall be obliged to prove that a notice was given by her to the Data Principal and consent was given by such Data Principal to the Data Fiduciary in accordance with the provisions of this Act and the rules made thereunder.”

**Note.**
- The Act has no duty to run a "consent mechanism" or a banner. The duty is to have a ground for processing (s.4(1)). If the ground is consent, there must be a request (s.6(3)), a notice with or before it (s.5(1)), an affirmative action (s.6(1)), and proof of all of these (s.6(10)).
- So "trackers but no mechanism" means: *if* the trackers process personal data on the basis of consent, that consent cannot have been obtained. This inherits steps 1–3 of C1.
- One reading the check can rely on: a notice-only banner ("by continuing you agree") is not "a clear affirmative action", so such a banner should not count as a mechanism.
- Consent through a Consent Manager (s.6(7)) is lawful but invisible to the tool, so in that case the right verdict is "cannot determine".

**Rewording:** "When trackers are present, the site asks for consent through an action by the user, not a notice-only banner. Indicator for s.4(1)(a) read with s.6(1)."
**Status:** `interpretation`.

### C3. Refusing is as easy as accepting (reject on the first layer)
Section 7 cites: s.6(1), s.6(4). **Correct basis:** neither provision says this. s.6(4) and Rule 3(c)(i) are about *withdrawing* consent already given; s.6(1) requires consent to be "free".

> [ACT p.5][ACT] · s.6(4): “with the ease of doing so being comparable to the ease with which such consent was given.”

> [RULES p.25][RULES] · r.3(c)(i): “(i) withdraw her consent, with the ease of doing so being comparable to that with which such consent was given;”

> [ACT p.5][ACT] · s.6(1): “The consent given by the Data Principal shall be free,”

**Strict note.**
- **No text says that refusing must be as easy as accepting, and none mentions a "first layer".** The only comparison of ease in the Act or the Rules is between withdrawing consent and giving it.
- "Refuse as easy as accept" therefore rests on analogy. (a) It borrows from the withdrawal clause: refusing at once is like withdrawing straight away. (b) It borrows from "free" in s.6(1): an accept path far easier than the refuse path may press people into consenting. Both are arguments, not text.
- "Reject on the first layer" comes from European guidance and has no Indian source.
- A version that is closer to the text: after accepting, can the user withdraw with comparable effort, for example through a control that stays on the page? That tests s.6(4) directly. It uses the same runtime evidence (driving the banner) plus one more step. Whether to adopt it is for task 0.5 or `PARKED.md`, not this file.

**Rewording:** "Withdrawing consent is about as easy as giving it (s.6(4); Rule 3(c)(i)). Reject-on-first-layer is reported only as an indicator of 'free' consent (s.6(1)); the Act and Rules do not state it."
**Status:** `interpretation` (analogy only, for the wording as it stands).

### C4. Refusal is respected (no trackers after "reject")
Section 7 cites: s.6. **Correct basis:** s.4(1) and s.7(a), with s.6(6) for the different case of withdrawing consent given earlier.

> [ACT p.6][ACT] · s.7(a): “7. A Data Fiduciary may process personal data of a Data Principal for any of following uses, namely:— (a) for the specified purpose for which the Data Principal has voluntarily provided her personal data to the Data Fiduciary, and in respect of which she has not indicated to the Data Fiduciary that she does not consent to the use of her personal data.”

> [ACT p.5][ACT] · s.6(6): “(6) If a Data Principal withdraws her consent to the processing of personal data under sub-section (5), the Data Fiduciary shall, within a reasonable time, cease and cause its Data Processors to cease processing the personal data of such Data Principal unless such processing without her consent is required or authorised under the provisions of this Act or the rules made thereunder or any other law for the time being in force in India.”

**Note.**
- After "reject" there is no consent (s.4(1)(a)). The provision closest to the check is s.7(a): the voluntary-provision use is lost once the person "has indicated … that she does not consent". So continued tracking after reject has neither consent nor s.7(a) behind it.
- It still depends on C1 step 1 (that the trackers process personal data) and on no other s.7 use applying.
- s.6(6) allows "a reasonable time" to stop after a *withdrawal*. If the tool tests reject after an earlier accept, requests already in flight on the same page load should not on their own count as a fail.

**Rewording:** "Indicator: after the user refuses, no tracker requests or tracking cookies follow. Tracking that continues would have no consent (s.4(1)), and s.7(a) no longer applies once the user has said no."
**Status:** `interpretation`. It is the best-grounded of C1 to C4.

### C5. No pre-ticked consent boxes on forms
Section 7 cites: s.6(1). **Correct basis:** s.6(1).

> [ACT p.5][ACT] · s.6(1), the operative words: “unconditional and unambiguous with a clear affirmative action”

**Note.**
- A pre-ticked box that the user leaves alone is not an action by her, so consent recorded that way does not meet "a clear affirmative action". The Act does not mention checkboxes. This is a direct application of the words, the closest any C check comes to the text.
- Limit: the check applies only to boxes that record consent to processing personal data, so the tool must read what the box is for.

**Rewording:** "No consent to processing personal data is collected through a pre-ticked box (s.6(1): 'clear affirmative action')."
**Status:** `interpretation` (a direct reading of s.6(1)).

### C6. Forms that ask for personal data show a notice or policy link there
Section 7 cites: s.5. **Correct basis:** s.5(1) and Rule 3(a). s.7(a) limits its reach.

> [ACT p.4][ACT] · s.5(1): “Every request made to a Data Principal under section 6 for consent shall be accompanied or preceded by a notice given by the Data Fiduciary to the Data Principal,”

> [ACT p.4][ACT] · s.5(1), Illustration: “Y shall accompany or precede the request for the personal data with notice to X, describing the personal data and the purpose of its processing.”

**Note.**
- The notice duty attaches to *consent requests*, and the notice may come *before* the request. So a form with no link at that spot is not, on its own, a gap if a notice was given earlier, for example at sign-up.
- A form where the person gives data for the very thing she asks for (a contact form, an order) may rest on s.7(a), quoted under C4, rather than on consent. Then s.5(1) does not apply at all.
- A link to a general policy is our proxy. Rule 3(a), quoted under N1, suggests the notice must be understandable on its own.

**Rewording:** "Indicator: forms that ask for consent to process personal data show a notice, or a link to one, at or before the request (s.5(1)). Forms that rely on s.7(a) are out of scope."
**Status:** `interpretation`.

### K1. Notice covers children's data and parental consent
Section 7 cites: s.9; Rule 10. **Correct basis:** s.9(1), with its wording changed by [ROD]; Rule 10(1); Rule 12 and the Fourth Schedule for exemptions; s.2(f) for who is a child.

> [ACT p.8][ACT] · s.9(1), as enacted: “9. (1) The Data Fiduciary shall, before processing any personal data of a child or a person with disability who has a lawful guardian obtain verifiable consent of the parent of such child or the lawful guardian, as the case may be, in such manner as may be prescribed.”

[ROD] para 2(i) (quoted in A3) changes the words "child or a person with disability," to "child or of a person with disability". We found no official consolidated text, so the amended sentence is not quoted here.

> [ACT p.2][ACT] · s.2(f): “(f) “child” means an individual who has not completed the age of eighteen years;”

> [RULES p.27][RULES] · r.10(1): “10. Verifiable consent for processing of personal data of child.—(1) A Data Fiduciary shall adopt appropriate technical and organisational measures to ensure that verifiable consent of the parent is obtained before the processing of any personal data of a child and shall observe due diligence, for checking that the individual identifying herself as the parent is an adult who is identifiable if required in connection with compliance with any law for the time being in force in India, by reference to— (a) reliable details of identity and age of the individual available with the Data Fiduciary; or (b) details of identity and age, voluntarily provided — (i) by the individual; or (ii) through a virtual token mapped to such details, which is issued by an authorised entity.”

> [RULES p.37][RULES] · Fourth Schedule, Part B, item 6 (purpose): “For confirmation by the Data Fiduciary that the Data Principal is not a child and observance of due diligence under rule 10.”

**Note.**
- The duty is to *obtain* verifiable parental consent before processing a child's data, with due diligence that the parent is an identifiable adult. **Nothing requires the notice to mention children or parental consent**: neither s.5 nor Rule 3 lists it. K1 is therefore a disclosure proxy for readiness under s.9(1) and Rule 10. A notice that is silent on children is not by itself a gap.
- "Child" means under 18 (s.2(f)), so general sites with teenage users are in scope.
- Exemptions in Rule 12 and the Fourth Schedule switch off s.9(1) for listed fiduciaries and purposes, for example confirming that a user is not a child (Part B item 6, above).

**Rewording:** "Indicator: the policy says how the site handles personal data of children (under 18), for example by verifiable parental consent. This signals readiness for s.9(1) and Rule 10; the Act does not require the notice to say it."
**Status:** `interpretation`.

### K2. No advertising trackers on child-directed sites (sites tagged by hand)
Section 7 cites: s.9(3). **Correct basis:** s.9(3), with the exceptions in s.9(4), Rule 12 and the Fourth Schedule, and s.2(f).

> [ACT p.8][ACT] · s.9(3): “(3) A Data Fiduciary shall not undertake tracking or behavioural monitoring of children or targeted advertising directed at children.”

> [ACT p.8][ACT] · s.9(4): “(4) The provisions of sub-sections (1) and (3) shall not be applicable to processing of personal data of a child by such classes of Data Fiduciaries or for such purposes, and subject to such conditions, as may be prescribed.”

> [RULES p.29][RULES] · r.12(1): “(1) The provisions of sub-sections (1) and (3) of section 9 of the Act shall not be applicable to processing of personal data of a child by such class of Data Fiduciaries as are specified in Part A of Fourth Schedule, subject to such conditions as are specified in the said Part.”

> [RULES p.37][RULES] · Fourth Schedule, Part A, item 3 (condition): “Processing is restricted to tracking and behavioural monitoring— (a) for the educational activities of such institution; or (b) in the interests of safety of children enrolled with such institution.”

> [RULES p.37][RULES] · Fourth Schedule, Part B, item 5 (purpose): “For ensuring that any information, service or advertisement likely to cause any detrimental effect on the well-being of a child is not accessible to her.”

**Note.**
- s.9(3) is the right basis. It is a flat "shall not", with no consent exception in its text; the only way out is through s.9(4) and s.9(5). The check is a proxy that differs from the text in both directions:
  - **Narrower than the text:** s.9(3) bans *any* "tracking or behavioural monitoring" of children, not only advertising trackers. Analytics trackers could count too.
  - **Broader than the text:** an ad tracker on a child-directed site shows likely tracking of children, not that a child's data was in fact processed, since adults visit too.
- "Tracking", "behavioural monitoring" and "targeted advertising" are not defined in the Act. Only "advertisement" is defined, in the Fourth Schedule's Note, and only for that Schedule.
- Exemptions: an educational institution may track for its educational activities or for safety (Part A item 3, educational institutions; its condition is quoted above). That item does not cover targeted advertising.
- Hand-tagging must use the under-18 definition (s.2(f)), so sites aimed at teenagers count as "child-directed".

**Rewording:** "Indicator: on sites tagged as aimed at children (under 18), no tracking, behavioural-monitoring or ad-targeting requests (s.9(3)). An educational institution's own tracking for education or safety is exempt (Rule 12; Fourth Schedule Part A item 3)."
**Status:** `interpretation`. The ban itself is text; the check is a proxy for it.

### Clauses quoted above that also bear on part 2 (pointers only, no analysis)

| Check | Clause already quoted here | Still to do in task 0.5 |
|---|---|---|
| N5 rights | Rule 3(c)(ii), p.25: the notice must give the link and means to "exercise her rights under the Act" | s.11–14; Rule 14 |
| N8 contact | s.6(3), p.5: the consent request must give "the contact details of a Data Protection Officer, where applicable, or of any other person authorised […]" | s.8(9); Rule 9 (p.27, heading "Contact information of person to answer questions about processing") |
| N9 grievance | s.5(1)(ii), p.4: the notice must explain how to exercise the rights under "section 13" | s.8(10), s.13; Rule 14 |

---

## C. Section and rule numbers in `masterplan.md` section 7

**None of the numbers cited for the fourteen checks is wrong.** Several are incomplete, and for C3 the cited sections do not say what the check says.

| Check | Section 7 cites | Correction |
|---|---|---|
| N1 | s.5; Rule 3 | s.5(1); Rule 3(a), 3(c) |
| N2 | s.5(1); Rule 3 | s.5(1)(i); Rule 3(b)(i) |
| N3 | s.5(1); Rule 3 | s.5(1)(i); Rule 3(b)(ii); s.2(za) |
| N4 | s.5(1), s.6(4) | add **Rule 3(c)(i)**; s.5(1)(ii) |
| N6 | s.5(1) | s.5(1)(iii); add **Rule 3(c)(iii)**; see s.13(3) |
| N7 | s.5(3), s.6(3) | correct as cited |
| C1 | s.4, s.6(1) | s.4(1), s.6(1); rests on s.2(t), s.2(x), s.2(i), s.7 |
| C2 | s.6 | s.4(1)(a), s.5(1), s.6(1), s.6(3), s.6(10) |
| C3 | s.6(1), s.6(4) | s.6(4) and Rule 3(c)(i) cover *withdrawal* only; nothing covers refusal or a "first layer" |
| C4 | s.6 | s.4(1), s.7(a); s.6(6) for withdrawal |
| C5 | s.6(1) | correct as cited |
| C6 | s.5 | s.5(1); Rule 3(a); limited by s.7(a) |
| K1 | s.9; Rule 10 | s.9(1), with wording changed by **S.O. 5458(E)** of 5 Oct 2026; Rule 10(1); Rule 12 and Fourth Schedule |
| K2 | s.9(3) | s.9(3); add s.9(4), **Rule 12** and **Fourth Schedule** (exemptions) |
| Section 4 timeline | "Rules notified 13 or 14 Nov 2025" | Gazette dated **13 Nov 2025**; e-Gazette upload and PIB on 14 Nov 2025. Consent Manager provisions 13 [14] Nov 2026, main obligations 13 [14] May 2027, as section 4 says. Add the corrigendum G.S.R. 892(E) and the Removal of Difficulties Order S.O. 5458(E). |

Part 2 numbers, checked only against rule headings and not analysed: Rule 6 "Reasonable security safeguards", Rule 7 "Intimation of personal data breach", Rule 8 "Time period for specified purpose to be deemed as no longer being served", Rule 9 contact information, Rule 14 "Rights of Data Principals". These match S1, B1, R1, N8 and N5/N9.

**Totals:** 4 `supported by text` (N2, N3, N4, N6); 10 `interpretation` (N1, N7, C1–C6, K1, K2); 0 `unverified`. Unverified sub-points: which date counts as "publication" (13 or 14 Nov 2025); the exact first day in force after one year and after 18 months; which languages the Eighth Schedule lists; whether any amendment to the Rules was notified after December 2025.

[ACT]: https://egazette.gov.in/WriteReadData/2023/248045.pdf
[ACT-M]: https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf
[COM]: https://egazette.gov.in/WriteReadData/2025/267647.pdf
[BRD]: https://egazette.gov.in/WriteReadData/2025/267648.pdf
[BRD2]: https://egazette.gov.in/WriteReadData/2025/267649.pdf
[RULES]: https://egazette.gov.in/WriteReadData/2025/267650.pdf
[RULES-M]: https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf
[CORR]: https://egazette.gov.in/WriteReadData/2025/268455.pdf
[CORR-M]: https://www.meity.gov.in/static/uploads/2025/12/3c7ebbae0e5456f493f486e6845df86b.pdf
[ROD]: https://egazette.gov.in/WriteReadData/2026/276885.pdf
[PIB]: https://www.pib.gov.in/PressReleasePage.aspx?PRID=2190014
