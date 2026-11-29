"""Study dashboard, method page and static export (task 3.4).

Every figure is computed here from the study data set: finished study scans and the
``study_verdicts`` view. A private scan never reaches it. No figure is shown for a
group of fewer than ``MIN_GROUP`` sites, and no site name or domain is ever written.
Docs: docs/how-it-works/dashboard.md.
"""

import csv
import html
import math
import os
import re
import shutil
import statistics
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, text

from dpdp_lens.rules import load_rules
from dpdp_lens.site import SITES_CSV
from dpdp_lens.trackers import site_of

HERE = Path(__file__).parent
STATIC = HERE / "static"
MIN_GROUP = 5  # masterplan task 3.4: no public figure for a group of fewer than 5 sites
LEVEL = 0.95
Z = statistics.NormalDist().inv_cdf(1 - (1 - LEVEL) / 2)  # 1.96 for 95%
EVAL_FILE = Path("results/eval/checks.json")  # written by task 4.1 (`dpdp eval`)
UNLISTED = "not in the sites list"
CACHE_SECONDS = 60  # the live pages rebuild at most once a minute
NO_SITES = "no sites list, cannot run the no-names check"
PAGES = {"index.html": "index.html.j2", "method.html": "method.html.j2"}
# Pages load only our own files: no inline script or style, no other origin.
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "base-uri 'none'; form-action 'none'"
)
# A failure reason is free text that can name the site, so only these fixed words are
# ever published. First match wins; anything else is "other error".
FAILURE_KINDS = [
    ("evidence size cap", "evidence size cap reached"),
    ("time limit", "time limit reached"),
    ("scan stopped: failed: time", "time limit reached"),
    ("scan stopped: denied", "refused by the collector (deny list or request forgery)"),
    ("stopped sending heartbeats", "worker stopped"),
    ("scan process exited", "scan process crashed"),
    ("verdicts cite files", "evidence missing for a verdict"),
]

_env = Environment(
    loader=FileSystemLoader(HERE / "templates"),
    autoescape=True,
    undefined=StrictUndefined,
)


# --- precision and recall (written by task 4.1) ---


class Accuracy(BaseModel):
    model_config = ConfigDict(extra="ignore")
    precision: float | None = Field(None, ge=0, le=1)
    recall: float | None = Field(None, ge=0, le=1)
    precision_ci: tuple[float, float] | None = None
    recall_ci: tuple[float, float] | None = None
    n: int | None = Field(None, ge=0)  # labelled sites the figures rest on


class EvalResults(BaseModel):
    model_config = ConfigDict(extra="ignore")
    label_set: str
    pipeline_version: str | None = None
    checks: dict[str, Accuracy]


def load_eval(path: Path | None) -> EvalResults | None:
    """The 4.1 result file, or None when it does not exist yet. A broken file is an
    error: wrong trust figures are worse than none."""
    path = Path(path or os.environ.get("DPDP_EVAL_RESULTS") or EVAL_FILE)
    if not path.is_file():
        return None
    return EvalResults.model_validate_json(path.read_text("utf-8"))


# --- statistics ---


def wilson(k: int, n: int) -> tuple[float, float]:
    """Wilson score interval for k of n: stays inside 0..1 and works for small n and for
    0 or n, where the plain normal interval breaks down."""
    p, z2 = k / n, Z * Z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def rate(k: int, n: int) -> dict | None:
    """k of n with its interval, or None (suppressed) for a group under MIN_GROUP."""
    if n < MIN_GROUP:
        return None
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "p": k / n, "lo": lo, "hi": hi}


def hide_small(sizes: dict[str, int], forced=()) -> set[str]:
    """The groups of one breakdown to hide: those under MIN_GROUP (and ``forced``).

    The published total minus the shown groups gives the hidden groups' sum, so that
    sum must cover MIN_GROUP sites too: while it is above 0 and under MIN_GROUP, the
    smallest shown non-empty group is hidden as well (complementary suppression)."""
    hidden = {g for g, n in sizes.items() if n < MIN_GROUP} | set(forced)
    while 0 < sum(sizes[g] for g in hidden) < MIN_GROUP:
        shown = sorted((n, g) for g, n in sizes.items() if g not in hidden and n > 0)
        if not shown:
            break  # everything is hidden: nothing is published to subtract from
        hidden.add(shown[0][1])
    return hidden


