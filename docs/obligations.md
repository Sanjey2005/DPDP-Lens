# DPDP obligations: catalogue v0.1

Tasks 0.4 and 0.5. Read on 29 Nov 2026 from the official Gazette text. **Not legal advice.** This file finds and quotes the text behind each check in `masterplan.md` section 7. It does not decide whether anyone complies.

How to read it:
- Quote lines (`>`) are verbatim, copied from text extracted from the official PDFs. Line breaks are joined and `[…]` marks a cut. Everything else is our own note.
- Page numbers are the Gazette's printed page numbers; for these PDFs they equal the PDF page index. The Rules Gazette is bilingual: pages 1–23 are Hindi and pages 24–41 are English. All quotes are from the English text.
- **Basis tag.** `stated in the law` = the text states what the check tests (how the tool detects it is still our method). `our reading` = the check applies, narrows or proxies the text, as its note explains. `unverified` = no official text found.
- **Class** as in section 7: A = decided from facts the tool observes; B = needs a reading of meaning or a judgement, so the tool reports an indicator.
- "Derived" means we calculated it; the text does not state it.

## Sources (all official, fetched 29 Nov 2026)

| Key | Instrument | Gazette issue | eGazette ID | Pages |
|---|---|---|---|---|
| [ACT] | Digital Personal Data Protection Act, 2023 (No. 22 of 2023) | Extraordinary, Part II Sec. 1, No. 25, Friday 11 Aug 2023 | CG-DL-E-12082023-248045 | 21 |
| [COM] | G.S.R. 843(E), dated 13 Nov 2025: commencement of the Act (under s.1(2)) | Extraordinary, Part II Sec. 3(i), No. 757, Thursday 13 Nov 2025 | CG-DL-E-14112025-267647 | 2 |
| [BRD] | G.S.R. 844(E), dated 13 Nov 2025: establishes the Board (s.18). G.S.R. 845(E) ([BRD2]): the Board has four members (s.19) | Nos. 758 and 759, 13 Nov 2025 | …-267648, …-267649 | 2 each |
| [RULES] | G.S.R. 846(E), dated 13 Nov 2025: Digital Personal Data Protection Rules, 2025 | Extraordinary, Part II Sec. 3(i), No. 760, Thursday 13 Nov 2025 | CG-DL-E-14112025-267650 | 41 |
| [CORR] | G.S.R. 892(E), dated 10 Dec 2025: corrigenda to G.S.R. 846(E) | Extraordinary, Part II Sec. 3(i), No. 806, Thursday 11 Dec 2025 | CG-DL-E-12122025-268455 | 1 |
| [ROD] | S.O. 5458(E), dated 5 Oct 2026: Digital Personal Data Protection (Removal of Difficulties) Order, 2026 (under s.43(1)) | Extraordinary, Part II Sec. 3(ii), No. 5248, Tuesday 6 Oct 2026 | CG-DL-E-07102026-276885 | 3 |

- The MeitY copies of the Act ([ACT-M]), the Rules ([RULES-M]) and the corrigendum ([CORR-M]) are byte-identical to the eGazette files (same SHA-256).
- **Fetch note.** `egazette.gov.in` serves its certificate without the Let's Encrypt intermediate (YR1), so a plain `curl` fails with "unable to get local issuer certificate". The files were fetched with certificate checking still on, by adding that intermediate from its published address (`http://yr1.i.lencr.org/`). Use `pdftotext -raw` to check quotes: layout mode interleaves margin notes and table columns.
- **Searched for and not found** (web search, 29 Nov 2026): any amendment to the Rules, or change to the commencement dates, after G.S.R. 892(E). Commentary reports a January 2026 consultation on shortening the 18-month period. We did not search the eGazette index itself, so this absence is **not proven**.
- The corrigendum fixes eight printing slips (pages 24, 29, 32, 34, 38). It does not touch any clause quoted below except Rule 1(3)–(4), and it does not fix Rule 14(3) (see N9).

---

## 1. Commencement dates

### 13 or 14 November 2025?

| Evidence | Points to |
|---|---|
| Each notification's date line: "New Delhi, the 13th November, 2025" ([COM], [BRD], [RULES] p.24) | 13 Nov |
| Gazette masthead of [COM] and [RULES]: "NEW DELHI, THURSDAY, NOVEMBER 13, 2025" | 13 Nov |
| Date part of the eGazette IDs (CG-DL-E-**14112025**-…) | 14 Nov |
| Digital signature on the eGazette PDFs: [COM] 2025.11.14 10:37:23 IST; [RULES] 2025.11.14 10:43:53 IST | 14 Nov |
| PIB press release ([PIB]), posted 14 Nov 2025 at 3:42 PM, which says the Rules were notified on that day | 14 Nov (official, but not the Gazette) |
| The Act shows the same pattern: masthead and assent 11 Aug 2023, eGazette ID CG-DL-E-**12082023**-248045 | ID date = upload date |

**Settled from the Gazette:** the issue carrying the Rules and the commencement notification is dated **Thursday 13 November 2025**. 14 November 2025 is when the e-Gazette copies were signed and uploaded, and when PIB announced them.
**Unverified (a legal question):** which of the two counts as "the date of publication" for the one-year and 18-month periods. The table uses 13 Nov, with 14 Nov in brackets.

### Dates table

| What | Source and clause | Date in the text | Calendar date |
|---|---|---|---|
| President's assent; Act in the Gazette | [ACT] p.1 | 11 Aug 2023, Gazette No. 25 | 11 Aug 2023 |
| How the Act commences | [ACT] s.1(2), p.1 | dates set by notification | see the rows below |
| Act s.1(2), 2, 18–26, 35, 38–43, 44(1) and 44(3) | [COM] clause (a) | date of publication | 13 Nov 2025 [14 Nov] |
| Board established | [BRD] | date of publication | 13 Nov 2025 [14 Nov] |
| Act s.6(9) (Consent Manager registration) and 27(1)(d) | [COM] clause (b) | one year from publication | 13 Nov 2026 [14 Nov] (derived) |
| Act s.3–5, 6(1)–(8), 6(10), 7–10, 11–17, 27 except 27(1)(d), 28–34, 36, 37 and 44(2) | [COM] clause (c) | eighteen months from publication | 13 May 2027 [14 May] (derived) |
| Rules 1, 2 and 17–21 (title, definitions, Board) | [RULES] r.1(2) | date of publication | 13 Nov 2025 [14 Nov] |
| Rule 4 (Consent Managers) | [RULES] r.1(3), as corrected by [CORR] | one year after publication | 13 Nov 2026 [14 Nov] (derived) |
| Rules 3, 5–16, 22 and 23 | [RULES] r.1(4), as corrected by [CORR] | eighteen months after publication | 13 May 2027 [14 May] (derived) |
| Corrigendum to the Rules | [CORR] | dated 10 Dec 2025, Gazette of 11 Dec 2025 | 11 Dec 2025 |
| Removal of Difficulties Order (changes the wording of s.9(1) and s.10(2)(c)(ii)) | [ROD] para 1(2) | date of publication; Gazette dated 6 Oct 2026, signed 2026.10.07 | 6 Oct 2026 [7 Oct]. The sections it changes still commence under [COM] (c). |

- The derived dates add one year or 18 months to the publication date. Whether the anniversary day itself is the first day in force is not stated (not checked against the General Clauses Act, 1897).
- [COM] does not name s.1(1) (short title).
- **For this project:** every provision behind every check in this catalogue (Act s.4–14 and 16; Rules 3 and 6–15) is in [COM] (c) or Rule 1(4), so none applies before 13 [14] May 2027. On 29 Nov 2026 the only provisions that took effect at the one-year mark are the Consent Manager ones (s.6(9), s.27(1)(d), Rule 4). So the tool measures **readiness**, as `masterplan.md` section 4 says.

