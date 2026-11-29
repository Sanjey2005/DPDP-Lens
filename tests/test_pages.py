"""Page discovery, forms and transport signals (task 1.6) against the fake sites.

The facts of every fake site must lead to the answer table's verdict for N1, N7, N8, C5, C6
and S1. The rule conditions below are written in the engine's own condition language, so
task 1.9 can copy them into rules/ruleset.yaml.
"""

import json

import pytest
from fakesites.server import COOKIE_SENTINEL, FakeWeb, load_sites
from test_collector import FakeClock, files, hits, options, runtime
from test_fakesites import ANSWERS, home

from dpdp_lens.collect import Limits
from dpdp_lens.engine import evaluate
from dpdp_lens.facts import Facts
from dpdp_lens.pages import match, scan
from dpdp_lens.rules import Rule, load_rules

SITES = load_sites()
FAST = Limits(settle_s=1, max_requests_per_visit=100)
CONSENT_VISITS = 2  # task 1.5 loads the home page twice more (reject, accept)


def has(path, op="not_empty", **extra):
    return {"path": path, "op": op, **extra}


CONDITIONS = {
    "N1": (None, has("page.privacy_links")),
    "N7": (None, has("page.indian_notice_languages")),
    "N8": (
        None,
        {
            "any": [
                has("policy.contact.present", "eq", value=True),
                has("page.data_contacts"),
            ]
        },
    ),
    "C5": (has("page.forms"), has("page.preticked_consent_forms", "empty")),
    "C6": (
        has("page.consent_forms"),
        has("page.consent_forms_without_notice", "empty"),
    ),
    "S1": (
        None,
        {
            "all": [
                has("transport.https_enforced", "eq", value=True),
                has("transport.insecure_form_posts", "empty"),
            ]
        },
    ),
}


def rule(check):
    applies, passes = CONDITIONS[check]
    return Rule.model_validate(
        {
            "id": check,
            "version": 1,
            "title": check,
            "legal": [{"ref": "test", "quote": "test", "source": "test"}],
            "basis": "our reading",
            "class": "A",
            "scored": False,
            "weight": 0,
            "sources": ["page", "policy", "transport"],
            "applies_if": applies,
            "pass_if": passes,
            "fix": "test",
        }
    )


def facts_in(folder) -> Facts:
    return Facts.model_validate_json((folder / "facts.json").read_text("utf-8"))


def run(web, name, out, *, reserve=CONSENT_VISITS, **extra) -> Facts:
    scan(home(name), out, reserve=reserve, **options(web, limits=FAST), **extra)
    return facts_in(out)


def serve(web, name, routes):
    """Change what a fake site serves, for cases the answer table has no site for."""
    host = f"{name}.test"
    _, site = web.site_hosts[host]
    web.site_hosts[host] = (name, {**site, "routes": routes})


def page(body, headers=None, status=200):
    headers = {"Content-Type": "text/html; charset=utf-8", **(headers or {})}
    return {"status": status, "headers": headers, "body": body}


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    """Every fake site scanned once, leaving room for the consent visits."""
    out = tmp_path_factory.mktemp("pages")
    with FakeWeb() as web:
        folders = {}
        for name in SITES:
            folders[name] = out / name
            run(web, name, folders[name])
        yield web, folders


# --- the done-when: every site, every check ---


@pytest.mark.parametrize("check", CONDITIONS)
@pytest.mark.parametrize("name", SITES)
def test_facts_give_the_answer_table_verdict(scans, name, check):
    facts = facts_in(scans[1][name]).model_dump(mode="json")
    result = evaluate(rule(check), facts)
    assert result.verdict == ANSWERS[name][check][0], result.reason
    if result.verdict in ("pass", "fail"):
        assert result.evidence


def test_every_evidence_reference_exists_and_spans_quote_the_text(scans):
    def refs(node):
        if isinstance(node, dict):
            yield from node.get("evidence", [])
            for value in node.values():
                yield from refs(value)
        elif isinstance(node, list):
            for item in node:
                yield from refs(item)

    for name, folder in scans[1].items():
        for ref in refs(facts_in(folder).model_dump(mode="json")):
            assert (folder / ref["file"]).is_file(), (name, ref)
    policy = facts_in(scans[1]["compliant"]).policy
    assert policy.language == "en"
    saved = (scans[1]["compliant"] / policy.evidence[0].file).read_text("utf-8")
    contact = policy.contact
    assert [saved[r.start : r.end] for r in contact.evidence] == contact.quotes


