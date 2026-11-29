# Fake sites (task 1.2)

Files: `tests/fakesites/` and `tests/test_fakesites.py`. Full description and answer table: [`../fake-sites.md`](../fake-sites.md).

## What it does

A set of small invented websites, each with one known fault (or none), and a table saying what the right verdict is for every check on every site. A local server pretends to be the internet for them, including the tracker companies.

```
test ──► browser or client ──► proxy on 127.0.0.1 (server.py) ──► sites/<name>/ pages
                                        └──► tracker hosts, answered locally
```

## Why it is built this way

- **No real website in tests** (rule 8.1): results repeat exactly, and we load nobody's server.
- **A proxy, not a plain web server.** Each site gets its own host name, so cookies, third parties and robots.txt behave as on the web. The proxy never forwards, so nothing can leave the machine. It is also the shape of the real system, where the browser's only way out is a proxy.
- **Real tracker domains, served locally,** so the same tracker list works in tests and on live sites.
- **Python standard library only** (`http.server`, `ssl`), plus the `openssl` command for a temporary certificate.
- **Answers first.** The table is written before the rules, so a rule cannot be bent to match its own output. It is the specification tasks 1.3 to 1.11 are tested against.
- **Mostly one fault per site,** so a failing test points at one cause. Traps with near-miss wording ("Board of Directors", "Children's Day") check that a rule does not pass on a keyword.

## Adding a site

1. Add an entry in `sites.yaml` and pages in `sites/<name>/`.
2. Add its 23 answers in `answers.yaml`.
3. Run `uv run python tests/fakesites/matrix.py`, then `uv run pytest`.

## Limits

The sites are far simpler than real ones. Passing them shows the logic is right, not that the tool is accurate: accuracy is measured only on hand-labelled real sites (tasks 4.1 and 7.4). No test here runs JavaScript; the page behaviour is first exercised by the browser tests of task 1.3.

## How to explain it

"We built our own small internet where we know the right answer for every check. Collectors and rules have to reproduce that table. Nothing in the tests touches a real website, because the only door out is our own proxy and it forwards nothing."