### Commencement clauses, verbatim

> [ACT p.1][ACT] · assent: “The following Act of Parliament received the assent of the President on the 11th August, 2023 and is hereby published for general information:—”

> [ACT p.1][ACT] · s.1(2): “(2) It shall come into force on such date as the Central Government may, by notification in the Official Gazette, appoint and different dates may be appointed for different provisions of this Act and any reference in any such provision to the commencement of this Act shall be construed as a reference to the coming into force of that provision.”

> [COM p.2][COM] · G.S.R. 843(E): “G.S.R. 843(E).–––In exercise of the powers conferred by sub-section (2) of section 1 of the Digital Personal Data Protection Act, 2023 (22 of 2023), the Central Government hereby appoints— (a) the date of publication of this notification in the Official Gazette as the date on which the provisions of sub-section (2) of section 1, section 2, sections 18 to 26 sections 35, 38, 39, 40, 41, 42, 43, and sub-sections (1) and (3) of section 44 of the said Act shall come into force; (b) one year from the date of publication of this gazette on which the provisions of sub-section (9) of section 6 and clause (d) of sub-section (1) of section 27 of the said Act shall come into force. (c) eighteen months from the date of publication of this gazette, on which the provision of sections 3 to 5, sub-sections (1) to (8) and (10) of section 6,sections 7 to 10, sections 11 to 17, section 27 except clause (d) of sub-section (1) of the said section, sections 28 to 34, 36, 37 and sub-section (2) of section 44 of the said Act shall come into force.”

> [BRD p.2][BRD] · G.S.R. 844(E): “the Central Government hereby establishes, the Data Protection Board of India, to exercise the powers conferred on, and to perform the functions assigned to it under the said Act, with effect from the date of publication of this notification in the Official Gazette.”

> [RULES p.24][RULES] · r.1(2)–(4), as printed: “(2) Rules 1, 2 and 17 to 21 shall come into force on the date of their publication in the Official Gazette. (3) Rule 4 shall come into force one year after the date of publication of this Gazette. (4) Rules 3, 5 to 16, 22 and 23 shall come into force eighteen months after the date of publication of this Gazette.”

> [CORR p.1][CORR] · G.S.R. 892(E), item (i): “(i) in page 24,– (a) line 22, for “of this Gazette”, read “in the Official Gazette"; (b) line 24, for "of this Gazette", read "in the Official Gazette";”

On page 24 of [RULES], counting the text lines below the running head, line 22 is Rule 1(3) and line 24 is the last line of Rule 1(4). We counted the lines ourselves; the corrigendum does not name the rules. So as corrected, both clauses end "after the date of publication in the Official Gazette". The date does not change.

> [ROD p.3][ROD] · para 1(2): “(2) It shall come into force on the date of its publication in the Official Gazette.”

> [ROD p.3][ROD] · para 2(i): “(i) in section 9, in sub-section (1), for the words “ child or a person with disability,” the words “child or of a person with disability ”shall be substituted;”

> [ROD p.3][ROD] · para 2(ii): “(ii) in section 10, in sub-section (2), in clause (c), in sub-clause (ii), for the word “audit”, the words “data audit” shall be substituted;”

---

## 2. Catalogue v0.1 at a glance

| ID | Check (v0.1 wording, short) | Legal basis | Basis tag | Class | Evidence |
|---|---|---|---|---|---|
| N1 | A privacy notice is published and reachable from the home page (proxy for the s.5(1) notice) | s.5(1); Rule 3(a), 3(c) | our reading | A | site structure + page text |
| N2 | Notice gives an itemised description of the personal data | s.5(1)(i); Rule 3(b)(i) | stated in the law | B | policy |
| N3 | Notice states the purposes and the goods, services or uses they enable | s.5(1)(i); Rule 3(b)(ii); s.2(za) | stated in the law | B | policy |
| N4 | Notice gives the link or other means to withdraw consent | s.5(1)(ii), s.6(4); Rule 3(c)(i) | stated in the law | B | policy |
| N5 | Notice gives the means to exercise rights, and the site publishes how to make a rights request | Rule 3(c)(ii), Rule 14(1); s.11(1), s.12(1), s.12(3), s.14(1) | stated in the law | B | policy |
| N6 | Notice explains how to complain to the Data Protection Board | s.5(1)(iii); Rule 3(c)(iii) | stated in the law | A (B suggested) | policy |
| N7 | Indicator: notice readable in an Eighth Schedule language besides English | s.5(3), s.6(3) | our reading | B | site structure |
| N8 | Site publishes business contact information for questions about processing | s.8(9); Rule 9 | stated in the law | B | policy + site pages |
| N9 | Notice explains the grievance route, and the site publishes its response period (at most 90 days) | s.5(1)(ii), s.8(10), s.13(1)–(2); Rule 14(3) | our reading (the route alone is stated) | B | policy |
| C1 | Indicator: no tracker requests or tracking cookies before any consent action | s.4(1), s.6(1) | our reading | A (indicator) | runtime |
| C2 | When trackers are present, consent is asked through a user action, not a notice-only banner | s.4(1)(a), s.5(1), s.6(1), s.6(3), s.6(10) | our reading | A | runtime |
| C3 | Withdrawing consent is about as easy as giving it | s.6(4); Rule 3(c)(i) | stated in the law | B | runtime |
| C3b | Unscored indicator: reject is offered on the first layer | s.6(1) "free", by analogy only | our reading | B (unscored) | runtime |
| C4 | Indicator: no tracker requests or tracking cookies after the user refuses | s.4(1), s.7(a); s.6(6) | our reading | A | runtime |
| C5 | No consent to processing personal data is collected through a pre-ticked box | s.6(1) | our reading | A | page |
| C6 | Indicator: consent forms show a notice, or a link to one, at or before the request | s.5(1); Rule 3(a); limited by s.7(a) | our reading | B (indicator) | page |
| K1 | Indicator: the policy says how children's (under 18) data is handled, e.g. parental consent | s.9(1) as changed by S.O. 5458(E); Rule 10(1); Rule 12; s.2(f) | our reading | B (indicator) | policy |
| K2 | Indicator: no tracking or ad-targeting requests on sites tagged as aimed at under-18s | s.9(3), s.9(4); Rule 12; Fourth Schedule | our reading | B | runtime |
| R1 | Indicator: the policy states how long data is kept or when it is erased | s.8(7), s.8(8); Rule 8; Third Schedule | our reading | B | policy |
| B1 | Indicator: the policy says affected users will be told of a breach | s.8(6); Rule 7(1) | our reading | B | policy |
| S1 | Signal: pages that collect personal data are served and submitted only over HTTPS; HSTS reported alongside | s.8(5); Rule 6(1)(a) | our reading | A (signal) | runtime |
| X1 | Trackers observed, and what they collect, match what the notice says about data, purposes and sharing | s.5(1)(i); Rule 3(b)(i)–(ii); s.6(1); s.11(1)(b) | our reading | B | policy + runtime |
| X2 | Personal data asked for in consent forms is itemised in the notice | s.5(1)(i); Rule 3(b)(i) | our reading | B | policy + page |
| X3 | Data the app's permissions and tracker libraries can collect is covered by the notice | s.5(1)(i); Rule 3(b)(i)–(ii) | our reading | B | policy + APK |

**Totals (scored checks):** 7 `stated in the law` (N2, N3, N4, N5, N6, N8, C3); 16 `our reading` (N1, N7, N9, C1, C2, C4, C5, C6, K1, K2, R1, B1, S1, X1, X2, X3); 0 `unverified`. C3b is an extra unscored indicator.

