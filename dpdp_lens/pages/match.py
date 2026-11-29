"""What a link, a form field and a checkbox are for, decided from their words. No network code.

ponytail: word lists, not a model. The Indian-language words are the team's best guess and
have not been checked by a native speaker; widen the lists when a real site is missed.
"""

import re
from urllib.parse import urlsplit

from dpdp_lens.collect.collector import site_of


def _rx(*patterns):
    return re.compile("|".join(patterns), re.IGNORECASE)


# --- links ---

PRIVACY_WORDS = _rx(
    r"privacy", r"data\s+protection\s+(?:notice|policy|statement)",
    "गोपनीयता", "निजता", "গোপনীয়তা", "গোপনীয়তা", "தனியுரிமை", "గోప్యత", "ગોપનીયતા",
    "ಗೌಪ್ಯತ", "സ്വകാര്യത", "ਪਰਦੇਦਾਰੀ", "ਗੋਪਨੀਯਤਾ", "ଗୋପନୀୟତା", "رازداری",
)  # fmt: skip
PRIVACY_TITLE = _rx(r"privacy\s+(?:policy|notice|statement)")
PRIVACY_PATH = _rx(r"privacy", r"data[-_]?protection")
# A cookie control, not the notice.
NOT_NOTICE = _rx(r"\b(?:settings|preferences|choices|options|manage|opt[- ]?out)\b")
# A notice link is a short label ("Privacy Policy"); a headline that mentions privacy is not.
MAX_LINK_WORDS = 6
# ponytail: URL shapes of news articles and blog posts, widen when a real site slips through.
ARTICLE_URL = _rx(
    r"/article\d", r"\.ece$", r"/\d{4}/\d{1,2}/",  # news CMS ids, dated permalinks
    r"(?:^|/)(?:[^/-]+-){5,}[^/-]+",  # a headline slug of six or more words
)  # fmt: skip
# What a page that is a notice is about, for the page check after loading.
POLICY_TERMS = tuple(
    _rx(p)
    for p in (
        r"personal (?:data|information)", r"\bcollect", r"\bprocess(?:ing)?\b",
        r"\b(?:share|sharing|disclos)", r"third[- ]part", r"\bcookies?\b", r"\bconsent",
        r"\bretain|retention", r"\byour rights\b|\bright to\b", r"grievance|complaint",
        r"data protection", r"\bwithdraw", r"\bsecurity\b|safeguard", r"\bpurposes?\b",
    )
)  # fmt: skip
MIN_POLICY_TERMS = 6
# Sites that put their own "Privacy Policy" link on other people's pages (reCAPTCHA etc).
OTHER_PEOPLE = {
    "google.com",
    "facebook.com",
    "youtube.com",
    "twitter.com",
    "x.com",
    "instagram.com",
    "linkedin.com",
    "apple.com",
    "microsoft.com",
    "cloudflare.com",
    "hcaptcha.com",
}

PAGES = {  # in the order the form page is picked
    "signup": _rx(
        r"sign[\s_-]?up",
        r"\bregist(?:er|ration)",
        r"create[\s_-]+(?:an?[\s_-]+|your[\s_-]+|my[\s_-]+)?account",
        r"\bjoin\b",
        r"\bsubscribe",
        "पंजीकरण",
        "रजिस्टर",
        "साइन अप",
    ),
    "contact": _rx(
        r"contact",
        r"\bsupport\b",
        r"help[\s_-]?desk",
        "संपर्क",
        "सम्पर्क",
        "தொடர்பு",
        "సంప్రదించ",
        "যোগাযোগ",
    ),
    "login": _rx(
        r"log[\s_-]?in\b", r"sign[\s_-]?in\b", r"my[\s_-]account", "लॉग इन", "साइन इन"
    ),
}
# An ordinary GET link can still change something. These are never followed.
NEVER = _rx(
    r"log[\s_-]?out", r"sign[\s_-]?out", r"unsubscribe", r"delete", r"remove", r"deactivat",
    r"cancel", r"checkout", r"\bcart\b", r"\bbuy\b", r"\bpay\b", r"payment", r"download",
    r"confirm", r"verify", r"activat",
)  # fmt: skip


def web(url: str) -> bool:
    return urlsplit(url).scheme in ("http", "https")


def same_site(url: str, other: str) -> bool:
    return site_of(urlsplit(url).hostname or "") == site_of(
        urlsplit(other).hostname or ""
    )