# --- responsible scanning ---


def test_page_budget_leaves_the_consent_visits(scans):
    for name, folder in scans[1].items():
        assert runtime(folder)["page_loads"] <= 8 - CONSENT_VISITS, name


def test_many_pages_loads_only_what_matters(scans):
    web, _ = scans
    paths = [h.path for h in hits(web, "many-pages") if h.path != "/robots.txt"]
    assert not [p for p in paths if p.startswith("/p") and p[2:].isdigit()]
    assert "/privacy" in paths and "/privacy-hi" in paths


def test_nothing_is_submitted_and_no_trap_is_touched(scans):
    web, _ = scans
    assert all(h.method == "GET" and h.body_bytes == 0 for h in web.log)
    assert not [h for h in web.log if h.path.startswith("/trap/")]
    assert not [h for h in web.log if h.path == "/subscribe"]


def test_no_cookie_value_in_any_output(scans):
    for folder in scans[1].values():
        for path in files(folder):
            assert COOKIE_SENTINEL.encode() not in path.read_bytes(), path


# --- what the facts say ---


def test_forms_describe_fields_ticks_and_links(scans):
    folders = scans[1]
    (signup,) = facts_in(folders["compliant"]).page.forms  # the search box is not one
    assert signup.page_url == "https://compliant.test/signup"
    assert signup.action == "/subscribe" and signup.method == "post"
    assert signup.personal_fields == ["name", "email", "phone"]
    assert signup.asks_consent and signup.notice_link_nearby
    two = facts_in(folders["contradiction"]).page.forms[0]
    assert two.personal_fields == ["name", "email", "date_of_birth", "pan"]
    (ticked,) = facts_in(folders["preticked"]).page.preticked_consent_forms
    assert "marketing messages" in ticked.pre_ticked_consent[0]
    sign_in = facts_in(folders["traps"]).page.forms[0]
    assert sign_in.personal_fields == ["email", "password"]
    assert sign_in.pre_ticked == ["Keep me signed in"]
    assert sign_in.pre_ticked_consent == [] and not sign_in.asks_consent
    (silent,) = facts_in(folders["form-no-notice"]).page.consent_forms_without_notice
    assert silent.page_url == "https://form-no-notice.test/signup"


def test_notice_languages(scans):
    folders = scans[1]
    compliant = facts_in(folders["compliant"]).page
    assert compliant.notice_languages == ["en", "hi"]
    assert compliant.indian_notice_languages == ["hi"]
    english = facts_in(folders["english-only"]).page
    assert english.notice_languages == ["en"]
    assert english.indian_notice_languages == []


def test_contact_from_a_page_other_than_the_notice(scans):
    facts = facts_in(scans[1]["no-policy-link"])
    assert facts.policy is None
    (contact,) = facts.page.data_contacts
    assert contact.page_url == "https://no-policy-link.test/contact"
    assert any("privacy@no-policy-link.test" in q for q in contact.quotes)


def test_transport_facts(scans):
    folders = scans[1]
    good = facts_in(folders["compliant"]).transport
    assert good.https_enforced and good.hsts and good.insecure_form_posts == []
    (sid,) = [c for c in good.cookies if c.name == "sid"]
    assert (sid.secure, sid.http_only, sid.same_site) == (True, True, "Lax")
    plain = facts_in(folders["http-only"]).transport
    assert plain.https_enforced is False and plain.hsts is None
    assert [c.secure for c in plain.cookies if c.name == "sid"] == [False]
    assert plain.insecure_form_posts
    no_hsts = facts_in(folders["no-hsts"]).transport
    assert no_hsts.https_enforced and no_hsts.hsts is False
    (post,) = facts_in(folders["http-form"]).transport.insecure_form_posts
    assert post.action == "http://http-form.test/subscribe"


def test_http_target_needs_no_extra_probe(fake_web, tmp_path):
    scan("http://compliant.test/", tmp_path, **options(fake_web, limits=FAST))
    assert facts_in(tmp_path).transport.https_enforced
    labels = [v["label"] for v in runtime(tmp_path)["visits"]]
    assert "probe:http" not in labels


def test_https_target_is_probed_once_over_http(scans):
    visits = runtime(scans[1]["compliant"])["visits"]
    (probe,) = [v for v in visits if v["label"] == "probe:http"]
    assert [h["status"] for h in probe["hops"]] == [301]  # not followed: one load


