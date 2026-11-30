"""Report page: every verdict renders, and a hostile report cannot run script (SEC-XSS-01, SEC-XSS-02)."""

from html.parser import HTMLParser

import pytest

from dpdp_lens.report import render_report, safe_evidence_path, visible_controls

# Every tag the template may emit. Anything else in the output means scanned data became markup.
ALLOWED_TAGS = {
    "html", "head", "meta", "title", "style", "body", "header", "main", "section", "footer",
    "h1", "h2", "h3", "h4", "p", "ul", "li", "dl", "dt", "dd", "article", "span", "strong", "a",
    "figure", "img", "figcaption", "blockquote", "code",
}  # fmt: skip


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags, self.attrs, self.csp = [], [], None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs += attrs
        a = dict(attrs)
        if tag == "meta" and a.get("http-equiv") == "Content-Security-Policy":
            self.csp = a["content"]


def check(cid, verdict, cls="A", weight=2.0, **kw):
    base = {
        "id": cid,
        "rule_version": 1,
        "title": f"Check {cid}",
        "class": cls,
        "basis": "our reading",
        "scored": weight > 0,
        "weight": weight,
        "verdict": verdict,
        "evidence": [{"file": f"evidence/{cid}.html"}],
    }
    if verdict == "fail":
        base["fix"] = f"Fix {cid}"
    if verdict == "cannot determine":
        base["reason"] = "no facts from source: policy"
    return {**base, **kw}


def report(checks, **kw):
    return {
        "ruleset_version": "0.1.0",
        "target": "fake.test",
        "scan_date": "2026-11-29",
        "disabled_sources": [],
        "checks": checks,
        "score": 0.5,
        "coverage": {"determined": 3, "total": 4, "share": 0.75},
        **kw,
    }


def render(tmp_path, data):
    return render_report(data, tmp_path).read_text(encoding="utf-8")


def test_every_verdict_type_renders(tmp_path):
    out = render(
        tmp_path,
        report(
            [
                check("P1", "pass"),
                check("FA", "fail", cls="A", weight=1),
                check("FB", "fail", cls="B", weight=3, basis="stated in the law"),
                check("NA", "not applicable"),
                check("CD", "cannot determine"),
            ]
        ),
    )
    for cid in ("P1", "FA", "FB", "NA", "CD"):
        assert f"Check {cid}" in out
    assert (
        "Likely gap, check by hand" in out
    )  # class B fail wording (masterplan section 7)
    assert "Fix FB" in out and "no facts from source: policy" in out
    assert "stated in the law" in out and "our reading" in out
    assert "50%" in out and "3 of 4 checks" in out
    assert "not legal advice" in out and "readiness, not violations" in out
    assert "0.1.0" in out and "2026-11-29" in out
    # to fix in priority order: higher weight first
    assert out.index("Check FB") < out.index("Check FA")


def test_fix_order_class_a_before_b_at_equal_weight(tmp_path):
    out = render(tmp_path, report([check("FB", "fail", cls="B"), check("FA", "fail")]))
    assert out.index("Check FA") < out.index("Check FB")


def test_no_score_when_nothing_decided(tmp_path):
    data = report([check("CD", "cannot determine")], score=None)
    data["coverage"] = {"determined": 0, "total": 1, "share": 0.0}
    assert "No score" in render(tmp_path, data)


def test_evidence_viewer_shows_screenshot_request_and_quote(tmp_path):
    (tmp_path / "evidence").mkdir()
    (tmp_path / "evidence" / "policy.txt").write_text(
        "We collect your <b>email</b> address.", encoding="utf-8"
    )
    (tmp_path / "evidence" / "banner.png").write_bytes(b"png")
    ev = [
        {"file": "evidence/banner.png"},
        {"file": "evidence/home.har", "request_id": "req-7"},
        {"file": "evidence/policy.txt", "start": 11, "end": 28},
    ]
    out = render(tmp_path, report([check("P1", "pass", evidence=ev)]))
    page = Page(out)
    assert ("src", "evidence/banner.png") in page.attrs
    assert "req-7" in out
    assert (
        "your &lt;b&gt;email&lt;/b&gt;" in out
    )  # quote taken from the saved text, escaped


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "../secret.txt",
        "evidence/../../x",
        "javascript:alert(1)",
        "JaVaScRiPt:alert(1)",
        "data:image/svg+xml,<svg onload=alert(1)>",
        "https://evil.test/x.png",
        "//evil.test/x.png",
        "C:\\x.png",
        "evidence\\..\\x",
        "",
    ],
)
def test_unsafe_evidence_paths_rejected(path):
    assert safe_evidence_path(path) is None