**Changes from v0:**
- Every check carries a basis tag (section 7, change 1).
- C3 now tests withdrawal against giving consent; "reject on the first layer" is kept as the unscored indicator C3b (change 2).
- K1 and C6 are worded as indicators (change 3).
- The other wordings above are the narrower ones this reading proposes, so that each says only what its clause supports. None changes the evidence a check needs.
- Suggested, not applied: N6 to Class B (see its note); split N9 into the grievance route (`stated in the law`) and the response period (`our reading`).

---

## 3. The checks

### N1. Privacy notice exists and is reachable from the home page
v0 basis: Act s.5; Rule 3. **Basis:** s.5(1); Rules 3(a) and 3(c). **Tag:** our reading.

> [ACT p.4][ACT] · s.5(1): “5. (1) Every request made to a Data Principal under section 6 for consent shall be accompanied or preceded by a notice given by the Data Fiduciary to the Data Principal, informing her,— (i) the personal data and the purpose for which the same is proposed to be processed; (ii) the manner in which she may exercise her rights under sub-section (4) of section 6 and section 13; and (iii) the manner in which the Data Principal may make a complaint to the Board, in such manner and as may be prescribed.”

> [RULES p.24][RULES] · r.3(a): “(a) be presented and be understandable independently of any other information that has been, is or may be made available by such Data Fiduciary;”

- The duty is a notice with, or before, each consent request. Neither text mentions a privacy policy, a home page or a link, so "reachable from the home page" is our proxy for "the site has a notice at all".
- No notice is required where processing rests on a legitimate use (s.7) rather than consent.
- Rule 3(a) wants a notice that stands on its own; a policy mixed into terms and conditions may be reachable and still fail it. Rule 3(c) requires the notice to give "the particular communication link" (quoted under N4).

**v0.1:** "A privacy notice is published and reachable from the home page. This is a proxy for the notice s.5(1) requires with or before each consent request; Rule 3(a) requires it to be understandable on its own."

### N2. Notice lists the personal data collected
v0 basis: s.5(1); Rule 3. **Basis:** s.5(1)(i); Rule 3(b)(i). **Tag:** stated in the law.

> [ACT p.4][ACT] · s.5(1)(i): “(i) the personal data and the purpose for which the same is proposed to be processed;”

> [RULES p.24][RULES] · r.3(b)(i): “(b) give, in clear and plain language, a fair account of the details necessary to enable the Data Principal to give specific and informed consent for the processing of her personal data, which shall include, at the minimum, — (i) an itemised description of such personal data; and”

- "An itemised description" is stricter than "lists": a generic phrase such as "information you provide" is not itemised. The duty applies to the notice that goes with a consent request.

**v0.1:** "The notice gives an itemised description of the personal data (s.5(1)(i); Rule 3(b)(i))."

### N3. Notice states the purposes
v0 basis: s.5(1); Rule 3. **Basis:** s.5(1)(i); Rule 3(b)(ii); s.2(za). **Tag:** stated in the law.

> [RULES p.24][RULES] · r.3(b)(ii): “(ii) the specified purpose or purposes of, and specific description of the goods or services to be provided or uses to be enabled by, such processing; and”

> [ACT p.3][ACT] · s.2(za): “(za) “specified purpose” means the purpose mentioned in the notice given by the Data Fiduciary to the Data Principal in accordance with the provisions of this Act and the rules made thereunder; and”

- The Rule asks for the purposes and a specific description of the goods, services or uses they enable; v0 covered only the first. The purposes in the notice become the "specified purpose" that limits consent (s.6(1)).

**v0.1:** "The notice states the specified purpose(s) and describes the goods, services or uses the processing enables (s.5(1)(i); Rule 3(b)(ii))."

### N4. Notice explains how to withdraw consent
v0 basis: s.5(1), s.6(4). **Basis:** s.5(1)(ii), s.6(4); Rule 3(c)(i). **Tag:** stated in the law.

> [ACT p.4][ACT] · s.5(1)(ii): “(ii) the manner in which she may exercise her rights under sub-section (4) of section 6 and section 13; and”

> [ACT p.5][ACT] · s.6(4): “(4) Where consent given by the Data Principal is the basis of processing of personal data, such Data Principal shall have the right to withdraw her consent at any time, with the ease of doing so being comparable to the ease with which such consent was given.”

> [RULES p.24–25][RULES] · r.3(c)(i): “(c) give, the particular communication link for accessing the website or app, or both, of such Data Fiduciary, and a description of other means, if any, using which such Data Principal may— (i) withdraw her consent, with the ease of doing so being comparable to that with which such consent was given;”

- The notice must give the link and any other means to withdraw. Whether withdrawing really is of "comparable" ease is a question of practice: that is C3.

**v0.1:** "The notice gives the link or other means by which consent can be withdrawn (s.5(1)(ii); Rule 3(c)(i))."

### N5. Notice explains how to use rights (access, correction, erasure, nomination)
v0 basis: s.11–14; Rule 14. **Basis:** Rule 3(c)(ii) (what the notice must give); Rule 14(1) (what the site must publish); the rights in s.11(1), s.12(1) and (3), s.14(1). s.13 belongs to N9. **Tag:** stated in the law.

> [RULES p.25][RULES] · r.3(c)(ii): “(ii) exercise her rights under the Act; and”

> [RULES p.29–30][RULES] · r.14(1): “14. Rights of Data Principals. — (1) For enabling Data Principals to exercise their rights under the Act, the Data Fiduciary and, where applicable, the Consent Manager, shall prominently publish on its website or app, or both, as the case may be, — (a) the details of the means using which a Data Principal may make a request for the exercise of such rights; and (b) the particulars, if any, such as the username or other identifier of such a Data Principal, which may be required to identify her under its terms of service.”

> [ACT p.9][ACT] · s.11(1), opening: “11. (1) The Data Principal shall have the right to obtain from the Data Fiduciary to whom she has previously given consent, including consent as referred to in clause (a) of section 7 (hereinafter referred to as the said Data Fiduciary), for processing of personal data, upon making to it a request in such manner as may be prescribed,—”

> [ACT p.10][ACT] · s.12(1): “12. (1) A Data Principal shall have the right to correction, completion, updating and erasure of her personal data for the processing of which she has previously given consent, including consent as referred to in clause (a) of section 7, in accordance with any requirement or procedure under any law for the time being in force.”

> [ACT p.10][ACT] · s.14(1): “14. (1) A Data Principal shall have the right to nominate, in such manner as may be prescribed, any other individual, who shall, in the event of death or incapacity of the Data Principal, exercise the rights of the Data Principal in accordance with the provisions of this Act and the rules made thereunder.”

- Two direct duties: the notice gives the link and other means to "exercise her rights under the Act" (Rule 3(c) opening is quoted under N4), and the site or app "prominently" publishes how to make a rights request and which identifier is needed (Rule 14(1)).
- s.5(1)(ii) on its own names only withdrawal (s.6(4)) and grievance (s.13). Rule 3(c)(ii) is what widens the notice to all rights.
- **Neither text requires each right to be named.** Scoring access, correction, erasure and nomination one by one would be stricter than the text; report which are named, score whether the means are given.
- Rule 14(1) is a duty on the site or app, so a separate rights page on the same site also counts. "Prominently" is not defined; the tool can test presence only.

**v0.1:** "The notice gives the link or other means to exercise rights under the Act (Rule 3(c)(ii)), and the site publishes how to make a rights request (Rule 14(1)(a)). Which rights are named (access s.11, correction and erasure s.12, nomination s.14) is reported, not scored separately."

### N6. Notice says how to complain to the Data Protection Board
v0 basis: s.5(1). **Basis:** s.5(1)(iii); Rule 3(c)(iii); see s.13(3). **Tag:** stated in the law.

