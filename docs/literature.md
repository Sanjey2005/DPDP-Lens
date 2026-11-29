# Literature and prior-art check (task 0.3)

Written 29 Nov 2026. Read-only survey. Nothing here was run against any site; no form was submitted and no account was made.

## How to read the tags

| Tag | Meaning |
|---|---|
| `read in full` | For a paper: the full text was obtained and the abstract, method, headline results and validation section were read. For a vendor or tool page: the whole public page was read. Linked pages that were not opened are named as such. |
| `abstract only` | Only the abstract or a landing page was read. Any extra parts read are named in the entry. |
| `search result only` | Known only from a search result or a secondary summary. Treat as a lead, not a fact. |

Vendor statements are reported as vendor claims. Numbers are copied as the source writes them. Where a source could not be opened, the entry says so.

---

## Area 1. Existing DPDP compliance scanners and tools

### Feature table (built only from each tool's public pages)

| Tool | What it checks | Reads policy text? | Accuracy published? | Rules open? | Findings tied to Act/Rules sections? | Evidence shown | Price |
|---|---|---|---|---|---|---|---|
| ZTrust DPDPA Readiness Scanner | Security headers; cookies and network on a clean load and again after a simulated consent action; third-party trackers by category and country; banner (reject parity, granular purposes, Indian scripts, withdrawal, dark patterns); fingerprinting scripts; sensitive-data forms; child-protection signals; Android APK permissions and SDKs (static only) | Yes, for presence only: "whether the required language is present — not whether the legal wording is correct" (13 checks in the methodology; the FAQ says 15) | Not stated | Methodology page is public; no code or rule files published | Yes (e.g. HSTS → Rule 6(a); withdrawal → s.6(4); purposes → s.5(1)) | Network capture described; "exact statutory text shown in the report"; screenshots not mentioned | Free scan gives score, grade and category breakdown (3 scans per domain, work-email sign-in); full report and monitoring by quote |
| Captain Compliance (DPDP page + cookie scanner) | Cookies, pixels, trackers in six phases: pre-consent, accept all, reject all, GPC, settings panel, IAB TCF v2; dark patterns | Not stated | Not stated ("hand-classified by our privacy engineers") | Not stated | No. Scanner page names EU, UK, US-CA, US-CO, BR jurisdictions, not India | Sample report lists each tracker with cookie name, vendor, purpose, retention, risk, and which fire pre-consent | Free account and free scan; paid plans not read |
| ComplyZero free cookie scanner | Homepage only, as a first-time visitor in a real browser: cookies, local/session storage, IndexedDB; whether a banner appears, which platform, what is set before an answer | Not stated | Not stated | No ("our database of known cookies") | No section numbers | Not stated | Scan free; governance suite ₹2,09,000 / ₹4,18,000 a year + GST, Enterprise from ₹11 lakh |
| CookieHub (DPDP page) | A consent banner product that holds back scripts until a choice; a "Cookie Checker" is linked but was not read | Not stated | Not stated | Not stated | Yes on its explainer (s.6(1), s.5 · rule 3, s.6(4), s.9 · rule 10, s.8(5)–(6) · rule 7) | Not stated | 14-day trial; prices not read |
| Consently (via a third-party directory listing) | Scanner over the homepage, top 10 URLs, or 50+ pages; consent banner, withdrawal, DSAR, audit logs | Not stated | Not stated | "Open source: Not published" | Not stated | Not stated (audit logs are consent records) | Free tier; listing's price table is garbled, text says paid "starts at ₹25,000/yr" |
| SG2 DPDP Compliance Toolkit (WordPress plugin) | Not a scanner. Adds banner, request form, policy generator, consent log, script blocking | No (generates a template policy) | Not stated | Open source (WordPress SVN) | Not stated | Not applicable | Free; fewer than 10 installs; untested with the last 3 WordPress releases |
| APLiance (academic browser extension, arXiv 2604.10832) | Privacy policy only, against DPDP Act ss.1–7 encoded as access-control rules; an LLM extracts 16 attributes | Yes (only input) | Yes: accuracy 0.95, precision 0.96, recall 0.96 on 400 policy-attribute pairs from 25 policies | Paper says plugin "publicly released"; repositories named but not opened here | Yes | COMPLIANT / NON-COMPLIANT with violated rules | Free (research) |

### Entries

