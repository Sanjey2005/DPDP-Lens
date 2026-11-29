# Study dashboard, method page and static export (task 3.4)

Files: `dpdp_lens/dashboard/__init__.py` (figures, pages, export, no-names check), `dpdp_lens/dashboard/templates/` (`base`, `index`, `method`), `dpdp_lens/dashboard/static/` (our CSS and `dashboard.js`, plus Chart.js 4.5.1 and its licence), `dpdp export-static` in `dpdp_lens/cli.py`, the suppression in `GET /api/aggregates` (`dpdp_lens/api/__init__.py`). Tests: `tests/test_dashboard.py` with the fake sites list `tests/dashboard_sites.csv`, and the aggregates test in `tests/test_api.py`.

## What it does

| Page | Shows |
|---|---|
| `/dashboard/` (`index.html`) | readiness score distribution and median; most common gaps; rate per check beside its precision and recall; policy versus practice (X1, X2); sector table and per-sector gap rates |
| `/dashboard/method.html` (`method.html`) | the sample, failures by reason, how to read the figures, intervals and small groups, limits, versions |

```
uv run dpdp export-static site/ [--sites data/sites.csv] [--eval results/eval/checks.json]
```

writes `index.html`, `method.html` and `static/` into `site/`, ready for GitHub Pages (task 5.1). The database comes from `DPDP_DATABASE_URL`. The live pages on `dpdp serve` and the export use the same `build()` and the same templates. The export then searches every file it wrote for the sites list's domains and names. If it finds one it exits 1 and prints only counts, never the name. With no sites list found it refuses to export at all ("no sites list, cannot run the no-names check"), since the check could not run. The live pages rebuild their figures at most once a minute (`cached_build`), so the public, unauthenticated pages cannot be used to load the database.

## Where the numbers come from

- **Study scans only.** Scores come from `scans WHERE kind = 'study'`, verdicts from the `study_verdicts` view. A private scan never reaches a figure; a test puts a check that exists only in a private scan into the database and shows it is absent.
- **One result per site.** A site is its registrable domain (`www.x.in` and `m.x.in` are `x.in`, as in the worker). It counts once: its latest finished study scan, otherwise its latest study scan. So a retry after a failure is not counted twice.
- **Sectors** come from the sites list (`--sites`, else `DPDP_SITES_CSV`, else `data/sites.csv`), matched like `dpdp_lens/site.py`: the host is the domain or a subdomain of it. A scan not in the list goes under "not in the sites list".
- **Gap rate** of a check = fails ÷ (passes + fails). "Not applicable" and "cannot determine" are counted beside it, never in it.
- **Score** is each scan's stored score (the weighted share of `audit-and-score.md`). The histogram has ten 10-point bins; scans with no score are counted separately.
- **Wording** follows masterplan section 7: each check shows its basis ("stated in the law" or "our reading") and class; a class A fail reads "gap", a class B fail "likely gap, check by hand"; indicators are tagged "not scored". Both pages carry "readiness, not violations" and "not legal advice".
- **Failures** are published only as fixed kinds (`FAILURE_KINDS`: evidence size cap, time limit, refused by the collector, worker stopped, scan process crashed, evidence missing, other error). The raw `failure_reason` can contain the site's URL, so it is never shown. A blocked or robots-refused scan is "done" with no score; the method page counts those.
- Every number on the pages is computed in `build()`. The only constants are the group minimum (5) and the interval level (95%), and the pages print both.

## Intervals: Wilson

Every rate has a 95% **Wilson score interval**. With p = k/n and z = 1.96:

```
centre = (p + z²/2n) / (1 + z²/n)
half   = z · √(p(1−p)/n + z²/4n²) / (1 + z²/n)
```

Why Wilson: groups are small (a sector has 15 sites at most), and many rates are near 0% or 100%. The plain normal ("Wald") interval goes below 0% or above 100% there, and gives a zero-width interval at 0 of n. Wilson stays inside 0–100% and keeps close to its stated 95% coverage for small n (Brown, Cai and DasGupta 2001 recommend it). It needs only the standard library. The test checks it against a value worked by hand for 5 of 10 (0.237 to 0.763). The median score has no interval: it is not a proportion. Add a bootstrap interval in 4.6 if the findings need one.

## Groups under 5 sites (SEC-NAMES-02)

No figure is shown for a group of fewer than 5 sites (`MIN_GROUP`). A group is anything a figure is computed over:

- the whole study (fewer than 5 finished sites: no figure at all);
- a sector (its site count, median and per-check rates read "fewer than 5 sites, not shown", and it is left out of the chart);
- a check's decided sites, overall or within a sector (for example K2, which applies only to child-directed sites);
- a median (fewer than 5 scored sites).

**Complementary suppression** (`hide_small`). Hiding a small group is not enough when the total is published: with sectors of 10, 10 and 3 sites, the 3 would be the total minus the two shown sectors. The same holds for several hidden groups together: sectors of 2 and 1 would give a combined figure for 3 sites. So while the hidden groups of a breakdown add up to more than 0 and fewer than 5 sites, the smallest shown group is hidden too. Subtraction then only ever gives the sum of the hidden groups, and that sum covers at least 5 sites. It applies to the sector breakdown (site count, median and every per-check cell of a sector go together) and, separately, to the sector cells of each check, starting from the sectors already hidden, because a check's decided sites differ from sector to sector. Hidden groups with no sites at all give nothing away. Tests: sectors of 10, 10 and 3; of 10, 10, 2 and 1; and a check whose two hidden cells add up to 4 decided sites.