def median(values: list[float]) -> float | None:
    return statistics.median(values) if len(values) >= MIN_GROUP else None


def failure_kind(reason: str | None) -> str:
    low = (reason or "").lower()
    return next((label for key, label in FAILURE_KINDS if key in low), "other error")


# --- data ---


def load_sites(path: Path | None) -> list[dict]:
    path = Path(path or os.environ.get("DPDP_SITES_CSV") or SITES_CSV)
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def sector_of(host: str, sites: list[dict]) -> str:
    """A subdomain matches its listed domain, as in ``dpdp_lens.site``."""
    host = (host or "").lower().rstrip(".")
    for row in sites:
        domain = row["domain"].lower().strip()
        if host == domain or host.endswith("." + domain):
            return row["sector"]
    return UNLISTED


def build(engine: Engine, sites_csv=None, eval_file=None) -> dict:
    """Every figure the pages show, from study scans only. Nothing in the result names a
    site: sites are keyed internally by their registrable domain and then dropped."""
    sites = load_sites(sites_csv)
    with engine.connect() as c:
        scans = c.execute(
            text(
                "SELECT id, target_url, status, score, failure_reason, ruleset_version,"
                " pipeline_version, finished_at FROM scans WHERE kind = 'study'"
                " ORDER BY created_at, id"
            )
        ).all()
        verdicts = c.execute(
            text(
                "SELECT scan_id, check_id, check_class, basis, scored, verdict"
                " FROM study_verdicts"
            )
        ).all()

    # One result per site: its latest finished scan, else its latest scan (a retry pass
    # leaves a failed scan and a done one for the same site).
    latest: dict[str, object] = {}
    for s in scans:
        key = site_of(urlsplit(s.target_url).hostname or "")
        if (
            s.status == "done"
            or latest.get(key) is None
            or latest[key].status != "done"
        ):
            latest[key] = s
    done = {s.id: s for s in latest.values() if s.status == "done"}
    sector = {
        sid: sector_of(urlsplit(s.target_url).hostname or "", sites)
        for sid, s in done.items()
    }

    rules = {r.id: r for r in load_rules().rules}
    order = {rid: i for i, rid in enumerate(rules)}
    meta: dict[str, dict] = {}
    counts: dict[tuple[str, str | None], dict[str, int]] = {}
    for v in verdicts:
        if v.scan_id not in done:
            continue
        meta.setdefault(v.check_id, {"class": v.check_class, "basis": v.basis,
                                     "scored": v.scored})  # fmt: skip
        for group in (None, sector[v.scan_id]):
            tally = counts.setdefault((v.check_id, group), {})
            tally[v.verdict] = tally.get(v.verdict, 0) + 1

    accuracy = load_eval(eval_file)

    def check_row(cid: str, group: str | None) -> dict:
        t = counts.get((cid, group), {})
        fails, passes = t.get("fail", 0), t.get("pass", 0)
        acc = accuracy.checks.get(cid) if accuracy else None
        return {
            "id": cid,
            "title": rules[cid].title if cid in rules else cid,
            **meta[cid],
            "gap": rate(fails, fails + passes),
            "decided": fails + passes,
            "na": t.get("not applicable", 0),
            "cd": t.get("cannot determine", 0),
            "acc": acc,
        }

    check_ids = sorted(meta, key=lambda c: (order.get(c, len(order)), c))
    checks = [check_row(c, None) for c in check_ids]
    n = len(done)
    shown = n >= MIN_GROUP
    if not shown:  # the whole sample is a group under MIN_GROUP: no figure at all
        checks = [dict(c, gap=None, decided=None, na=None, cd=None) for c in checks]

    scored = [s.score for s in done.values() if s.score is not None]
    histogram = None
    if shown and len(scored) >= MIN_GROUP:
        bins = [0] * 10
        for x in scored:
            bins[min(int(x * 10), 9)] += 1
        histogram = [
            {"label": f"{10 * i}–{10 * i + 9}%" if i < 9 else "90–100%", "n": k}
            for i, k in enumerate(bins)
        ]

    names = sorted({*sector.values()} | {r["sector"] for r in sites})
    members = {g: [sid for sid, sec in sector.items() if sec == g] for g in names}
    hidden = hide_small({g: len(ids) for g, ids in members.items()})
    # Per check, the sector cells are a breakdown of their own (decided sites differ).
    cells = {}
    for c in check_ids:
        rows = {g: check_row(c, g) for g in names}
        off = hide_small({g: r["decided"] for g, r in rows.items()}, forced=hidden)
        cells[c] = {g: dict(r, gap=None) if g in off else r for g, r in rows.items()}
    sectors = []
    for g in names:
        show = shown and g not in hidden
        scores = [done[i].score for i in members[g] if done[i].score is not None]
        sectors.append(
            {
                "name": g,
                "sites": len(members[g]) if show else None,
                "median": median(scores) if show else None,
                "checks": [cells[c][g] for c in check_ids] if show else [],
            }
        )

    failures: dict[str, int] = {}
    for s in latest.values():
        if s.status == "failed":
            kind = failure_kind(s.failure_reason)
            failures[kind] = failures.get(kind, 0) + 1
    finished = [s.finished_at for s in done.values() if s.finished_at]
    gaps = sorted(
        (c for c in checks if c["gap"]), key=lambda c: (-c["gap"]["p"], c["id"])
    )
    # Whole-study figures need a study of MIN_GROUP sites (failures included).
    sample = {
        "sites": len(latest),
        "failed": sorted(failures.items(), key=lambda kv: (-kv[1], kv[0])),
        "unfinished": sum(s.status in ("queued", "running") for s in latest.values()),
        "cancelled": sum(s.status == "cancelled" for s in latest.values()),
        "listed": len(sites),
    }
    return {
        "min_group": MIN_GROUP,
        "level": round(LEVEL * 100),
        "shown": shown,
        "sites": n if shown else None,
        "no_score": n - len(scored) if shown else None,
        "median": median(scored) if shown else None,
        "histogram": histogram,
        "checks": checks,
        "gaps": gaps[:10],
        "contradictions": [c for c in checks if c["id"] in ("X1", "X2")],
        "sectors": sectors,
        "sample": sample if shown else None,
        "ruleset_versions": sorted({s.ruleset_version for s in done.values()} - {None}),
        "pipeline_versions": sorted(
            {s.pipeline_version for s in done.values()} - {None}
        ),
        "data_until": max(finished).date().isoformat() if finished else None,
        "eval": accuracy,
    }


