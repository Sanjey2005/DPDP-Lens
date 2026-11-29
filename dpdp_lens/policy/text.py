"""Policy text: HTML to plain text, passages with positions, language check. No network code.

``clean()`` runs once, before the text is saved. Everything after works on the saved text and
never changes it, so every passage position is a character offset into the saved file and
``text[start:end]`` is the quote, word for word.
"""

import re
from dataclasses import dataclass
from html.parser import HTMLParser

SKIP_TAGS = {
    "script",
    "style",
    "noscript",
    "svg",
    "template",
    "head",
    "iframe",
    "select",
}
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt", "fieldset",
    "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header",
    "hr", "li", "main", "nav", "ol", "p", "pre", "section", "table", "td", "th", "tr", "ul",
}  # fmt: skip


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        # Inside a Cloudflare-hidden email: drop its "[email protected]" placeholder text.
        self.cf_tag = None

    def handle_starttag(self, tag, attrs):
        cf = dict(attrs).get("data-cfemail")
        if cf and not self.skip:
            self.parts.append(_cf_decode(cf))
            self.cf_tag = tag
        if tag in SKIP_TAGS:
            self.skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == self.cf_tag:
            self.cf_tag = None
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip and not self.cf_tag:
            # In HTML a line break in the source is just a space; blocks make the lines.
            self.parts.append(re.sub(r"\s+", " ", data))


def _cf_decode(hexstr: str) -> str:
    """Cloudflare email obfuscation: first byte is the key, XOR it with the rest."""
    try:
        b = bytes.fromhex(hexstr)
        return bytes(c ^ b[0] for c in b[1:]).decode("utf-8")
    except (ValueError, IndexError, UnicodeDecodeError):
        return ""


def clean(raw: str) -> str:
    """HTML (or plain text) to plain text: one block per line, single spaces, no empty lines."""
    if re.search(r"<\s*(?:html|body|p|div|br|h\d|li|span|a)\b", raw, re.IGNORECASE):
        p = _Text()
        p.feed(raw)
        p.close()
        raw = "".join(p.parts)
    lines = (re.sub(r"\s+", " ", line).strip() for line in raw.splitlines())
    return "\n".join(line for line in lines if line)


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    text: str


# A sentence ends at . ! ? or ; followed by space and a capital, digit, bracket or bullet.
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+(?=[A-Z0-9(\"“•\-–])")


def passages(text: str) -> list[Passage]:
    """Split saved text into sentences (never across a line break), with offsets into ``text``."""
    out = []
    for line in re.finditer(r"[^\n]+", text):
        pos = line.start()
        for piece in _SENTENCE_END.split(line.group()):
            start = text.index(piece, pos)
            end = start + len(piece)
            if piece.strip():
                out.append(Passage(start, end, piece))
            pos = end
    return out


# ponytail: stopword heuristic, not a language model. Good enough to tell English from
# Indian-script or non-English Latin text; swap for a real detector if Hinglish matters.
# fmt: off
_EN_STOPWORDS = {
    "the", "of", "and", "to", "in", "a", "is", "that", "for", "it", "as", "with", "be", "on",
    "by", "this", "are", "or", "not", "your", "you", "we", "our", "us", "from", "at", "an",
    "will", "any", "may", "have", "has", "which", "such", "can", "if", "all", "other",
    "their", "these", "information", "data", "personal", "use",
}
# fmt: on
# English prose runs at 0.3-0.5 stopwords per word; other Latin-script languages near 0.
MIN_ENGLISH_SHARE = 0.15
MAX_OTHER_SCRIPT_SHARE = 0.3

_SCRIPTS = {  # ISO 15924 codes for the scripts of the Eighth Schedule languages
    "Deva": (0x0900, 0x097F), "Beng": (0x0980, 0x09FF), "Guru": (0x0A00, 0x0A7F),
    "Gujr": (0x0A80, 0x0AFF), "Orya": (0x0B00, 0x0B7F), "Taml": (0x0B80, 0x0BFF),
    "Telu": (0x0C00, 0x0C7F), "Knda": (0x0C80, 0x0CFF), "Mlym": (0x0D00, 0x0D7F),
    "Arab": (0x0600, 0x06FF),
}  # fmt: skip


def language(text: str) -> str | None:
    """``"en"`` for English; ``"und-<Script>"`` for text that is mostly not English; None if empty.

    ``und`` is the BCP 47 code for "undetermined": we can tell it is not English, not which
    language it is.
    """
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return None
    by_script = {
        name: sum(lo <= ord(c) <= hi for c in letters)
        for name, (lo, hi) in _SCRIPTS.items()
    }
    script, count = max(by_script.items(), key=lambda kv: kv[1])
    if count / len(letters) > MAX_OTHER_SCRIPT_SHARE:
        return f"und-{script}"
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return "und"
    share = sum(w in _EN_STOPWORDS for w in words) / len(words)
    return "en" if share >= MIN_ENGLISH_SHARE else "und-Latn"