> [ACT p.4][ACT] · s.5(1)(iii): “(iii) the manner in which the Data Principal may make a complaint to the Board,”

> [RULES p.25][RULES] · r.3(c)(iii): “(iii) make a complaint to the Board.”

> [ACT p.10][ACT] · s.13(3): “(3) The Data Principal shall exhaust the opportunity of redressing her grievance under this section before approaching the Board.”

- A notice that also says the grievance route comes first (s.13(3)) is consistent with the law and must not fail for saying so.
- Spotting "Data Protection Board" is easy; deciding whether "the manner" of complaining is explained needs a reading of meaning. Hence the suggestion to move N6 to Class B.

**v0.1:** "The notice explains how to complain to the Data Protection Board of India (s.5(1)(iii); Rule 3(c)(iii))."

### N7. Notice offered in an Indian language as well as English
v0 basis: s.5(3), s.6(3), correct as cited. **Tag:** our reading.

> [ACT p.5][ACT] · s.5(3): “(3) The Data Fiduciary shall give the Data Principal the option to access the contents of the notice referred to in sub-sections (1) and (2) in English or any language specified in the Eighth Schedule to the Constitution.”

> [ACT p.5][ACT] · s.6(3): “(3) Every request for consent under the provisions of this Act or the rules made thereunder shall be presented to the Data Principal in a clear and plain language, giving her the option to access such request in English or any language specified in the Eighth Schedule to the Constitution and providing the contact details of a Data Protection Officer, where applicable, or of any other person authorised by the Data Fiduciary to respond to any communication from the Data Principal for the purpose of exercise of her rights under the provisions of this Act.”

- The person gets an *option* to read the notice and the consent request "in English or any language specified in the Eighth Schedule". Read (a): she may pick any listed language, so all must be offered; read (b): offering any one is enough. The text never says "as well as English". Under (a) passing the check is necessary but not sufficient; under (b) English alone might satisfy the text, so a fail would overstate the gap.
- We did not fetch the Eighth Schedule, so its list of languages is `unverified` here.

**v0.1:** "Indicator: the notice can be read in at least one Eighth Schedule language besides English (s.5(3); s.6(3)). The Act does not settle whether every listed language must be offered."

### N8. Contact for data questions is published
v0 basis: s.8(9); Rule 9, correct as cited; see also s.6(3) (under N7) and s.10(2)(a). **Tag:** stated in the law.

> [ACT p.8][ACT] · s.8(9): “(9) A Data Fiduciary shall publish, in such manner as may be prescribed, the business contact information of a Data Protection Officer, if applicable, or a person who is able to answer on behalf of the Data Fiduciary, the questions, if any, raised by the Data Principal about the processing of her personal data.”

> [RULES p.27][RULES] · r.9: “9. Contact information of person to answer questions about processing.— Every Data Fiduciary shall prominently publish on its website or app, and mention in every response to a communication for the exercise of the rights of a Data Principal under the Act, the business contact information of the Data Protection Officer, if applicable, or a person who is able to answer on behalf of the Data Fiduciary the questions of the Data Principal about the processing of her personal data.”

> [ACT p.9][ACT] · s.10(2)(a), opening: “(2) The Significant Data Fiduciary shall— (a) appoint a Data Protection Officer who shall—”

- Direct: the site or app must prominently publish business contact information of a person who can answer questions about processing, or of the Data Protection Officer "if applicable". Only Significant Data Fiduciaries must appoint one (s.10(2)(a)), so a missing DPO is not a gap for others.
- "Business contact information" is not defined. The tool can test that a contact is published and is meant for data or privacy questions, not that the person can in fact answer.
- Rule 9 covers the whole site or app, so a contact page counts as well as the policy: this is why N8 is a fusion case in RQ2.

**v0.1:** "The site publishes business contact information of a person, or the Data Protection Officer, who answers questions about the processing of personal data (s.8(9); Rule 9)."

### N9. Grievance mechanism and response time are published
v0 basis: s.8(10), s.13; Rule 14. **Basis:** s.5(1)(ii) (under N4), s.8(10), s.13(1)–(2); Rule 14(3). **Tag:** our reading, because of the response period; the grievance route alone is stated in the law.

> [ACT p.8][ACT] · s.8(10): “(10) A Data Fiduciary shall establish an effective mechanism to redress the grievances of Data Principals.”

> [ACT p.10][ACT] · s.13(1)–(2): “13. (1) A Data Principal shall have the right to have readily available means of grievance redressal provided by a Data Fiduciary or Consent Manager in respect of any act or omission of such Data Fiduciary or Consent Manager regarding the performance of its obligations in relation to the personal data of such Data Principal or the exercise of her rights under the provisions of this Act and the rules made thereunder. (2) The Data Fiduciary or Consent Manager shall respond to any grievances referred to in sub-section (1) within such period as may be prescribed from the date of its receipt for all or any class of Data Fiduciaries.”

> [RULES p.30][RULES] · r.14(3), as printed: “(3) Every Data Fiduciary and Consent Manager shall prominently publish on its website or app, or both, as the case may be, within a reasonable period not exceeding ninety days under its grievance redressal system for responding to the grievances of Data Principals and shall, for ensuring the effectiveness of the system in responding within such period, implement appropriate technical and organisational measures.”

- **Route: stated.** The notice must explain how to use the s.13 right (s.5(1)(ii)), and s.13(1) gives a right to "readily available means".
- **Response period: our reading.** Rule 14(3) is defective as printed: "publish" has no object. The likely meaning is that the site must publish the period for responding to grievances, and that the period may not exceed ninety days. [CORR] does not correct this sentence. So both "a period is published" and "it is at most 90 days" rest on our reading.
- The tool can test that a period is stated and compare it with 90 days. It cannot test that the mechanism is "effective" (s.8(10)).

**v0.1:** "The notice explains how to raise a grievance with the site (s.5(1)(ii), s.13(1)), and the site publishes the period within which it responds: at most ninety days, on our reading of Rule 14(3)."

### C1. No tracker requests or tracking cookies before any consent action
v0 basis: s.4, s.6(1). **Basis:** s.4(1), s.6(1), read with s.2(i), s.2(t), s.2(x) and s.7. **Tag:** our reading.

> [ACT p.4][ACT] · s.4(1): “4. (1) A person may process the personal data of a Data Principal only in accordance with the provisions of this Act and for a lawful purpose,— (a) for which the Data Principal has given her consent; or (b) for certain legitimate uses.”

> [ACT p.5][ACT] · s.6(1): “6. (1) The consent given by the Data Principal shall be free, specific, informed, unconditional and unambiguous with a clear affirmative action, and shall signify an agreement to the processing of her personal data for the specified purpose and be limited to such personal data as is necessary for such specified purpose.”

> [ACT p.3][ACT] · s.2(t): “(t) “personal data” means any data about an individual who is identifiable by or in relation to such data;”

> [ACT p.3][ACT] · s.2(x): “(x) “processing” in relation to personal data, means a wholly or partly automated operation or set of operations performed on digital personal data, and includes operations such as collection, recording, organisation, structuring, storage, adaptation, retrieval, use, alignment or combination, indexing, sharing, disclosure by transmission, dissemination or otherwise making available, restriction, erasure or destruction;”

> [ACT p.2][ACT] · s.2(i): “(i) “Data Fiduciary” means any person who alone or in conjunction with other persons determines the purpose and means of processing of personal data;”

**The Act never mentions cookies, trackers, devices, online identifiers or banners.** C1 rests on four steps, each our reading:
1. The tracker request or cookie carries data about an identifiable individual (s.2(t)). The text does not say whether a cookie ID, IP address or fingerprint makes someone "identifiable". This is the weakest step.
2. Sending the request or setting the cookie is processing (s.2(x): "collection", "sharing", "disclosure by transmission").
3. No s.7 use applies. s.7(a) covers only data the person "voluntarily provided", which background tracking arguably is not.
4. So consent is needed, and it needs "a clear affirmative action" (s.6(1)), which cannot exist before the user acts.