**ZTrust DPDPA Readiness Scanner.** Operator not named on the page (contact address on toomoki.com). Homepage <https://ztrust-dpdp-scanner.onrender.com/> and methodology <https://ztrust-dpdp-scanner.onrender.com/methodology.html>. `read in full` (both pages; the sample report page was not opened; the first attempt got HTTP 503, the second loaded).
It audits the "external surface only" of a site: headers, cookies and requests before and after a simulated consent action, banner design, policy-language presence, forms, child signals, and APK permissions and SDKs by static analysis. Each finding carries a severity, five category scores start at 100 and are reduced, and the overall score is a weighted average (Consent 30%, Tracking 25%, Privacy Notice 25%, Data Collection 10%, Security 10%). It states plainly that the score is "not a legal opinion" and lists limits (bot-protected sites, dynamic banners, Latin-script Indian languages).
*For DPDP-Lens:* this is the closest existing tool, and it already combines runtime, policy and APK evidence for DPDP with section mapping, so DPDP-Lens cannot claim that combination as new.

**Captain Compliance.** DPDP solutions page <https://captaincompliance.com/solutions/dpdp/> and cookie scanner <https://captaincompliance.com/solutions/cookie-scanner/>. `read in full` (both pages; pricing and free-audit pages not opened).
The DPDP page is a product page for a compliance suite (notices, consent records, rights requests, breach readiness) and names the Act and Rules only by topic. The cookie scanner runs six consent phases in fresh browsers, including reject-all and GPC, and reports each tracker by name, vendor, purpose and risk. The scanner page does not mention India or DPDP.
*For DPDP-Lens:* a paid tool already tests "reject" and names exact trackers, so "fixes you can act on" is not a differentiator by itself.

**ComplyZero.** Home <https://www.complyzero.com/>, free scanner <https://www.complyzero.com/tools/cookie-scanner>, pricing <https://www.complyzero.com/pricing>. `read in full` (these three pages).
A paid Indian DPDP governance suite with a free homepage-only cookie scanner that sorts items into Essential, Functional, Analytics and Marketing against its own cookie database. No accuracy figures, rule files or section numbers are given.
*For DPDP-Lens:* ComplyZero is both the seller of a fix and the author of the largest Indian study (Area 2), which supports the "independent" angle.

**CookieHub, DPDP page.** <https://www.cookiehub.com/dpdp>. `read in full` (the "Cookie Checker" and pricing pages were not opened).
A consent-management vendor's DPDP explainer, updated 10 Nov 2026, that maps duties to sections and rules and notes that the Act "does not mention cookies" and that the main duties apply from May 2027.
*For DPDP-Lens:* vendors already cite sections next to their checks; DPDP-Lens's difference has to be quoting the official text inside versioned, machine-readable rules.

**Consently.** Third-party directory listing <https://freedom251.com/apps/consently/>. `read in full` (the listing only; the vendor's own site consently.in was not read).
The listing describes a DPDP consent product with a scanner over 1, 10 or 50+ pages and says its code is not published. The price table on the listing looks wrong (see the feature table).
*For DPDP-Lens:* an Indian consent vendor that also scans; no sign of policy reading or accuracy figures.

**SG2 DPDP Compliance Toolkit.** <https://wordpress.org/plugins/dpdp-compliance/>. `read in full`.
A WordPress plugin, version 2.1.0 published 30 Oct 2025, that adds a banner, request form, template policy and consent log; it does not audit anything.
*For DPDP-Lens:* plugins like this are the "fix" side; they are not competitors for auditing.

**miniOrange, "Top DPDPA Compliance Platforms in India (2026)".** <https://www.miniorange.com/data-privacy/dpdp/best-dpdp-compliance-tools>. `read in full`.
A vendor's comparison that ranks itself first and lists 20 platforms (among them OneTrust, Securiti.ai, Perfios, IDfy Privy, Seqrite, CookieYes, Leegality Consentin, Usercentrics, Osano, Consently). It gives user ratings, not accuracy figures.
*For DPDP-Lens:* the market is crowded with consent and governance platforms; few describe external auditing.

