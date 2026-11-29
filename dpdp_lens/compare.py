"""Compare two reports of the same site (task 3.3): what is fixed, still open, or new.

A pure function over two ``report.json`` dicts: no database, no file, no network. The web
page and ``dpdp compare`` both call it. Docs: docs/how-it-works/rescan-compare.md.
"""

PASS, FAIL = "pass", "fail"
NOT_CHECKED = "not checked"  # the check is missing from that report (another rule set)
LABELS = {
    "fixed": "Fixed (failed before, passes now)",
    "still_open": "Still open (failed both times)",
    "new": "New (passed or was not checked before, fails now)",
    "changed": "Changed, cannot compare (cannot determine or not applicable on one side)",
}


def compare(old: dict, new: dict) -> dict:
    """The checks of ``new`` against ``old``, in four lists.

    - fixed: fail before, pass now.
    - still_open: fail both times.
    - new: pass or not checked before, fail now.
    - changed: every other change of verdict. It involves "cannot determine", "not
      applicable" or a check one scan did not have, so it is not claimed as fixed or new:
      the earlier or later state is unknown.
    A check with the same verdict twice (and not a fail) is only counted as unchanged.
    Each item has ``rule_changed`` when the rule's version differs between the scans.
    """
    before = {c["id"]: c for c in old["checks"]}
    after = {c["id"]: c for c in new["checks"]}
    lists = {"fixed": [], "still_open": [], "new": [], "changed": []}
    unchanged = 0
    for check_id in [*after, *(i for i in before if i not in after)]:
        was, now = before.get(check_id), after.get(check_id)
        a = was["verdict"] if was else NOT_CHECKED
        b = now["verdict"] if now else NOT_CHECKED
        if a == b != FAIL:
            unchanged += 1
            continue
        if a == FAIL:
            kind = {PASS: "fixed", FAIL: "still_open"}.get(b, "changed")
        else:
            kind = "new" if b == FAIL and a in (PASS, NOT_CHECKED) else "changed"
        check = now or was
        lists[kind].append({
            "id": check_id,
            "title": check["title"],
            "scored": check["scored"],
            "weight": check["weight"],
            "check_class": check["class"],
            "basis": check["basis"],
            "before": a,
            "after": b,
            # The reason (when undecided) and the fix (when failing) are the new scan's.
            "reason": now.get("reason") if now else None,
            "fix": now.get("fix") if now else None,
            "rule_changed": bool(was and now and was["rule_version"] != now["rule_version"]),
        })  # fmt: skip
    for items in lists.values():
        items.sort(
            key=lambda i: -i["weight"]
        )  # stable: heaviest first, then rule order
    return {
        **lists,
        "unchanged": unchanged,
        "same_ruleset": old["ruleset_version"] == new["ruleset_version"],
        "ruleset": (old["ruleset_version"], new["ruleset_version"]),
        "score": (old["score"], new["score"]),
    }


def as_text(result: dict) -> str:
    """The result as plain text, for ``dpdp compare``."""
    lines = []
    if not result["same_ruleset"]:
        old, new = result["ruleset"]
        lines.append(
            f"Note: rule set {old} against {new}. A difference can come from the rules,"
            " not the site."
        )
    old, new = ("none" if s is None else f"{s:.0%}" for s in result["score"])
    lines.append(f"score: {old} -> {new}")
    for kind, label in LABELS.items():
        lines.append(f"\n{label}: {len(result[kind])}")
        lines += [
            f"  {i['id']}  {i['title']}  ({i['before']} -> {i['after']})"
            for i in result[kind]
        ]
    lines.append(f"\nunchanged: {result['unchanged']}")
    return "\n".join(lines)