Also open: whether the site, the vendor or both are the Data Fiduciary (s.2(i)); and how far s.3(b) reaches foreign trackers.

**v0.1:** "Indicator: tracker requests or tracking cookies before any consent action. This may show personal data processed without consent (s.4(1), s.6(1)) if the tracker processes personal data and no s.7 use applies; a person must judge both."

### C2. A consent mechanism exists when trackers are present
v0 basis: s.6. **Basis:** s.4(1)(a), s.5(1), s.6(1), s.6(3), with s.6(7) and s.6(10). **Tag:** our reading.

> [ACT p.5][ACT] · s.6(1), the operative words: “free, specific, informed, unconditional and unambiguous with a clear affirmative action”

> [ACT p.6][ACT] · s.6(7): “(7) The Data Principal may give, manage, review or withdraw her consent to the Data Fiduciary through a Consent Manager.”

> [ACT p.6][ACT] · s.6(10): “(10) Where a consent given by the Data Principal is the basis of processing of personal data and a question arises in this regard in a proceeding, the Data Fiduciary shall be obliged to prove that a notice was given by her to the Data Principal and consent was given by such Data Principal to the Data Fiduciary in accordance with the provisions of this Act and the rules made thereunder.”

- No duty to run a "consent mechanism" or banner exists. The duty is a ground for processing (s.4(1)); if it is consent, there must be a request (s.6(3)), a notice (s.5(1)), an affirmative action (s.6(1)), and proof (s.6(10)). C2 inherits steps 1–3 of C1.
- A notice-only banner ("by continuing you agree") is not "a clear affirmative action", so it should not count as a mechanism.
- Consent through a Consent Manager (s.6(7)) is invisible to the tool: verdict "cannot determine".

**v0.1:** "When trackers are present, the site asks for consent through an action by the user, not a notice-only banner. Indicator for s.4(1)(a) read with s.6(1)."

### C3. Withdrawing consent is about as easy as giving it (v0: "refusing is as easy as accepting")
v0 basis: s.6(1), s.6(4). **Basis:** s.6(4); Rule 3(c)(i) (both quoted in full under N4). **Tag:** stated in the law, for the v0.1 wording.

> [ACT p.5][ACT] · s.6(4), the operative words: “with the ease of doing so being comparable to the ease with which such consent was given.”

> [RULES p.25][RULES] · r.3(c)(i): “(i) withdraw her consent, with the ease of doing so being comparable to that with which such consent was given;”

- The v0 wording had no textual basis: **no text says refusing must be as easy as accepting, and none mentions a "first layer"**. The only comparison of ease in the Act or Rules is between withdrawing consent and giving it, which is what v0.1 tests.
- The text states the comparison; how the two kinds of ease are measured and compared (for example, steps from page load to a working withdrawal control against steps to accept) is our method and should be published with the rule.
- It applies only where consent is the basis of processing (s.6(4) opening), so it inherits C1 step 1.

**v0.1:** "After accepting, the user can withdraw consent with effort comparable to giving it, for example through a control that stays reachable on the site (s.6(4); Rule 3(c)(i))."

### C3b. Reject on the first layer (unscored indicator)
**Basis:** none stated; analogy with "free" in s.6(1). **Tag:** our reading.

> [ACT p.5][ACT] · s.6(1): “The consent given by the Data Principal shall be free,”

- "Reject on the first layer" comes from European guidance and has no Indian source. The argument is that an accept path far easier than the refuse path may press people into consenting, so consent is less "free". It is reported for the study and never scored.

**v0.1:** "Unscored indicator: a reject option is offered on the banner's first layer. The Act and Rules do not require this; it bears on 'free' consent (s.6(1)) by analogy only."

### C4. Refusal is respected (no trackers after "reject")
v0 basis: s.6. **Basis:** s.4(1), s.7(a); s.6(6) for the different case of withdrawal. **Tag:** our reading.

> [ACT p.6][ACT] · s.7(a): “7. A Data Fiduciary may process personal data of a Data Principal for any of following uses, namely:— (a) for the specified purpose for which the Data Principal has voluntarily provided her personal data to the Data Fiduciary, and in respect of which she has not indicated to the Data Fiduciary that she does not consent to the use of her personal data.”

> [ACT p.5][ACT] · s.6(6): “(6) If a Data Principal withdraws her consent to the processing of personal data under sub-section (5), the Data Fiduciary shall, within a reasonable time, cease and cause its Data Processors to cease processing the personal data of such Data Principal unless such processing without her consent is required or authorised under the provisions of this Act or the rules made thereunder or any other law for the time being in force in India.”

- After "reject" there is no consent (s.4(1)(a)). s.7(a) covers only data in respect of which she "has not indicated to the Data Fiduciary that she does not consent", so refusing takes it away. It still depends on C1 step 1 and on no other s.7 use applying. The best-grounded of C1 to C4.
- s.6(6) allows "a reasonable time" after a *withdrawal*: if the tool tests reject after an earlier accept, requests already in flight on the same page load should not alone count as a fail.

**v0.1:** "Indicator: after the user refuses, no tracker requests or tracking cookies follow. Tracking that continues would have no consent (s.4(1)), and s.7(a) no longer applies once the user has said no."

### C5. No pre-ticked consent boxes on forms
v0 basis: s.6(1), correct as cited. **Tag:** our reading (a direct reading of s.6(1)).

> [ACT p.5][ACT] · s.6(1), the operative words: “unconditional and unambiguous with a clear affirmative action”

- A pre-ticked box the user leaves alone is not an action by her, so it does not meet "a clear affirmative action". The Act does not mention checkboxes, so this applies the words rather than quoting them. Only boxes that record consent to processing personal data count, so the tool must read what the box is for.

**v0.1:** "No consent to processing personal data is collected through a pre-ticked box (s.6(1): 'clear affirmative action')."

### C6. Forms that ask for personal data show a notice or policy link there
v0 basis: s.5. **Basis:** s.5(1); Rule 3(a); limited by s.7(a) (under C4). **Tag:** our reading. Worded as an indicator (section 7, change 3).

> [ACT p.4][ACT] · s.5(1): “Every request made to a Data Principal under section 6 for consent shall be accompanied or preceded by a notice given by the Data Fiduciary to the Data Principal,”

> [ACT p.4][ACT] · s.5(1), Illustration: “Y shall accompany or precede the request for the personal data with notice to X, describing the personal data and the purpose of its processing.”

- The notice attaches to *consent requests* and may come *before* them, so a form without a link is not on its own a gap if a notice was given earlier.
- A form where the person gives data for the very thing she asks for (a contact form, an order) may rest on s.7(a); then s.5(1) does not apply at all.

**v0.1:** "Indicator: forms that ask for consent to process personal data show a notice, or a link to one, at or before the request (s.5(1)). Forms that rely on s.7(a) are out of scope."

### K1. Notice covers children's data and parental consent
v0 basis: s.9; Rule 10. **Basis:** s.9(1), with its wording changed by [ROD] para 2(i) (quoted in section 1); Rule 10(1); Rule 12 and the Fourth Schedule; s.2(f). **Tag:** our reading. Worded as an indicator (section 7, change 3).

> [ACT p.8][ACT] · s.9(1), as enacted: “9. (1) The Data Fiduciary shall, before processing any personal data of a child or a person with disability who has a lawful guardian obtain verifiable consent of the parent of such child or the lawful guardian, as the case may be, in such manner as may be prescribed.”

> [ACT p.2][ACT] · s.2(f): “(f) “child” means an individual who has not completed the age of eighteen years;”