def test_safe_evidence_path_allows_plain_relative_names_only():
    assert safe_evidence_path("evidence/3f9a.png") == "evidence/3f9a.png"
    assert safe_evidence_path("evidence/home.html#a12") is None  # files are hash-named
    assert safe_evidence_path("evidence/my file.png") is None


PAYLOADS = [
    "<script>alert(1)</script>",
    "</script><script>alert(2)</script>",
    '"><img src=x onerror=alert(3)>',
    "' onmouseover='alert(4)",
    "<svg/onload=alert(5)>",
    "<iframe src=javascript:alert(6)></iframe>",
    "</style><script>alert(7)</script>",
    "</title><script>alert(8)</script>",
    "x" * 200_000,
]
HOSTILE_PATHS = [
    "javascript:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "data:image/svg+xml;base64,PHN2ZyBvbmxvYWQ9YWxlcnQoMSk+",
    "evidence/<svg onload=alert(1)>.png",
    'evidence/x.png" onerror="alert(1)',
    "../../../etc/passwd",
]


def test_sec_xss_01_hostile_report_cannot_run_script(tmp_path):
    p = " | ".join(PAYLOADS)
    (tmp_path / "evidence").mkdir()
    (tmp_path / "evidence" / "policy.txt").write_text(p, encoding="utf-8")
    ev = [{"file": f, "request_id": p} for f in HOSTILE_PATHS] + [
        {"file": "evidence/policy.txt", "start": 0, "end": len(p)}
    ]
    hostile = [
        check(
            "<script>alert(0)</script>",
            v,
            cls=c,
            title=p,
            basis=p,
            evidence=ev,
            **extra,
        )
        for v, c, extra in [
            ("pass", "A", {}),
            ("fail", "B", {"fix": p}),
            ("not applicable", "A", {}),
            ("cannot determine", "B", {"reason": p}),
        ]
    ]
    out = render(
        tmp_path,
        report(
            hostile,
            target=p,
            ruleset_version=p,
            pipeline_version=p,
            disabled_sources=["policy"],
        ),
    )
    page = Page(out)

    assert "script" not in page.tags
    assert set(page.tags) <= ALLOWED_TAGS
    for name, value in page.attrs:
        assert not name.startswith("on"), (name, value)
        if name in ("href", "src"):
            assert ":" not in value and not value.startswith("/") and ".." not in value
    assert page.csp is not None
    assert "script-src 'none'" in page.csp and "default-src 'none'" in page.csp
    assert "unsafe-inline" not in page.csp
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out  # shown as text, not dropped


def test_sec_xss_02_scanned_urls_never_clickable(tmp_path):
    ev = [{"file": f} for f in HOSTILE_PATHS]
    page = Page(render(tmp_path, report([check("P1", "pass", evidence=ev)])))
    assert not [v for k, v in page.attrs if k in ("href", "src")]


def test_sec_xss_01_a_saved_page_is_named_not_linked_in_the_file_report(tmp_path):
    """Task 4.8 review: opened from disk, a saved page would run the site's script."""
    (tmp_path / "evidence").mkdir()
    (tmp_path / "evidence" / "home.html").write_text("<script>alert(1)</script>")
    (tmp_path / "evidence" / "policy.txt").write_text("text")
    ev = [{"file": "evidence/home.html"}, {"file": "evidence/policy.txt"}]
    out = render(tmp_path, report([check("P1", "pass", evidence=ev)]))
    hrefs = [v for k, v in Page(out).attrs if k == "href"]
    assert hrefs == ["evidence/policy.txt"] and "evidence/home.html" in out


def test_sec_xss_01_text_that_reorders_or_hides_itself_is_shown(tmp_path):
    """Task 4.8 review: a bidi override would make "share with PARTNERS" read as "NO
    PARTNERS" to a reviewer or a blind labeller; it is printed as [U+202E] instead."""
    (tmp_path / "evidence").mkdir()
    text = "we share data with \u202eSRENTRAP ON\u202c and\u200b hide\u2066 this"
    (tmp_path / "evidence" / "policy.txt").write_text(text, encoding="utf-8")
    ev = [{"file": "evidence/policy.txt", "start": 0, "end": len(text)}]
    out = render(tmp_path, report([check("P1", "pass", evidence=ev)], target="a\u202e.test"))
    assert not any(ch in out for ch in "\u202e\u202c\u200b\u2066")
    assert "[U+202E]SRENTRAP ON[U+202C]" in out and "and[U+200B] hide[U+2066]" in out
    # Indic scripts need the zero-width (non-)joiner: kept.
    assert visible_controls("क्\u200dष") == "क्\u200dष"