def _notice_label(text: str) -> bool:
    """Short link text naming a privacy notice, not a cookie control."""
    return (
        bool(PRIVACY_WORDS.search(text))
        and not NOT_NOTICE.search(text)
        and len(text.split()) <= MAX_LINK_WORDS
    )


def is_privacy(link: dict) -> bool:
    parts = urlsplit(link["url"])
    if NOT_NOTICE.search(link["text"]) or ARTICLE_URL.search(parts.path):
        return False
    return _notice_label(link["text"]) or bool(
        PRIVACY_PATH.search(f"{parts.path}#{parts.fragment}")
    )


def is_policy_page(title: str, heading: str, text: str) -> bool:
    """Does a loaded page read as a privacy notice? A news story about privacy does not.

    ponytail: a heading word or a count of policy terms, not a classifier. A notice with
    an odd title and few of these terms is "cannot determine", which is the safe side.
    """
    if PRIVACY_WORDS.search(f"{title} {heading}"):
        return True
    text = text or ""
    return sum(bool(term.search(text)) for term in POLICY_TERMS) >= MIN_POLICY_TERMS


def _same_page(url: str, here: str) -> bool:
    parts = urlsplit(url)
    if parts.fragment.startswith(("/", "!")):  # a route of a one-page app
        return False
    return url.split("#")[0].rstrip("/") == here.split("#")[0].rstrip("/")


def privacy_candidates(links: list[dict], here: str) -> list[dict]:
    """Links from ``here`` that lead to a privacy notice, best first."""
    found = [
        link
        for link in links
        if link["tag"] == "a"
        and web(link["url"])
        and not _same_page(link["url"], here)
        and is_privacy(link)
    ]
    mine = [link for link in found if same_site(link["url"], here)]
    found = mine or [
        link
        for link in found
        if (link["footer"] or PRIVACY_TITLE.search(link["text"]))
        and site_of(urlsplit(link["url"]).hostname or "") not in OTHER_PEOPLE
    ]

    def score(link):
        return (
            not urlsplit(link["url"]).path.lower().endswith(".pdf"),
            link["text"].isascii(),  # patterns mode reads English
            bool(PRIVACY_TITLE.search(link["text"])),
            link["footer"],
            bool(PRIVACY_PATH.search(urlsplit(link["url"]).path)),
            -len(link["text"]),
        )

    unique = {}
    for link in sorted(found, key=score, reverse=True):
        unique.setdefault(link["url"].split("#!")[0].rstrip("/"), link)
    return list(unique.values())


def script_privacy_control(links: list[dict]) -> bool:
    """Is there something that looks like a notice link but that we cannot follow?"""
    return any(
        _notice_label(link["text"])
        and (
            link["tag"] != "a"
            or link["raw"] in ("", "#")
            or link["raw"].lower().startswith("javascript:void")
        )
        for link in links
    )


def page_candidate(kind: str, links: list[dict], here: str) -> dict | None:
    """The first ordinary same-site link to a sign-up, contact or login page."""
    for link in links:
        parts = urlsplit(link["url"])
        where = f"{parts.path}?{parts.query}#{parts.fragment}"
        words = f"{link['text']} {where}"
        if (
            link["tag"] == "a"
            and web(link["url"])
            and same_site(link["url"], here)
            and not _same_page(link["url"], here)
            and not parts.path.lower().endswith(".pdf")
            and PAGES[kind].search(words)
            and not NEVER.search(words)
        ):
            return link
    return None


# --- Indian languages ---

# Eighth Schedule language codes, from memory (docs/obligations.md marks the list unverified).
INDIAN = {
    "as",
    "bn",
    "brx",
    "doi",
    "gu",
    "hi",
    "kn",
    "ks",
    "kok",
    "mai",
    "ml",
    "mni",
    "mr",
    "ne",
    "or",
    "pa",
    "sa",
    "sat",
    "sd",
    "ta",
    "te",
    "ur",
}
LANGUAGE_NAMES = _rx(
    "हिन्दी", "हिंदी", "বাংলা", "தமிழ்", "తెలుగు", "मराठी", "ગુજરાતી", "ಕನ್ನಡ", "മലയാളം",
    "ਪੰਜਾਬੀ", "ଓଡ଼ିଆ", "اردو", "অসমীয়া", "संस्कृत", "नेपाली", "कोंकणी", "मैथिली",
    r"^\W*(?:hindi|bengali|bangla|tamil|telugu|marathi|gujarati|kannada|malayalam|punjabi|odia|oriya|urdu|assamese)\W*$",
)  # fmt: skip