**Whole-study figures** (the histogram, the median, the per-check rates, the sample and failure counts on the method page) are shown only when the study has at least 5 finished sites. Histogram bins with small counts are kept (decided with the orchestrator): a bin with one site says nothing about which site it is.

**`GET /api/aggregates`** returns the dashboard's own overall figures (`cached_build`): sites, not scans (5 scans of one site are one site), and only decided verdicts (pass, fail) count toward a check's group, so 2 fails, 1 pass and 20 "not applicable" is a group of 3 and is withheld. A withheld check is listed in `suppressed`. With fewer than 5 study sites, `study_sites` is `null` and `checks` is empty. The API has no sector breakdown.

## Precision and recall: the file task 4.1 writes

The dashboard reads `results/eval/checks.json` (`--eval`, else `DPDP_EVAL_RESULTS`). If it does not exist, every check reads "not measured yet". A file that does not match the format stops the page and the export: a wrong trust figure is worse than none.

```json
{
  "label_set": "test",
  "pipeline_version": "1.0",
  "checks": {
    "N1": {"precision": 0.91, "precision_ci": [0.80, 0.96],
           "recall": 0.83, "recall_ci": [0.70, 0.91], "n": 50}
  }
}
```

- `label_set` (required): the label set the figures come from; only `test` should be published (dev labels are never reported as accuracy).
- `checks`: one entry per check id. Each field is optional. `precision` and `recall` are between 0 and 1, the `_ci` pairs are their intervals, and `n` is the number of labelled sites. A check that is missing, or a field that is `null`, reads "not measured yet". Other keys are ignored, so 4.1 may add coverage or agreement.

## No site names (SEC-NAMES-01)

`find_site_names(root, sites_csv)` searches every file under `root` (pages, CSS, scripts) for each row of the sites list:

Both sides are normalised first: JSON `\uXXXX`, HTML and percent escapes are undone, spacing collapsed and case folded. Then:

- the **domain** matches as itself, with `www.`, as any subdomain or with a trailing dot, in its Unicode and its `xn--` form, but not inside a longer label (`x.in` is not found in `max.in` or `x.india`);
- the **name** matches as whole words, with a space, a hyphen or nothing between them (`Golf&nbsp;Times`, `golf-times` and `GolfTimes` all match "Golf Times").

It returns (file, row number, "domain" or "name"), never the name itself, so it can run in a public CI log (T68). `tests/test_dashboard.py` runs it on the seeded export and on the live pages, using `tests/dashboard_sites.csv`, which has the same columns as `data/sites.csv`. A second test plants each form (subdomain, `www.`, capitals, trailing dot, JSON and percent escapes, `xn--`, hyphenated and joined names) to prove the matcher finds it.

**On the real data (tasks 4.6, 4.7, 5.1):**

```bash
uv run dpdp export-static site/ --sites data/sites.csv
DPDP_NAMES_EXPORT=site DPDP_NAMES_SITES=data/sites.csv \
  uv run pytest tests/test_dashboard.py -k no_listed_site
```

With `DPDP_NAMES_EXPORT` set, the test checks that folder against that list (default `data/sites.csv`) and needs no database. A real name that is also an ordinary word on our pages would be a false alarm; that fails closed. Rename the text on the page, not the check.

## Strict content security policy

The pages load only our own files: `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'`. It is sent as a header by the app (plus `frame-ancestors 'none'`) and as a `<meta>` in the export. No inline script, no `style=` attribute, nothing from another origin (a test checks every tag). `dashboard.js` reads each chart's numbers from a `data-chart` attribute (Jinja's `tojson`, inside single quotes as its documentation requires) and draws it with Chart.js. The same numbers are in a table beside every chart, which is what a screen reader and the tests read. The charts are `aria-hidden`. Nothing on these pages comes from a scanned site except counts. Autoescape is on anyway.

## Decisions

- The live dashboard pages are public (no sign-in): they show exactly what the static export publishes. `GET /api/aggregates` still needs sign-in.
- Chart.js 4.5.1 (MIT) from the npm registry, integrity checked by npm, copied unmodified to `static/chart.umd.min.js` (sha256 `48444a82d4edcb5bec0f1965faacdde18d9c17db3063d042abada2f705c9f54a`). Its licence is next to it.
- The dev/test/study split is not used to filter the figures yet. All study scans count. "The same figures with the dev sites left out" is task 4.6.
- No database change: the existing `study_verdicts` view and `scans.kind` were enough.

## How to explain it

"The dashboard is a few HTML pages made from the study scans only, never anyone's private scan. Every number is computed from the database when the page is built; none is typed by hand. Each rate has a Wilson interval, which stays sensible for small groups, and sits beside the check's precision and recall from the blind test set, so a reader can see how far to trust it. Any group of fewer than five sites is hidden, so a small sector cannot point to one site. The static export is the same pages written to a folder for GitHub Pages, and before we publish it, a check searches every file for every site name and domain in our list."

## New dependencies and their licences

| Package | Licence | Used for |
|---|---|---|
| Chart.js 4.5.1 (vendored file, not a Python package) | MIT | the three bar charts |
