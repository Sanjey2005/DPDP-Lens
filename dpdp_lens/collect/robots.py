"""robots.txt matching as RFC 9309 says (https://www.rfc-editor.org/rfc/rfc9309).

Python's ``urllib.robotparser`` is not RFC 9309: it takes the first matching rule, not
the longest, has no ``*`` or ``$``, and does not merge repeated groups. This does:

- A group is one or more ``user-agent`` lines followed by rules. Every group whose agent
  equals our product token (case-insensitive) is merged; if none, every ``*`` group is.
- The rule with the longest path pattern that matches wins; on a tie ``allow`` wins.
- ``*`` matches any run of characters; a final ``$`` anchors the end of the path.
- ``/robots.txt`` itself is always allowed. Text only: fetching is the collector's job.
"""

import re
from urllib.parse import quote, unquote

_SAFE = "".join(chr(i) for i in range(33, 127) if chr(i) != "%")


def _normal(path: str) -> str:
    """Percent-encode the same way on both sides, so ``/फ़ाइल`` equals its %-form."""
    return quote(unquote(path), safe=_SAFE)


class Robots:
    def __init__(self, text: str):
        self.groups: list[tuple[set[str], list[tuple[bool, str]]]] = []
        agents: set[str] = set()
        rules: list[tuple[bool, str]] = []
        for raw in text.splitlines():
            key, _, value = raw.split("#", 1)[0].partition(":")
            key, value = key.strip().lower(), value.strip()
            if key == "user-agent":
                if rules:  # a user-agent line after rules starts a new group
                    self.groups.append((agents, rules))
                    agents, rules = set(), []
                agents.add(value.lower())
            elif key in ("allow", "disallow") and agents and value:
                rules.append((key == "allow", value))
        if agents:
            self.groups.append((agents, rules))

    def rules_for(self, token: str) -> list[tuple[bool, str]]:
        token = token.lower()
        for wanted in (token, "*"):
            merged = [
                r for agents, rules in self.groups if wanted in agents for r in rules
            ]
            if any(wanted in agents for agents, _ in self.groups):
                return merged
        return []

    def allows(self, token: str, path: str) -> bool:
        """``path`` is the URL path plus ``?query``, as sent to the server."""
        if path.split("?")[0] == "/robots.txt":
            return True
        path = _normal(path or "/")
        best_len, allowed = -1, True
        for allow, pattern in self.rules_for(token):
            pattern = _normal(pattern)
            if _match(pattern, path):
                length = len(pattern)  # octets: non-ASCII is %-encoded by now
                if length > best_len or (length == best_len and allow):
                    best_len, allowed = length, allow
        return allowed


def _match(pattern: str, path: str) -> bool:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = ".*".join(re.escape(part) for part in body.split("*"))
    return re.match(regex + ("$" if anchored else ""), path) is not None