def code(tag: str) -> str:
    return tag.strip().lower().split("-")[0]


# --- forms ---

NOT_DATA = {"hidden", "submit", "button", "reset", "image", "search", "checkbox", "radio", "file", "range", "color"}  # fmt: skip
AUTOCOMPLETE = {
    "name": "name",
    "given-name": "name",
    "family-name": "name",
    "additional-name": "name",
    "email": "email",
    "street-address": "address",
    "address-line1": "address",
    "address-line2": "address",
    "postal-code": "address",
    "bday": "date_of_birth",
    "bday-day": "date_of_birth",
    "bday-month": "date_of_birth",
    "bday-year": "date_of_birth",
    "current-password": "password",
    "new-password": "password",
    "tel": "phone",
    "tel-national": "phone",
}
FIELD_WORDS = (  # first match wins: "email address" is an email, not an address
    ("email", _rx(r"e ?mail", "ईमेल", "ई-मेल")),
    ("aadhaar", _rx(r"\ba+dh?a+r", "आधार")),
    ("pan", _rx(r"\bpan\b(?! india)", r"permanent account number", "पैन")),
    ("date_of_birth", _rx(r"date of birth", r"birth ?date", r"\bdob\b", r"birth ?day", "जन्म")),
    ("phone", _rx(r"phone", r"mobile", r"\bcontact (?:no|num|number)\b", r"whats ?app", "फ़ोन", "फोन", "मोबाइल")),
    ("address", _rx(r"address", r"pin ?code", r"postal", r"\bzip\b", "पता")),
    ("name", _rx(r"\b(?:full |first |last |middle |your )?name\b", r"\b[fl]name\b", "नाम")),
)  # fmt: skip
NOT_A_PERSON = _rx(r"\b(?:user|company|business|file|domain|coupon|product|organi[sz]ation|school|brand) ?name\b")  # fmt: skip


def _words(*values: str) -> str:
    """``panNumber`` and ``pan_number`` both read as "pan number"."""
    joined = " ".join(values)
    joined = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", joined)
    return re.sub(r"[\s_.\-\[\]:*]+", " ", joined).lower()


def field_kind(control: dict) -> str | None:
    """Which personal data an input asks for, or None."""
    kind = control.get("type", "text")
    if kind in NOT_DATA:
        return None
    for token in control.get("autocomplete", "").lower().split():
        if token in AUTOCOMPLETE:
            return AUTOCOMPLETE[token]
    if kind in ("email", "password"):
        return kind
    if kind == "tel":
        return "phone"
    words = _words(
        *(control.get(k, "") for k in ("label", "placeholder", "name", "id"))
    )
    if re.search(r"\bsearch\b", words):
        return None
    words = NOT_A_PERSON.sub(" ", words)
    return next((field for field, rx in FIELD_WORDS if rx.search(words)), None)


CONSENT_BOX = _rx(
    r"consent", r"\bi (?:agree|accept|authori[sz]e)", r"agree to", r"accept (?:the|our)",
    r"opt ?in\b", r"marketing", r"newsletter", r"subscri", r"\boffers?\b", r"promo",
    r"updates", r"whats ?app", r"(?:send|notify|e ?mail|contact|call) me", r"receive",
    r"\bterms\b", r"privacy", r"communications?", r"(?:process|shar)(?:e|ing) (?:of )?(?:my|your|these)",
    "सहमत", "सहमति", "स्वीकार",
)  # fmt: skip
NOT_CONSENT = _rx(
    r"remember", r"keep me (?:signed|logged)", r"stay (?:signed|logged)", r"save (?:my|this)",
    r"same as", r"show password",
)  # fmt: skip
CONSENT_TEXT = _rx(
    r"\bi (?:hereby )?(?:agree|consent|accept|authori[sz]e)\b",
    r"\bby (?:signing|submitting|continuing|clicking|registering|creating|subscribing|proceeding|entering)\b[^.]{0,120}?\b(?:agree|consent|accept|authori[sz]e)",
    "मैं सहमत", "सहमति देत",
)  # fmt: skip


def is_consent_box(label: str, name: str = "") -> bool:
    """Does ticking this box record consent to something being done with the person's data?"""
    words = _words(label, name)
    return bool(CONSENT_BOX.search(words)) and not NOT_CONSENT.search(words)


def consent_wording(text: str) -> bool:
    return bool(CONSENT_TEXT.search(" ".join(text.split())))