# --- pages ---


def charts(data: dict) -> dict:
    """Chart inputs for dashboard.js; the same numbers are in the tables beside them."""
    out = dict.fromkeys(("scores", "gaps", "sectors"))
    if data["histogram"]:
        out["scores"] = {"labels": [b["label"] for b in data["histogram"]],
                         "values": [b["n"] for b in data["histogram"]],
                         "label": "Sites"}  # fmt: skip
    if data["gaps"]:
        out["gaps"] = {"labels": [c["id"] for c in data["gaps"]],
                       "values": [round(c["gap"]["p"] * 100) for c in data["gaps"]],
                       "label": "Gap rate (%)"}  # fmt: skip
    medians = [s for s in data["sectors"] if s["median"] is not None]
    if medians:
        out["sectors"] = {"labels": [s["name"] for s in medians],
                          "values": [round(s["median"] * 100) for s in medians],
                          "label": "Median score (%)"}  # fmt: skip
    return out


def render(name: str, data: dict) -> str:
    """One page as HTML. Links between pages are relative, so the same pages work under
    /dashboard/ and as a static site."""
    return _env.get_template(PAGES[name]).render(d=data, charts=charts(data), csp=CSP)


def export_static(engine: Engine, out: Path, sites_csv: Path, eval_file=None) -> list:
    """Write the pages and their static files into ``out``; then search the result for
    every domain and name in ``sites_csv``. Returns the matches (empty when clean)."""
    if not Path(sites_csv).is_file():
        raise FileNotFoundError(NO_SITES)
    out = Path(out)
    (out / "static").mkdir(parents=True, exist_ok=True)
    data = build(engine, sites_csv, eval_file)
    for name in PAGES:
        (out / name).write_text(render(name, data), encoding="utf-8")
    for f in STATIC.iterdir():
        shutil.copyfile(f, out / "static" / f.name)
    return find_site_names(out, sites_csv)