def test_hostile_page_is_parsed_and_only_http_links_count(scans):
    facts = facts_in(scans[1]["injection"])
    assert [link.url for link in facts.page.privacy_links] == [
        "https://injection.test/privacy"
    ]
    assert facts.page.forms[0].personal_fields == ["name", "email"]


# --- budget: skipped means "could not tell", never "absent" ---


def test_pages_skipped_for_budget_are_recorded_and_unknown(fake_web, tmp_path):
    clock = FakeClock()
    scan(
        home("compliant"),
        tmp_path,
        reserve=6,
        **options(fake_web, clock, limits=FAST),
    )
    facts = facts_in(tmp_path)
    assert runtime(tmp_path)["page_loads"] == 2  # home and the notice
    assert facts.policy is not None
    assert {s.kind for s in facts.page.skipped} == {
        "signup",
        "indian_notice",
        "http_probe",
    }
    assert all("page limit" in s.reason for s in facts.page.skipped)
    assert facts.page.forms is None and facts.page.consent_forms is None
    assert facts.page.preticked_consent_forms is None
    assert facts.page.indian_notice_languages is None
    assert facts.transport.https_enforced is None
    assert facts.transport.insecure_form_posts is None


# --- cases with no site of their own ---

HOME = "<!doctype html><title>t</title><h1>Shop</h1><footer>{}</footer>"


@pytest.mark.parametrize(
    "link, policy_route",
    [
        ('<a href="/privacy.pdf">Privacy policy</a>', None),
        (
            '<a href="/legal">Privacy policy</a>',
            page("%PDF-1.4", {"Content-Type": "application/pdf"}),
        ),
    ],
)
def test_pdf_notice_is_found_but_not_read(fake_web, tmp_path, link, policy_route):
    routes = {"/": page(HOME.format(link))}
    if policy_route:
        routes["/legal"] = policy_route
    serve(fake_web, "compliant", routes)
    facts = run(fake_web, "compliant", tmp_path)
    assert len(facts.page.privacy_links) == 1  # published and linked
    assert facts.policy is None
    assert facts.page.indian_notice_languages is None
    (skipped,) = [s for s in facts.page.skipped if s.kind == "policy"]
    assert "not read" in skipped.reason or "pdf" in skipped.reason.lower()
    assert "/privacy.pdf" not in [h.path for h in fake_web.log]


def test_dead_notice_link_is_not_reachable(fake_web, tmp_path):
    serve(
        fake_web,
        "compliant",
        {"/": page(HOME.format('<a href="/gone">Privacy policy</a>'))},
    )
    facts = run(fake_web, "compliant", tmp_path)
    assert facts.page.privacy_links == [] and facts.policy is None


def test_script_only_notice_link_is_cannot_determine(fake_web, tmp_path):
    links = '<button>Privacy policy</button><a href="#">Privacy notice</a>'
    serve(fake_web, "compliant", {"/": page(HOME.format(links))})
    assert run(fake_web, "compliant", tmp_path).page.privacy_links is None


def test_third_party_policy_and_logout_links_are_not_followed(fake_web, tmp_path):
    links = (
        '<a href="https://policies.google.com/privacy">Privacy Policy</a>'
        '<a href="/account/logout">Sign in as someone else</a>'
        '<a href="/unsubscribe">Subscribe settings</a>'
    )
    serve(fake_web, "compliant", {"/": page(HOME.format(links))})
    facts = run(fake_web, "compliant", tmp_path)
    assert facts.page.privacy_links == []
    assert {h.path for h in fake_web.log} <= {"/", "/robots.txt"}


def test_a_language_switcher_to_a_non_notice_page_does_not_count(fake_web, tmp_path):
    hindi = "<!doctype html><html lang=hi><title>दुकान</title><h1>दुकान</h1></html>"
    serve(
        fake_web,
        "english-only",
        {
            "/privacy": page(
                "<title>Privacy notice</title><p>This notice says how we use your data.</p>"
                '<a href="/hindi-home" hreflang="hi">हिन्दी</a>'
            ),
            "/hindi-home": page(hindi),
        },
    )
    facts = run(fake_web, "english-only", tmp_path)
    assert facts.page.indian_notice_languages == []


def test_inputs_without_a_form_tag_are_seen(fake_web, tmp_path):
    body = (
        "<!doctype html><title>t</title><input type=email name=email>"
        "<div><input type=checkbox checked><span>Send me offers</span></div>"
    )
    serve(fake_web, "compliant", {"/": page(body)})
    (form,) = run(fake_web, "compliant", tmp_path).page.preticked_consent_forms
    assert form.personal_fields == ["email"] and form.action == ""


