"""The RFC 9309 robots.txt matcher (task 1.3 review). Pure text in, no network."""

from dpdp_lens.collect.robots import Robots

TOKEN = "DPDP-Lens"


def allows(text, path):
    return Robots(text).allows(TOKEN, path)


def test_longest_match_wins_not_first_match():
    text = "User-agent: *\nAllow: /\nDisallow: /private\n"
    assert allows(text, "/")
    assert allows(text, "/public/page")
    assert not allows(text, "/private")
    assert not allows(text, "/private/x")


def test_allow_wins_a_tie():
    assert allows("User-agent: *\nDisallow: /page\nAllow: /page\n", "/page")


def test_wildcard_and_end_anchor():
    text = "User-agent: *\nDisallow: /*.pdf$\nDisallow: /tmp*/x\n"
    assert not allows(text, "/files/a.pdf")
    assert allows(text, "/files/a.pdf?download=1")
    assert allows(text, "/files/a.html")
    assert not allows(text, "/tmp123/x/y")


def test_groups_for_our_token_are_merged_and_beat_star():
    text = (
        "User-agent: dpdp-lens\nDisallow: /a\n\n"
        "User-agent: *\nDisallow: /\n\n"
        "User-agent: DPDP-Lens\nDisallow: /b\n"
    )
    assert not allows(text, "/a")
    assert not allows(text, "/b")
    assert allows(text, "/c")  # the * group does not apply once ours exists


def test_agent_lines_share_one_group():
    text = "User-agent: other\nUser-agent: DPDP-Lens\nDisallow: /x\n"
    assert not allows(text, "/x")
    assert allows("User-agent: other\nDisallow: /\n", "/x")


def test_comments_blank_values_and_unknown_lines():
    text = (
        "# hello\nUser-agent: *   # all\nDisallow:\nCrawl-delay: 10\nSitemap: /s.xml\n"
    )
    assert allows(text, "/anything")


def test_robots_txt_itself_is_always_allowed():
    assert allows("User-agent: *\nDisallow: /\n", "/robots.txt")
    assert not allows("User-agent: *\nDisallow: /\n", "/")


def test_percent_encoding_and_non_ascii_compare_equal():
    assert not allows(
        "User-agent: *\nDisallow: /फ़ाइल\n",
        "/%E0%A4%AB%E0%A4%BC%E0%A4%BE%E0%A4%87%E0%A4%B2",
    )