# --- the no-site-names check (SEC-NAMES-01) ---


def _norm(s: str) -> str:
    """Text as a reader would see it: JSON \\uXXXX, HTML and percent escapes undone,
    spacing collapsed, case folded."""
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), s)
    s = unquote(html.unescape(s))
    return re.sub(r"\s+", " ", s).casefold()


def _domain_forms(domain: str) -> set[str]:
    """The domain without ``www.`` or a trailing dot, in both IDN forms."""
    d = domain.strip().casefold().rstrip(".").removeprefix("www.")
    forms = {d}
    for convert in (lambda x: x.encode("idna").decode("ascii"),
                    lambda x: x.encode("ascii").decode("idna")):  # fmt: skip
        try:
            forms.add(convert(d).casefold())
        except UnicodeError:
            pass
    return {f for f in forms if f}


def find_site_names(root: Path, sites_csv: Path) -> list[tuple[str, int, str]]:
    """(file, sites-list row number, "domain" or "name") for every match under ``root``.

    Both sides are normalised first (``_norm``). A domain matches as itself, with
    ``www.``, as any subdomain or with a trailing dot, in Unicode or ``xn--`` form, but
    not inside a longer label (``x.in`` is not found in ``max.in``). A name matches as
    whole words, with spaces, hyphens or nothing between its words. The result never
    holds the name itself, so it can be printed in a public CI log.
    """
    with Path(sites_csv).open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    patterns = []
    for i, row in enumerate(rows, start=2):  # row 1 is the header
        for form in sorted(_domain_forms(row["domain"])):
            rx = re.compile(rf"(?<![\w-]){re.escape(form)}(?![\w-])")
            patterns.append((i, "domain", rx))
        words = [w for w in re.split(r"[\s-]+", _norm(row.get("name") or "")) if w]
        if words:
            joined = r"[\s-]?".join(map(re.escape, words))
            patterns.append((i, "name", re.compile(rf"(?<!\w){joined}(?!\w)")))
    found = []
    for f in sorted(p for p in Path(root).rglob("*") if p.is_file()):
        body = _norm(f.read_bytes().decode("utf-8", "ignore"))
        rel = f.relative_to(root).as_posix()
        found += [(rel, i, kind) for i, kind, rx in patterns if rx.search(body)]
    return sorted(set(found))


# --- the live pages on the app ---


_lock = threading.Lock()


def cached_build(app) -> dict:
    """``build()`` at most once every CACHE_SECONDS per app, so the public pages cannot
    be used to load the database. Sites list and precision file come from the
    environment (DPDP_SITES_CSV, DPDP_EVAL_RESULTS) or their default paths."""
    with _lock:
        hit = getattr(app.state, "dashboard_cache", None)
        if hit is None or time.monotonic() - hit[0] > CACHE_SECONDS:
            hit = (time.monotonic(), build(app.state.engine))
            app.state.dashboard_cache = hit
    return hit[1]


def mount(app) -> None:
    """GET /dashboard/, /dashboard/index.html, /dashboard/method.html and the static
    files. Public, like the static site: they show only what the export publishes."""
    from fastapi import Request
    from fastapi.responses import HTMLResponse, RedirectResponse
    from fastapi.staticfiles import StaticFiles

    headers = {
        "Content-Security-Policy": CSP + "; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }

    def page(name: str):
        def handler(request: Request):
            return HTMLResponse(render(name, cached_build(request.app)), headers=headers)

        return handler

    app.add_api_route("/dashboard", lambda: RedirectResponse("/dashboard/"),
                      include_in_schema=False)  # fmt: skip
    app.add_api_route("/dashboard/", page("index.html"), response_class=HTMLResponse)
    for name in PAGES:
        app.add_api_route(f"/dashboard/{name}", page(name), response_class=HTMLResponse)
    app.mount("/dashboard/static", StaticFiles(directory=STATIC), name="dashboard-static")