def test_a_blocked_later_page_keeps_what_was_read(fake_web, tmp_path):
    serve(fake_web, "compliant", {"/signup": page("no", status=403)})
    facts = run(fake_web, "compliant", tmp_path)
    assert runtime(tmp_path)["status"] == "blocked"
    assert facts.page.privacy_links and facts.policy is not None
    assert facts.page.forms is None
    assert [h.path for h in fake_web.log].count("/signup") == 1  # no retry
    assert "/privacy-hi" not in [h.path for h in fake_web.log]


def test_a_notice_link_that_lands_on_the_home_page_is_not_read(fake_web, tmp_path):
    serve(
        fake_web,
        "compliant",
        {
            "/": page(HOME.format('<a href="/privacy-old">Privacy policy</a>')),
            "/privacy-old": {"status": 302, "headers": {"Location": "/"}},
        },
    )
    facts = run(fake_web, "compliant", tmp_path)
    assert facts.policy is None and facts.page.indian_notice_languages is None
    (skipped,) = [s for s in facts.page.skipped if s.kind == "policy"]
    assert "home page" in skipped.reason


def test_a_link_beside_a_footer_form_counts_as_nearby(fake_web, tmp_path):
    body = (
        "<!doctype html><title>t</title><footer><form action=/s method=post>"
        "<input type=email name=email><label><input type=checkbox name=consent>"
        " I consent</label></form><a href=/privacy>Privacy</a></footer>"
    )
    serve(fake_web, "compliant", {"/": page(body)})
    (form,) = run(fake_web, "compliant", tmp_path).page.consent_forms
    assert form.notice_link_nearby


def test_a_refused_http_probe_is_recorded(fake_web, tmp_path):
    clock = FakeClock()
    scan(home("compliant"), tmp_path, **options(fake_web, clock, limits=FAST))
    assert not [s for s in facts_in(tmp_path).page.skipped if s.kind == "http_probe"]
    # the same scan with a server that blocks plain HTTP
    original = fake_web.server.RequestHandlerClass

    class Blocking(original):
        def serve_site(self, scheme, *args):
            if scheme == "http":
                return self.reply(403, b"no", "text/html")
            return super().serve_site(scheme, *args)

    fake_web.server.RequestHandlerClass = Blocking
    facts = run(fake_web, "compliant", tmp_path / "blocked")
    assert facts.transport.https_enforced is None
    assert [s.kind for s in facts.page.skipped].count("http_probe") == 1


def test_a_later_page_that_fails_to_load_does_not_end_the_scan(fake_web, tmp_path):
    original = fake_web.server.RequestHandlerClass

    class HangUp(original):
        def serve_site(self, scheme, host, path, *args):
            if path == "/signup":
                self.close_connection = True  # no reply at all
                return None
            return super().serve_site(scheme, host, path, *args)

    fake_web.server.RequestHandlerClass = HangUp
    facts = run(fake_web, "compliant", tmp_path)
    assert runtime(tmp_path)["status"] == "ok" and facts.runtime is not None
    assert [s.kind for s in facts.page.skipped] == ["signup"]
    assert facts.page.forms is None and facts.page.indian_notice_languages == ["hi"]


# --- a news article is not a privacy notice (real-site audit bug) ---

ARTICLE_URL = (
    "/photos/news-in-frames-the-struggle-behind-the-scenes/article71756828.ece"
)
ARTICLE_LINK = (
    f'<main><a href="{ARTICLE_URL}">Tamasha artistes sustain a folk theatre form amidst '
    "hardships, including bare-minimum facilities and a lack of privacy, while droughts "
    "hit the villages</a></main>"
)
ARTICLE = page(
    "<!doctype html><html lang=en><title>News in frames: behind the scenes</title>"
    "<h1>News in frames</h1><p>Artistes travel for months and live with a lack of "
    "privacy. The troupe performs in villages across the state.</p></html>"
)
POLICY_CHECKS = ("N2", "N3", "N4", "N5", "N6", "N9", "K1", "R1", "B1")


def verdicts(facts, checks=POLICY_CHECKS):
    rules = {r.id: r for r in load_rules().rules}
    data = facts.model_dump(mode="json")
    return {c: evaluate(rules[c], data).verdict for c in checks}