> [RULES p.27][RULES] · r.10(1): “10. Verifiable consent for processing of personal data of child.—(1) A Data Fiduciary shall adopt appropriate technical and organisational measures to ensure that verifiable consent of the parent is obtained before the processing of any personal data of a child and shall observe due diligence, for checking that the individual identifying herself as the parent is an adult who is identifiable if required in connection with compliance with any law for the time being in force in India, by reference to— (a) reliable details of identity and age of the individual available with the Data Fiduciary; or (b) details of identity and age, voluntarily provided — (i) by the individual; or (ii) through a virtual token mapped to such details, which is issued by an authorised entity.”

> [RULES p.37][RULES] · Fourth Schedule, Part B, item 6 (purpose): “For confirmation by the Data Fiduciary that the Data Principal is not a child and observance of due diligence under rule 10.”

- The duty is to *obtain* verifiable parental consent, with due diligence. **Nothing requires the notice to mention children or parental consent**: neither s.5 nor Rule 3 lists it. A notice silent on children is not by itself a gap.
- "Child" means under 18 (s.2(f)), so general sites with teenage users are in scope. Rule 12 and the Fourth Schedule switch s.9(1) off for listed fiduciaries and purposes.
- We found no official consolidated text of s.9(1) as changed by [ROD], so the amended sentence is not quoted.

**v0.1:** "Indicator: the policy says how the site handles personal data of children (under 18), for example by verifiable parental consent. This signals readiness for s.9(1) and Rule 10; the Act does not require the notice to say it."

### K2. No advertising trackers on child-directed sites (sites tagged by hand)
v0 basis: s.9(3). **Basis:** s.9(3), with s.9(4), Rule 12, the Fourth Schedule and s.2(f). **Tag:** our reading (the ban is text; the check is a proxy).

> [ACT p.8][ACT] · s.9(3): “(3) A Data Fiduciary shall not undertake tracking or behavioural monitoring of children or targeted advertising directed at children.”

> [ACT p.8][ACT] · s.9(4): “(4) The provisions of sub-sections (1) and (3) shall not be applicable to processing of personal data of a child by such classes of Data Fiduciaries or for such purposes, and subject to such conditions, as may be prescribed.”

> [RULES p.29][RULES] · r.12(1): “(1) The provisions of sub-sections (1) and (3) of section 9 of the Act shall not be applicable to processing of personal data of a child by such class of Data Fiduciaries as are specified in Part A of Fourth Schedule, subject to such conditions as are specified in the said Part.”

> [RULES p.37][RULES] · Fourth Schedule, Part A, item 3 (condition): “Processing is restricted to tracking and behavioural monitoring— (a) for the educational activities of such institution; or (b) in the interests of safety of children enrolled with such institution.”

> [RULES p.37][RULES] · Fourth Schedule, Part B, item 5 (purpose): “For ensuring that any information, service or advertisement likely to cause any detrimental effect on the well-being of a child is not accessible to her.”

- s.9(3) is a flat "shall not", with no consent exception; the way out is only s.9(4) and s.9(5). The check differs from the text both ways: **narrower** (the ban covers any tracking or behavioural monitoring, not only ad trackers) and **broader** (an ad tracker on a child-directed site shows likely, not actual, tracking of children, since adults visit too).
- "Tracking", "behavioural monitoring" and "targeted advertising" are not defined in the Act.
- An educational institution may track for education or safety (Part A item 3), not for targeted advertising. Hand-tagging must use the under-18 definition.

**v0.1:** "Indicator: on sites tagged as aimed at children (under 18), no tracking, behavioural-monitoring or ad-targeting requests (s.9(3)). An educational institution's own tracking for education or safety is exempt (Rule 12; Fourth Schedule Part A item 3)."

### R1. Notice gives a retention period or erasure rule
v0 basis: s.8(7); Rule 8. **Basis:** s.8(7), s.8(8); Rule 8(1)–(3); Third Schedule. **Tag:** our reading.

> [ACT p.7–8][ACT] · s.8(7): “(7) A Data Fiduciary shall, unless retention is necessary for compliance with any law for the time being in force,— (a) erase personal data, upon the Data Principal withdrawing her consent or as soon as it is reasonable to assume that the specified purpose is no longer being served, whichever is earlier; and (b) cause its Data Processor to erase any personal data that was made available by the Data Fiduciary for processing to such Data Processor.”

> [ACT p.8][ACT] · s.8(8): “(8) The purpose referred to in clause (a) of sub-section (7) shall be deemed to no longer be served, if the Data Principal does not–– (a) approach the Data Fiduciary for the performance of the specified purpose; and (b) exercise any of her rights in relation to such processing, for such time period as may be prescribed, and different time periods may be prescribed for different classes of Data Fiduciaries and for different purposes.”

> [RULES p.27][RULES] · r.8(1): “8. Time period for specified purpose to be deemed as no longer being served.—(1) A Data Fiduciary, who is of such class and is processing personal data for such corresponding purposes as are specified in Third Schedule, shall erase such personal data, unless its retention is necessary for compliance with any law for the time being in force, or, for the corresponding time period specified in the Third Schedule, if the Data Principal neither approaches such Data Fiduciary for the performance of the specified purpose nor exercises her rights in relation to such processing.”

> [RULES p.27][RULES] · r.8(2): “(2) At least forty-eight hours before completion of the time period for erasure of personal data under this rule, the Data Fiduciary shall inform the Data Principal that such personal data shall be erased upon completion of such period, unless she logs into her user account or otherwise initiates contact with the Data Fiduciary for the performance of the specified purpose or exercises her rights in relation to the processing of such personal data.”

> [RULES p.27][RULES] · r.8(3): “(3) Without prejudice to sub-rules (1) and (2), a Data Fiduciary shall retain, in respect of any processing of personal data undertaken by it or on its behalf by a Data Processor, such personal data, associated traffic data and other logs of the processing for a minimum period of one year from the date of such processing, for the purposes as specified in the Seventh Schedule, after which the Data Fiduciary shall cause such personal data and logs to be erased, unless further retention is required for compliance with any other law for the time being in force or notified by the Government.”

> [RULES p.35][RULES] · Third Schedule, item 1, class: “Data Fiduciary who is an e-commerce entity having not less than two crore registered users in India.”

> [RULES p.35][RULES] · Third Schedule, item 2, class: “Data Fiduciary who is an online gaming intermediary having not less than fifty lakh registered users in India.”

> [RULES p.36][RULES] · Third Schedule, item 3, class: “Data Fiduciary who is a social media intermediary having not less than two crore registered users in India.”

> [RULES p.35][RULES] · Third Schedule, item 1, time period: “Three years from the date on which the Data Principal last approached the Data Fiduciary for the performance of the specified purpose or exercise of her rights, or the commencement of the Digital Personal Data Protection Rules, 2025, whichever is latest.”

- The law requires **erasure** (s.8(7)) once consent is withdrawn or the purpose is no longer served. A fixed inactivity period is set only for three classes: e-commerce entities and social media intermediaries with at least two crore (20 million, our conversion) registered users in India, and online gaming intermediaries with at least fifty lakh (5 million). Each gets three years (items 2 and 3 repeat the item 1 wording), except for account access and stored virtual tokens.
- Rule 8(2) requires a warning at least 48 hours before such erasure. Rule 8(3) requires *keeping* personal data, traffic data and logs for at least one year, for the Seventh Schedule purposes (State use and assessing Significant Data Fiduciaries).
- **Nothing requires the notice to state a retention period or erasure rule**: s.5(1) and Rule 3 do not list it. R1 is a disclosure proxy for readiness.
- A policy that keeps data for a year to meet legal duties is consistent with Rule 8(3); the check must not fail it for that.