**Leads not read:** DPDP Compass on the ICAI AI use-case site (<https://ai.icai.org/usecases_details.php?id=304>), described in a search summary as a tool that calls a hosted LLM to produce a gap report, `search result only`; "DPDPA Compliance India" WordPress plugin (<https://id.wordpress.org/plugins/dpdpa-compliance-india/>), `search result only`; IDfy Privy (<https://www.idfy.com/blog/cookie-consent-management-dpdp-rules-a-complete-guide-for-indian-businesses>), `search result only`. The article at <https://www.dpdpa.com/blogs/cookie_scanner_compliance.html> was read but is a general explainer, not a tool.

---

## Area 2. Studies of Indian readiness for DPDP or privacy generally

**ComplyZero Research, "The State of Cookie Compliance in India, 2026" (February 2026).** <https://complyzero.com/research/state-of-cookie-compliance-india-2026>. `abstract only` (the full landing page was read; the PDF report sits behind a lead form and was not requested).
Headless Chromium visited "6,000+" sites across 24 sectors and captured cookies "on the initial page load"; 84,000+ cookies were classified by name patterns, domains and lifetimes against "open cookie databases and our proprietary classification engine". Vendor-reported results: 249 sites (4.1%) showed a banner; 95.9% set cookies without consent; 2 of 1,154 government sites showed a banner; 79.6% of sites with banners set non-essential cookies before interaction; 62.7% of banners offered only "Accept". The page gives no sampling method, no crawler location, no statement on banner interaction, and no validation of the classifier.
*For DPDP-Lens:* this is a much larger study than ours, so DPDP-Lens cannot compete on scale; it can differ on published method, validation and breadth (policy and notice obligations, not cookies only).

**ASCI Academy, PSA Legal and Tsaaro Consulting, "Navigating Cookies: Recalibrating your cookie strategy in light of the DPDPA" (January 2025).** <https://ascionline.in/wp-content/uploads/2025/01/Navigating-Cookies-Whitepaper.pdf>. `read in full` (text extracted from the PDF; the dipstick section, front matter and disclaimer were read).
Tsaaro Consulting looked at the top 50 most-visited sites in India in December 2024, chosen from a Semrush list. The paper says "Only 3 websites (6%) currently implement cookie consent banners", and that those banners lacked clear opt-out and granular choices. It does not say how the sites were examined (by hand or by tool), and gives no validation. Two internal inconsistencies: the text says "over 3 billion visits" while press coverage says 30 billion, and a chart on the same page reads "Banners Implemented 3%" against the text's 6%. It carries a "not ... legal advice" disclaimer.
*For DPDP-Lens:* a small, unvalidated industry snapshot; a useful baseline to cite with its limits stated.

**PwC India, "Readiness of India Inc. for the Digital Personal Data Protection Act, 2023" (October 2023).** Report PDF <https://www.pwc.in/assets/pdfs/consulting/risk-consulting/readiness-of-india-inc-for-the-digital-personal-data-protection-act-2023.pdf> (HTTP 403 to the fetch tool; did not render as text in the browser pane). Press article read: The Hans India, 4 Oct 2023, <https://www.thehansindia.com/technology/tech-news/just-9-of-indian-organisations-obtain-clear-data-consent-from-users-report-827502>. `search result only` for the report itself.
According to the press article, PwC reviewed the websites of 100 Indian enterprises: 9% sought consent that was "free, specific and informed"; about 90% gave a privacy notice; 41% stated data-principal rights; around 48% offered consent withdrawal; 2% obtained consent in several regional languages; about 16% showed a cookie banner; around 74% listed a contact for data queries. The article gives no method or sample selection.
*For DPDP-Lens:* the only prior Indian study found that looks beyond cookies at notice content (rights, withdrawal, language, contacts), which overlaps our N checks; its method could not be checked.

**Athar, Gosain, Feldmann, Kaur and Dao, "'Nobody should control the end user': Exploring Privacy Perspectives of Indian Internet Users in Light of DPDPA", arXiv 2508.17962 (Aug 2025, preprint).** <https://arxiv.org/abs/2508.17962>. `abstract only` (plus the introduction and method sections in the HTML version).
An online survey of 428 Indian internet users (May–June 2024) on cookie banners and 10 DPDPA clauses. The introduction reports that 91% had seen a cookie banner and nearly 50% had difficulty finding or using "Reject". It measures attitudes, not websites.
*For DPDP-Lens:* user-side motivation for checks C2–C4 (reject parity); not a measurement of site compliance.

**Dhakar, Sinha and Sural, "Privacy as Permissible Operations: An ABAC Framework for Policy–Law Compliance", arXiv 2604.10832 (Apr 2026, preprint).** <https://arxiv.org/abs/2604.10832>. `read in full` (the HTML version, including the evaluation section).
APLiance encodes DPDP Act ss.1–7 as attribute-based access-control rules; gpt-5.4-mini extracts 16 attributes from a privacy policy and a rule engine decides compliance. On 25 policies "from the official websites of organizations" in e-commerce, social media, news and streaming (selection method not given; the paper never says they are Indian sites; one passage says "2525", which looks like a typo), it reports accuracy 0.95 and precision and recall of 0.96 against 400 labels whose annotators are not described. None of the 25 policies satisfied all rules. Weak attributes: "consent_is_unambiguous" (precision 0.25, recall 0.14). The paper claims "APLiance is the first ever work on DPDP Act compliance checking."
*For DPDP-Lens:* prior DPDP policy-checking work exists with a published accuracy figure, so DPDP-Lens must not claim to be the first DPDP compliance checker; its validation is small and its labellers undescribed, which DPDP-Lens can do better.

**Balde, Singh, Ganguly and Mondal, "A Comparative Audit of Privacy Policies from Healthcare Organizations in USA, UK and India", arXiv 2306.11557 (Jun 2023, preprint).** <https://arxiv.org/abs/2306.11557>. `abstract only`.
Collected policies from thousands of healthcare organisations in three countries, used clustering and summarisation to find data practices, and checked them against each country's law with legal experts. Reports non-alignment with law in 21.8% of the data practices studied in India and four potential violations. The India count is not in the abstract.
*For DPDP-Lens:* Indian policy auditing at scale exists in research, but pre-DPDP and sector-specific.

**Leads not opened:** Javed, Salehin and Shehab, IEEE Access 2020, a study of 284 websites from India, Pakistan and Bangladesh (<https://doaj.org/article/2b97cf681562414da266a394c602dca3>, HTTP 403), `search result only`; an EuroS&P 2024 paper from IIIT Delhi measuring data collection by 24 Indian apps (<https://faculty.iiitd.ac.in/~arani/assets/pdf/eurosp24.pdf>, TLS error; title not confirmed), `search result only`; an Arrka study of about 100 Indian organisations' sites and apps summarised by IAPP (<https://iapp.org/resources/article/state-of-data-privacy-mobile-apps-websites-from-india>, HTTP 404), `search result only`. None was used for any claim below.

---

## Area 3. Banner-versus-behaviour measurement and its tooling

**Matte, Bielova and Santos, "Do Cookie Banners Respect my Choice? Measuring Legal Compliance of Banners from IAB Europe's Transparency and Consent Framework", IEEE S&P 2020.** <https://arxiv.org/abs/1911.09964>. `read in full`.
Their crawler (Cookinspect) found 1,426 sites using IAB's consent framework and read the consent string the banner stores; a semi-automatic run on 560 sites had a person refuse and then accept. They report "at least one suspected violation in 304 out of 560 websites (54%)", including consent stored before any choice and positive consent stored after an opt-out. Violations are called "suspected"; no precision or recall against hand labels was reported in what was read. The paper describes its browser extension, Cookie Glasses, as publicly available; code availability for the crawler was not checked.
*For DPDP-Lens:* the "refuse, then watch what is stored and sent" design behind C1 and C4 is established and peer-reviewed; DPDP-Lens reuses an idea, it does not invent one.

**Nouwens, Liccardi, Veale, Karger and Kagal, "Dark Patterns after the GDPR: Scraping Consent Pop-ups and Demonstrating their Influence", CHI 2020.** <https://arxiv.org/abs/2001.02479>. `read in full`.
Scraped banners of the five most popular consent platforms on the top 10,000 UK sites (680 usable) and found "only 11.8% meet the minimal requirements that we set based on European law"; a field experiment found that removing the first-page reject button raised consent by 22–23 percentage points. Scraper output was "manually validated with 40 randomly selected sites" per platform, with no error rate given.
*For DPDP-Lens:* evidence that reject-on-the-first-layer (C3) matters in practice; it is a design check, not only a legal one.

**Bollinger, Kubicek, Cotrini and Basin, "Automating Cookie Consent and GDPR Violation Detection", USENIX Security 2022.** <https://www.usenix.org/conference/usenixsecurity22/presentation/bollinger>. `abstract only` (full text obtained; the abstract and code links were read, not the method in detail).
Analysed banners on "almost 30k websites" and found "at least one potential violation in a surprising 94.7%". Their CookieBlock extension classifies cookies by purpose with "a mean validation accuracy of 84.4%". Code: <https://github.com/dibollinger/CookieBlock>.
*For DPDP-Lens:* an open cookie-purpose classifier exists and could inform C1 rather than writing one from scratch (check licence before use).

**Bouhoula, Kubicek, Zac, Cotrini and Basin, "Automated Large-Scale Analysis of Cookie Notice Compliance", USENIX Security 2024.** <https://www.usenix.org/conference/usenixsecurity24/presentation/bouhoula>. `read in full`.
A crawler that navigates notice layers, uses NLP on declared purposes and buttons, and compares them with the cookies actually set, run on 97k EU sites; "65.4% of websites offering a cookie rejection option likely collect user data despite explicit negative consent." Crucially, they hand-annotated 500 random sites and publish per-violation precision and recall, e.g. "Ignored reject" precision 90.7%, recall 62.8%; "Missing cookie notice" precision 78.1%, recall 94.3%. Source code is promised on the first author's page.
*For DPDP-Lens:* this is the model to copy for Q2 (per-check precision and recall against hand labels), and it shows that "shows its accuracy" is already standard in peer-reviewed research, only absent among vendors.

**Khandelwal, Nayak, Harkous and Fawaz, "Automated Cookie Notice Analysis and Enforcement", USENIX Security 2023.** <https://www.usenix.org/conference/usenixsecurity23/presentation/khandelwal>. `abstract only`.
CookieEnforcer detects cookie notices and learns the clicks needed to turn off non-essential cookies; it "can generate the required steps in 91% of the cases" and was run on the Tranco top 100k.
*For DPDP-Lens:* automatic banner navigation is a solved-enough research problem; DPDP-Lens's banner driver should be modest and say where it fails.

**Englehardt and Narayanan, "Online Tracking: A 1-million-site Measurement and Analysis", ACM CCS 2016 (extended version).** <https://www.cs.princeton.edu/~arvindn/publications/OpenWPM_1_million_site_tracking_measurement.pdf>. `abstract only` (plus the OpenWPM design overview). Tool repository: <https://github.com/openwpm/OpenWPM> (README read: Firefox with Selenium, GPLv3).
Introduces OpenWPM, an open platform for web privacy measurement used on 1 million sites.
*For DPDP-Lens:* the standard open crawler in this field; our choice of Playwright should be explained against it (we need consent-button clicks and per-page evidence on 150 sites, not scale).

---

## Area 4. Checking app code or site behaviour against policy text

**Andow et al., "PolicyLint: Investigating Internal Privacy Policy Contradictions on Google Play", USENIX Security 2019.** <https://www.usenix.org/conference/usenixsecurity19/presentation/andow>. `read in full` (abstract, and the validation passage).
Sentence-level NLP with generated ontologies finds contradictions within a policy; on 11,430 apps, 14.2% of policies contain contradictions; it "achieves 97.3% precision (496/510)" on manually verified contradictions.
*For DPDP-Lens:* policy text alone can be checked with high precision if the tool stays narrow; a "lint" framing suits Class B checks.

**Andow et al., "Actions Speak Louder than Words: Entity-Sensitive Privacy Policy and Data Flow Analysis with PoliCheck", USENIX Security 2020.** <https://usenix.org/conference/usenixsecurity20/presentation/andow>. `read in full` (abstract, design notes, evaluation).
Combines dynamic analysis of app traffic (via AppCensus) with policy analysis, separating first and third parties; on 13,796 apps "up to 42.4%" incorrectly disclose or omit flows. Manual validation of 153 flows gives "90.8% precision (139/153)".
*For DPDP-Lens:* "the policy says X, the app or site does Y" is an established, validated technique; X1 and X3 apply it to DPDP, they do not invent it. Entity sensitivity (who receives the data) is a lesson for X1.

**Zimmeck et al., "MAPS: Scaling Privacy Compliance Analysis to a Million Apps", PoPETs 2019(3).** <https://petsymposium.org/popets/2019/popets-2019-0037.php>. `read in full` (abstract, and the COPPA case validation).
Static code analysis plus policy classifiers over 1,035,853 Android apps; "12.1% of apps have at least one location-related potential compliance issue". On a 9-app case they report precision 82%, recall 100%.
*For DPDP-Lens:* static APK analysis plus policy text (X3) has been done at a million-app scale; DPDP-Lens's Android part is a small application of known methods.

**Verderame, Caputo, Romdhana and Merlo, "On the (Un)Reliability of Privacy Policies in Android Apps" (3PDroid), IJCNN 2020.** <https://arxiv.org/abs/2004.08559>. `read in full` (abstract and manual-validation section).
Combines "static analysis, dynamic analysis, and machine learning" to check whether an app has a policy meeting Google Play guidelines and accesses sensitive data only after acceptance; "more than 95% of apps access user's privacy-sensitive information, but ... (≈ 1%) fully complies". Their ML parts are validated by hand (e.g. policy-page detector precision 96.1%).
*For DPDP-Lens:* runtime + static + policy evidence has already been combined in one tool, for app-store rules rather than a law.

**Libert, "An Automated Approach to Auditing Disclosure of Third-Party Data Collection in Website Privacy Policies", WWW 2018.** <https://arxiv.org/abs/1805.01187>. `read in full` (about the first half verbatim, including method).
Recorded third-party requests on 1 million websites (webxray) and searched 200,000+ policies for the names of the companies receiving data (policyxray): "only 14.80% of data transmissions to identified third-parties are disclosed." Policy matching is by company name.
*For DPDP-Lens:* this is website "policy versus behaviour" at scale, eight years old; X1 is not new as an idea. DPDP-Lens can still differ by matching categories and purposes (not only names) and by validating against labels.

**Fan et al., "An Empirical Evaluation of GDPR Compliance Violations in Android mHealth Apps", arXiv 2008.05864.** <https://arxiv.org/abs/2008.05864>. `abstract only`.
Links declared policy practices to app code to find incomplete policies, inconsistent collection and insecure transmission in 796 mHealth apps; 46 of 59 apps that collect sensitive data show at least one inconsistent collection.
*For DPDP-Lens:* GDPR-specific code-versus-policy checks exist; DPDP-specific ones were not found.

**Ferreira, Brito, Fragoso Santos and Santos, "RuleKeeper: GDPR-Aware Personal Data Compliance for Web Frameworks", IEEE S&P 2023.** <https://cs.brown.edu/courses/csci2390/2023/readings/rulekeeper.pdf>. `abstract only`.
A developer-side system for MERN apps that enforces a GDPR manifest "through static code analysis and runtime access control". It needs the application's source.
*For DPDP-Lens:* a different problem (building compliant apps, not auditing others' sites); cite to mark the boundary.

---

## Area 5. Language-model and NLP analysis of privacy policies

**Wilson et al., "The Creation and Analysis of a Website Privacy Policy Corpus" (OPP-115), ACL 2016.** <https://aclanthology.org/P16-1126/>. `abstract only` (from the PDF).
"a corpus of 115 privacy policies (267K words) with manual annotations for 23K fine-grained data practices", made by skilled annotators; the paper says the data is at <https://www.usableprivacy.org/data>. Licence not checked.
*For DPDP-Lens:* the standard benchmark, but its categories are US-centred, not DPDP obligations; it can test a classifier, not our checks.

**Tang et al., "PolicyGPT: Automated Analysis of Privacy Policies with Large Language Models", arXiv 2309.10238 (Sep 2023, preprint).** <https://arxiv.org/abs/2309.10238>. `read in full`.
Zero-shot prompting of hosted models (gpt-3.5-turbo, gpt-4, claude-2) on OPP-115 and PPGDPR; the abstract reports accuracy of 97% and 87%. The authors "directly ignored instances where the human annotator labeled the text as 'Other', but the Large Language Model (LLM) believed it fell into one of the other nine categories", which favours the model.
*For DPDP-Lens:* headline LLM scores on policy classification can be inflated by evaluation choices; our test set must count wrong "present" claims, not drop them.

**Silva, Denipitiyage, Seneviratne, Mahanti and Seneviratne, "Entailment-Driven Privacy Policy Classification with LLMs", arXiv 2409.16621 (Sep 2024, preprint).** <https://arxiv.org/abs/2409.16621>. `read in full`.
A fine-tuned LLaMA2 proposes a label with a supporting span, and a 110M-parameter BERT entailment verifier filters wrong outputs. In the ablation the verifier raised precision from 0.38 to 0.61 but cut recall; the full method's macro F1 (0.63) beat zero-shot GPT-4 but stayed below PrivBERT.
*For DPDP-Lens:* direct support for RQ3: a small, CPU-sized entailment check trades recall for fewer false "present" verdicts; expect the same trade and report both sides.

**Cory, Rieder, Krämer, Raschke, Herbke and Küpper, "Word-level Annotation of GDPR Transparency Compliance in Privacy Policies using Large Language Models", arXiv 2503.10727 (v2 Nov 2025; comments say accepted to PoPETs 2026(1)).** <https://arxiv.org/abs/2503.10727>. `abstract only` (plus part of the body; results sections were seen only in summary and are not quoted here).
A modular LLM pipeline (passage classifier, word-level annotator, self-review, retrieval) against 21 GDPR transparency requirements, with 200 hand-annotated policies as ground truth, comparing seven open and hosted models. The paper says models occasionally hallucinate labels and spans and that human review stays essential.
*For DPDP-Lens:* the closest design to our N-checks (obligation-by-obligation, with spans as evidence), for GDPR; our "quote as proof" idea is shared, not new.

**Xie, Ramakrishnan and Li, "Evaluating Privacy Policies under Modern Privacy Laws At Scale: An LLM-Based Automated Approach", USENIX Security 2025.** <https://www.usenix.org/conference/usenixsecurity25/presentation/xie>. `read in full`.
Systematises 10 EU and US laws into 34 clauses, then uses Llama-3.1-70B-Instruct to assess them in policies collected from over 100K websites; "an average F1-score of 0.94 (with no task below 0.84)". They ran the model unquantised on a cluster of 48 NVIDIA H200 GPUs, and state they "do not seek to audit whether privacy policies fully adhere to applicable regulations". Pipeline and data: <https://github.com/BEESLab/LLM-PP2025>.
*For DPDP-Lens:* the clause-by-law method transfers to DPDP, but its accuracy came from a 70B model on GPUs; a CPU-only small model will likely score lower, and our report must say so.

---

## What is and is not new in DPDP-Lens

### 1. Has anyone combined runtime, static and policy evidence?

**For DPDP: yes, at least one tool.** The ZTrust DPDPA Readiness Scanner's public methodology describes runtime capture before and after consent, presence checks on privacy-policy language mapped to sections, and static APK analysis of permissions and SDKs. Its pages state no accuracy figures, publish no rule files, and say the policy checks test whether language is present, not whether it matches what the site does.

**For other rules and laws: yes, in research.** 3PDroid combines static, dynamic and policy analysis for Google Play rules. PoliCheck combines app traffic with policy text (90.8% precision). MAPS combines static code with policy text over a million apps. Libert matched website traffic against policy text on a million sites. Bouhoula compared notice text with actual cookies on 97k sites, with per-check precision and recall.

**Not found in what was read:** a system that checks a website's runtime behaviour against its policy claims under DPDP, with published per-check accuracy, and that measures whether combining sources beats single sources on the same checks (our RQ2).

### 2. Is there a peer-reviewed, validated measurement of Indian sites against DPDP?

**None found.** The Indian measurements found are a vendor study with a gated method and no validation (ComplyZero), a 50-site industry dipstick with no stated method (ASCI), a consultancy review whose report could not be opened (PwC), and a 25-policy preprint whose site origin and labellers are not described (APLiance). The peer-reviewed work found is either GDPR or US, or Indian but pre-DPDP (healthcare policies, preprint) or a user survey. This is a gap in what we found, not proof that none exists: searches covered arXiv, USENIX, vendor pages and news, not IEEE Xplore or ACM DL in depth.

### 3. The nine "where it wins" rows in `masterplan.md` section 2

| Row | Verdict | Why, and suggested wording |
|---|---|---|
| Reads the policy and compares it with behaviour | **Needs softer wording** | ZTrust reads policies (presence checks), so "technical signals only" is wrong. No DPDP tool read states a policy-versus-behaviour cross-check, but research has done it since 2018. Say: "Among the DPDP tools we read, none shows the policy claim and the observed behaviour side by side; we apply a known research technique to DPDP." |
| Shows its accuracy | **Holds for vendors, wrong as a general claim** | No vendor page states accuracy. APLiance (DPDP, preprint) and the GDPR research tools do. Say: "Unlike the DPDP vendors we read, it publishes per-check precision and recall against blind hand labels, as peer-reviewed GDPR work does." |
| Shows its reasoning (open rules) | **Partly holds** | ZTrust publishes a methodology with section numbers and CookieHub maps duties to sections, so "closed rules" overstates. No tool read publishes versioned rule files that quote the official text. Keep, worded as "open, versioned rule files that quote the official text". |
| Proves each finding | **Needs softer wording** | Captain Compliance lists each tracker by phase; ZTrust describes network capture and shows statutory text. What is not seen is a screenshot, request or quote behind every line plus an explicit "cannot determine". Claim the "proof or silence" rule, not that others show no proof. |
| Fixes you can act on | **Wrong as a differentiator** | Captain Compliance names exact trackers and vendors; ZTrust's search summary mentions a remediation plan. Drop it from "where it wins" or reduce to "names the exact item to change for each check". |
| Follows up (re-scan) | **Wrong as a differentiator** | ZTrust offers monitoring (by quote). Keep the feature, drop the comparison. |
| Fits a developer's workflow (CI gate) | **Holds, weakly** | No page read mentions a build-failing command or CI action. Say "not seen in the tools we read", not "no one does this". |
| Knows Indian services | **Holds, weakly** | No tool read publishes an Indian tracker list; ZTrust classifies trackers by headquarters country. We could not see inside vendors' private databases, so say "published list", not "only tool". |
| Independent | **Holds against vendors** | ComplyZero both sells the fix and ran the largest study; ASCI's paper was written with a consultancy. Academic work (APLiance, the GDPR papers) is also independent, so the claim is "independent of vendors", not unique. |

### 4. What DPDP-Lens should not claim

- Not "the first DPDP scanner", "the first DPDP compliance checker" (APLiance claims that), or "the first to read privacy policies for DPDP".
- Not that combining runtime, policy and app evidence is new, for DPDP (ZTrust) or in general (3PDroid, PoliCheck, MAPS, Libert).
- Not "the largest" or "the most comprehensive" Indian study (ComplyZero reports 6,000+ sites).
- Not that existing tools have no accuracy; only that the DPDP vendor pages we read publish none.
- Not that its accuracy matches published LLM results: Xie et al. used a 70B model on 48 GPUs; we run small models on CPU.
- Not "peer-reviewed" or "validated" beyond our own blind test set, and never "compliant", "certified" or "violation".

### 5. What DPDP-Lens can honestly claim, if it delivers it

- An open, versioned DPDP rule set where each rule quotes the official text, including a published list of what cannot be machine-checked.
- Per-check precision and recall against blind hand labels for DPDP checks, on a documented Indian sample, with failures reported.
- A measured answer to whether combining evidence sources beats single sources on the same DPDP checks (RQ2); no such ablation was found in the sources read.
- A measured effect of an entailment check on wrong "present" verdicts with CPU-sized models (RQ3), building on Silva et al.
- A study whose method, sample and limits are public, unlike the vendor and industry studies above.

---

## Statements in `masterplan.md` section 2 that this reading contradicts

1. ZTrust row, "Free scored report on the externally observable technical surface": incomplete. Its methodology also covers policy-language checks mapped to sections, consent before and after interaction, and static APK analysis; the free tier gives only score, grade and category breakdown, with full reports by quote and a work-email sign-in.
2. ComplyZero row, "No sampling method, no method detail": partly wrong. The landing page gives some method (headless Chromium, initial page load only, heuristic cookie classification against open databases and a proprietary engine). Sampling, banner interaction and validation are still not stated, and the full report is behind a lead form.
3. ASCI/PwC row, "Counts of sites with consent banners and notices": incomplete for PwC, whose reported figures also cover rights, withdrawal, languages, contacts and breach notification. The ASCI paper itself says "over 3 billion visits", not 30 billion, and shows both 6% and 3% for banners.
4. "Peer-reviewed measurement of Indian sites against DPDP: None found": still true for peer-reviewed work, but a DPDP policy-compliance preprint exists (APLiance, arXiv 2604.10832) that claims to be the first DPDP compliance checker.
5. "Where it wins" table, column "Existing tools": "Technical signals only" (wrong for ZTrust), "No figures published" (wrong for research tools and APLiance), "Closed rules" (overstated; ZTrust publishes a section-mapped methodology), "General advice" (wrong for Captain Compliance's per-tracker report), "One-off scan" (wrong for ZTrust's monitoring offer).
6. "From memory, unverified: research under GDPR and US law already compares consent banners with real behaviour, and app code with policy text": confirmed. All eight papers recalled by the orchestrator exist and say roughly what was claimed (Matte et al.; Nouwens et al.; Bollinger et al.; Bouhoula et al.; Englehardt and Narayanan for OpenWPM; PolicyLint and PoliCheck by Andow et al.; MAPS by Zimmeck et al.). Fused evidence is therefore not new as an idea (quality bar Q3 stays valid as a quality bar, not as a novelty claim).

## Sources that could not be accessed

- ComplyZero full report PDF (behind a lead form; not requested).
- PwC report PDF (HTTP 403; the browser pane opened it only as an image-based viewer); Business Standard and India TV articles (HTTP 403).
- Javed et al. 2020 on DOAJ (HTTP 403); IIIT Delhi EuroS&P 2024 PDF (TLS error); IAPP Arrka summary (HTTP 404).
- Georgia Tech copy of Xie et al. (connection refused; the USENIX copy was used instead).