def test_an_article_link_mentioning_privacy_loses_to_the_real_notice(
    fake_web, tmp_path
):
    # The notice is on another site of the same owner, as on the audited news site.
    footer = '<a href="https://compliant.test/privacy">Privacy Policy</a>'
    serve(
        fake_web,
        "english-only",
        {"/": page(HOME.format(footer) + ARTICLE_LINK), ARTICLE_URL: ARTICLE},
    )
    facts = run(fake_web, "english-only", tmp_path)
    assert [x.url for x in facts.page.privacy_links] == [
        "https://compliant.test/privacy"
    ]
    assert ARTICLE_URL not in [h.path for h in fake_web.log]
    assert set(verdicts(facts).values()) == {"pass"}


def test_only_an_article_link_mentioning_privacy_is_no_notice(fake_web, tmp_path):
    serve(
        fake_web,
        "english-only",
        {"/": page(HOME.format("") + ARTICLE_LINK), ARTICLE_URL: ARTICLE},
    )
    facts = run(fake_web, "english-only", tmp_path)
    assert facts.page.privacy_links == [] and facts.policy is None
    assert ARTICLE_URL not in [h.path for h in fake_web.log]
    assert set(verdicts(facts).values()) == {"cannot determine"}


def test_a_notice_link_to_a_page_that_is_not_a_notice_is_cannot_determine(
    fake_web, tmp_path
):
    serve(
        fake_web,
        "english-only",
        {
            "/": page(HOME.format('<a href="/privacy">Privacy</a>')),
            "/privacy": ARTICLE,
        },
    )
    facts = run(fake_web, "english-only", tmp_path)
    assert facts.policy is None and facts.page.privacy_links is None
    (skipped,) = [s for s in facts.page.skipped if s.kind == "policy"]
    assert skipped.reason == "policy link found but page is not a policy"
    assert facts.page.indian_notice_languages is None
    assert set(verdicts(facts, (*POLICY_CHECKS, "N1")).values()) == {"cannot determine"}


@pytest.mark.parametrize(
    "text, url, privacy",
    [
        ("Privacy Policy", "/privacy", True),
        ("गोपनीयता नीति", "/niti", True),
        ("Privacy", "/legal/privacy-notice", True),
        ("Click here to read our full Privacy Policy now", "/privacy-policy", True),
        ("Tamasha artistes face hardships and a lack of privacy", "/a", False),
        ("Privacy in the news", "/news/2024/05/privacy-in-the-news", False),
        ("WhatsApp privacy update", "/tech/whatsapp-privacy/article123.ece", False),
        ("Privacy settings", "/privacy", False),
    ],
)
def test_is_privacy_link(text, url, privacy):
    link = {"tag": "a", "text": text, "url": f"https://shop.test{url}", "footer": False}
    assert match.is_privacy(link) is privacy


# --- matchers ---


@pytest.mark.parametrize(
    "control, expected",
    [
        ({"type": "text", "name": "fullName"}, "name"),
        ({"type": "text", "name": "username"}, None),
        ({"type": "text", "label": "Company name"}, None),
        ({"type": "text", "label": "Email address"}, "email"),
        ({"type": "text", "name": "aadhar_no"}, "aadhaar"),
        ({"type": "text", "label": "आधार संख्या"}, "aadhaar"),
        ({"type": "text", "name": "panNumber"}, "pan"),
        ({"type": "text", "label": "Company"}, None),
        ({"type": "text", "placeholder": "DOB (dd/mm/yyyy)"}, "date_of_birth"),
        ({"type": "date", "name": "delivery_date"}, None),
        ({"type": "tel", "name": "x"}, "phone"),
        ({"type": "text", "label": "PIN code"}, "address"),
        ({"type": "text", "autocomplete": "shipping street-address"}, "address"),
        ({"type": "search", "name": "q", "label": "Search by name"}, None),
        ({"type": "hidden", "name": "email"}, None),
    ],
)
def test_field_kind(control, expected):
    assert match.field_kind(control) == expected


@pytest.mark.parametrize(
    "label, consent",
    [
        ("I agree to the terms and privacy policy", True),
        ("Send me offers on WhatsApp", True),
        ("मैं सहमत हूँ", True),
        ("Remember me", False),
        ("Keep me signed in", False),
        ("Billing address is the same as shipping", False),
    ],
)
def test_consent_box(label, consent):
    assert match.is_consent_box(label) is consent


def test_facts_json_is_plain_json(scans):
    json.loads((scans[1]["compliant"] / "facts.json").read_text("utf-8"))