**v0.1:** "Indicator: the policy states how long personal data is kept, or when it is erased (readiness for s.8(7), s.8(8) and Rule 8). The Act and Rules do not require the notice to say this."

### B1. Notice commits to telling users about breaches
v0 basis: s.8(6); Rule 7, correct as cited; add s.2(u). **Tag:** our reading (section 7 already calls it a readiness signal).

> [ACT p.7][ACT] · s.8(6): “(6) In the event of a personal data breach, the Data Fiduciary shall give the Board and each affected Data Principal, intimation of such breach in such form and manner as may be prescribed.”

> [ACT p.3][ACT] · s.2(u): “(u) “personal data breach” means any unauthorised processing of personal data or accidental disclosure, acquisition, sharing, use, alteration, destruction or loss of access to personal data, that compromises the confidentiality, integrity or availability of personal data;”

> [RULES p.26][RULES] · r.7(1): “7. Intimation of personal data breach. — (1) On becoming aware of any personal data breach, the Data Fiduciary shall, to the best of its knowledge, intimate to each affected Data Principal, in a concise, clear and plain manner and without delay, through her user account or any mode of communication registered by her with the Data Fiduciary, — (a) a description of the breach, including its nature, extent and the timing of its occurrence; (b) the consequences relevant to her, that are likely to arise from the breach; (c) the measures implemented and being implemented by the Data Fiduciary, if any, to mitigate risk; (d) the safety measures that she may take to protect her interests; and (e) business contact information of a person who is able to respond on behalf of the Data Fiduciary, to queries, if any, of the Data Principal.”

- The duty is to tell each affected person "without delay" after a breach, through her account or registered contact, and to tell the Board (Rule 7(2), quoted in section 4).
- **Nothing requires the notice to promise this.** A commitment in the policy is consistent with Rule 7(1); silence is not a gap in itself.

**v0.1:** "Indicator: the policy says affected users will be told about a personal data breach (readiness for s.8(6) and Rule 7(1)). The notice is not required to say this."

### S1. Transport security signals: HTTPS enforced, forms post over HTTPS, HSTS
v0 basis: s.8(5); Rule 6, correct as cited; the clause is Rule 6(1)(a). **Tag:** our reading.

> [ACT p.7][ACT] · s.8(5): “(5) A Data Fiduciary shall protect personal data in its possession or under its control, including in respect of any processing undertaken by it or on its behalf by a Data Processor, by taking reasonable security safeguards to prevent personal data breach.”

> [RULES p.26][RULES] · r.6(1), opening and (a): “6. Reasonable security safeguards. — (1) A Data Fiduciary shall protect personal data in its possession or under its control, including in respect of any processing undertaken by it or on its behalf by a Data Processor, by taking reasonable security safeguards to prevent personal data breach, which shall include, at the minimum, — (a) appropriate data security measures, such as securing of personal data through encryption, obfuscation, masking or the use of virtual tokens mapped to that personal data;”

- The text requires "reasonable security safeguards" and, at minimum, "appropriate data security measures", naming encryption as one example. **It does not mention HTTPS, TLS, data in transit, HSTS or websites.**
- Personal data sent over plain HTTP is not secured "through encryption" in transit, which a person may judge a missing safeguard. HSTS has no hook in the text beyond "reasonable"; report it alongside, not as the core signal.
- Passing says nothing about Rule 6(1)(b)–(g) (access control, logs, backups, contracts, internal measures); those are on the not-checkable list.

**v0.1:** "Signal: pages that collect personal data are served and submitted only over HTTPS, with HSTS reported alongside. Indicator for the encryption measure in Rule 6(1)(a); the Act and Rules do not name HTTPS or HSTS."

### X1. Policy and practice agree on tracking and sharing (fusion)
v0 basis: fusion. **Rests on:** s.5(1)(i) and Rule 3(b)(i)–(ii) (quoted under N2 and N3); s.6(1) and s.2(za) (consent limited to the specified purpose); s.11(1)(b). **Tag:** our reading.

> [ACT p.9][ACT] · s.11(1)(b): “(b) the identities of all other Data Fiduciaries and Data Processors with whom the personal data has been shared by such Data Fiduciary, along with a description of the personal data so shared; and”

- Supported: the data a tracker collects, and its purpose, should fall within the notice's itemised data and purposes (Rule 3(b)), since consent covers only the specified purpose (s.6(1), s.2(za)).
- **The notice is not required to name recipients.** Rule 3(b) lists data and purposes; the identities of those it is shared with are due only on request (s.11(1)(b)). So "the policy does not name the ad network" is not a gap on its own, but "we share no data with third parties" alongside firing ad trackers is a contradiction worth flagging.
- Inherits C1 step 1.

**v0.1:** "Indicator: the trackers observed, and what they collect, are consistent with the data and purposes the notice describes and with what it says about sharing (s.5(1)(i); Rule 3(b))."

### X2. Data asked for in forms is listed in the notice (fusion)
v0 basis: fusion. **Rests on:** s.5(1)(i); Rule 3(b)(i) (both in full under N2); limited by s.7(a) (under C4). **Tag:** our reading (a direct application).

> [RULES p.24][RULES] · r.3(b)(i), the operative words: “(i) an itemised description of such personal data; and”

- A form field the notice does not cover is personal data that is not itemised. Limits: only forms that collect data on consent count (s.7(a) forms are out); a notice shown at the form itself may cover what the policy does not.

**v0.1:** "Indicator: every kind of personal data a consent-based form asks for appears in the notice's itemised description (s.5(1)(i); Rule 3(b)(i))."

### X3. App permissions and tracker libraries are disclosed in the notice (fusion)
v0 basis: fusion. **Rests on:** s.5(1)(i); Rule 3(b)(i)–(ii) (under N2 and N3). **Tag:** our reading.

> [RULES p.24–25][RULES] · r.3(c), the words that name apps: “the particular communication link for accessing the website or app, or both”

- The Rules mention apps only as a channel (Rules 3(c), 9, 14). Nothing addresses permissions or software libraries. A permission or library shows what the app *can* collect, not what it does; the notice must itemise data "proposed to be processed".

**v0.1:** "Indicator: the personal data that the app's permissions and tracker libraries can collect is covered by the notice's itemised data and purposes (s.5(1)(i); Rule 3(b))."

---

## 4. Not machine-checkable

Published with the catalogue as part of RQ1. Each obligation is real; the tool cannot test it from the outside without breaking the scanning rules (no typing, no forms, no login), or at all.

**1. Whether the data collected is really necessary.**
> [ACT p.5][ACT] · s.6(1), the last words: “and be limited to such personal data as is necessary for such specified purpose.”

Why: necessity depends on the purpose and the business. The tool sees what is collected (X2), not what is needed.

**2. Legitimate-use claims.**
> [ACT p.6][ACT] · s.7, opening: “7. A Data Fiduciary may process personal data of a Data Principal for any of following uses, namely:—”

Why: whether a use in s.7(a)–(i) applies depends on facts the tool cannot see (what the person asked for, legal duties, employment). Where one may apply, consent-based verdicts stay indicators.

**3. Data accuracy.**
> [ACT p.7][ACT] · s.8(3): “(3) Where personal data processed by a Data Fiduciary is likely to be— (a) used to make a decision that affects the Data Principal; or (b) disclosed to another Data Fiduciary, the Data Fiduciary processing such personal data shall ensure its completeness, accuracy and consistency.”

Why: it needs the stored data.

**4. Contracts with Data Processors.**
> [ACT p.7][ACT] · s.8(2): “(2) A Data Fiduciary may engage, appoint, use or otherwise involve a Data Processor to process personal data on its behalf for any activity related to offering of goods or services to Data Principals only under a valid contract.”

> [RULES p.26][RULES] · r.6(1)(f): “(f) appropriate provision in the contract entered into between such Data Fiduciary and such a Data Processor, wherever applicable, for taking reasonable security safeguards; and”

Why: contracts are private documents.

**5. Internal security controls and logs.**
> [RULES p.26][RULES] · r.6(1)(b): “(b) appropriate measures to control access to the computer resources used by such Data Fiduciary or such a Data Processor, wherever applicable;”

> [RULES p.26][RULES] · r.6(1)(c): “(c) visibility on the accessing of such personal data, through appropriate logs, monitoring and review, for enabling detection of unauthorised access, its investigation and remediation to prevent recurrence;”

> [RULES p.26][RULES] · r.6(1)(e): “(e) for enabling the detection of unauthorised access, its investigation, remediation to prevent recurrence and continued processing in the event of such a compromise, retain such logs and personal data for a period of one year, unless compliance with any law for the time being in force requires otherwise;”

Why: these are inside the organisation. S1 sees only transport security.

**6. Whether breaches are actually reported in time.**
> [RULES p.26][RULES] · r.7(2), opening, (a) and the start of (b): “(2) On becoming aware of any personal data breach, the Data Fiduciary shall intimate to the Board, — (a) without delay, a description of the breach, including its nature, extent, timing and location of occurrence and the likely impact; (b) within seventy-two hours of becoming aware of the breach, or within such longer period as the Board may allow on a request made in writing in this behalf, —”

Why: it needs knowledge of breaches and of the reports made to the Board and to users (Rule 7(1), under B1). Neither is public. B1 sees only the promise.

**7. Whether data is actually erased.**
> [ACT p.10][ACT] · s.12(3): “(3) A Data Principal shall make a request in such manner as may be prescribed to the Data Fiduciary for erasure of her personal data, and upon receipt of such a request, the Data Fiduciary shall erase her personal data unless retention of the same is necessary for the specified purpose or for compliance with any law for the time being in force.”

Why: testing it needs an account and an erasure request, which the scanning rules forbid, and the erasure itself is internal. s.8(7) and Rule 8 are quoted under R1, which sees only what the policy says.

**8. Duties of Significant Data Fiduciaries.**
> [ACT p.8][ACT] · s.10(1), opening: “10. (1) The Central Government may notify any Data Fiduciary or class of Data Fiduciaries as Significant Data Fiduciary, on the basis of an assessment of such relevant factors as it may determine, including—”

> [ACT p.9][ACT] · s.10(2)(b): “(b) appoint an independent data auditor to carry out data audit, who shall evaluate the compliance of the Significant Data Fiduciary in accordance with the provisions of this Act; and”

> [RULES p.29][RULES] · r.13(1): “(1) A Significant Data Fiduciary shall, once in every period of twelve months from the date on which it is notified as such or is included in the class of Data Fiduciaries notified as such, undertake a Data Protection Impact Assessment and an audit to ensure effective observance of the provisions of this Act and the rules made thereunder.”

Why: who is significant is set by Government notification (we did not search for any, so whether any exists is `unverified`), and the duties (audit, impact assessment, Rule 13(2)–(4)) are internal. [ROD] para 2(ii) (section 1) changes "audit" to "data audit" in s.10(2)(c)(ii). A published DPO contact is seen only by N8.

**9. Whether parental consent really works.**
s.9(1) and Rule 10(1) are quoted under K1.
Why: testing it means posing as a child or a parent and submitting forms, which the scanning rules forbid; the due-diligence check happens inside the service. K1 sees only what the policy says.

**10. Cross-border transfer limits.**
> [ACT p.11][ACT] · s.16(1): “16. (1) The Central Government may, by notification, restrict the transfer of personal data by a Data Fiduciary for processing to such country or territory outside India as may be so notified.”

> [RULES p.30][RULES] · r.15: “15. Transfer of personal data outside the territory of India.— Any personal data processed by a Data Fiduciary under the Act may be transferred outside the territory of India subject to the restriction that the Data Fiduciary shall meet such requirements as the Central Government may, by general or special order, specify in respect of making such personal data available to any foreign State, or to any person or entity under the control of or any agency of such a State.”

> [RULES p.29][RULES] · r.13(4): “(4) A Significant Data Fiduciary shall undertake measures to ensure that personal data specified by the Central Government, on the basis of the recommendations of a committee constituted by it, is processed subject to the restriction that the personal data and the traffic data pertaining to its flow is not transferred outside the territory of India.”

Why: the limits exist only through Government notifications and orders (none searched for, so `unverified`), and the tool sees where requests go, not where data is processed or stored.

---

## 5. Corrections to `masterplan.md` section 7

**No section or rule number cited in section 7 is wrong.** Several are incomplete, and for v0 C3 the cited sections did not say what the check said.

| Check | Section 7 cites | Correction |
|---|---|---|
| N1 | s.5; Rule 3 | s.5(1); Rule 3(a), 3(c) |
| N2 | s.5(1); Rule 3 | s.5(1)(i); Rule 3(b)(i) |
| N3 | s.5(1); Rule 3 | s.5(1)(i); Rule 3(b)(ii); s.2(za) |
| N4 | s.5(1), s.6(4) | add **Rule 3(c)(i)**; s.5(1)(ii) |
| N5 | s.11–14; Rule 14 | add **Rule 3(c)(ii)** (the notice duty); Rule 14(1); s.11(1), s.12(1), s.12(3), s.14(1). s.13 belongs to N9 |
| N6 | s.5(1) | s.5(1)(iii); add **Rule 3(c)(iii)**; see s.13(3) |
| N7 | s.5(3), s.6(3) | correct as cited |
| N8 | s.8(9); Rule 9 | correct as cited; see also s.6(3), s.10(2)(a) |
| N9 | s.8(10), s.13; Rule 14 | s.5(1)(ii), s.8(10), s.13(1)–(2); **Rule 14(3)** (defective as printed) |
| C1 | s.4, s.6(1) | s.4(1), s.6(1); rests on s.2(t), s.2(x), s.2(i), s.7 |
| C2 | s.6 | s.4(1)(a), s.5(1), s.6(1), s.6(3), s.6(10) |
| C3 | s.6(1), s.6(4) | v0.1 wording: s.6(4); Rule 3(c)(i). C3b: s.6(1), by analogy only |
| C4 | s.6 | s.4(1), s.7(a); s.6(6) for withdrawal |
| C5 | s.6(1) | correct as cited |
| C6 | s.5 | s.5(1); Rule 3(a); limited by s.7(a) |
| K1 | s.9; Rule 10 | s.9(1), with wording changed by **S.O. 5458(E)**; Rule 10(1); Rule 12 and Fourth Schedule |
| K2 | s.9(3) | s.9(3); add s.9(4), **Rule 12** and **Fourth Schedule** |
| R1 | s.8(7); Rule 8 | add **s.8(8)**, Rule 8(1)–(3) and the **Third Schedule** |
| B1 | s.8(6); Rule 7 | correct as cited; Rule 7(1) is the clause on telling users; s.2(u) |
| S1 | s.8(5); Rule 6 | correct as cited; the clause is Rule 6(1)(a) |
| X1–X3 | fusion | s.5(1)(i); Rule 3(b)(i)–(ii); X1 also s.6(1), s.2(za), s.11(1)(b) |

**Unverified sub-points:**
- Which date counts as "publication": 13 or 14 Nov 2025.
- The exact first day in force after one year and after 18 months.
- Which languages the Eighth Schedule lists (N7).
- The intended wording of Rule 14(3) (N9).
- Whether any amendment to the Rules was notified after December 2025.
- Whether any Significant Data Fiduciary notification (s.10(1)), transfer restriction (s.16(1)) or Rule 15 order exists. We did not search for these.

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
