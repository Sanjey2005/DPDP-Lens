"""Draw the dev/test split of the site sample and validate the file (docs/sampling.md).

python scripts/sample_sites.py data/sites.csv            # validate only
python scripts/sample_sites.py data/sites.csv --assign   # draw the split, then validate
"""

import argparse
import csv
import hashlib
import re
import sys
from collections import Counter

SEED = "20261129"  # fixed before the list was drawn up; never change it to get another draw
COLUMNS = ["domain", "name", "sector", "child_directed", "split"]
SECTORS, PER_SECTOR = 10, 15
DEV_PER_SECTOR, TEST_PER_SECTOR = 1, 5
LABEL = r"[a-z0-9]([a-z0-9-]*[a-z0-9])?"
DOMAIN = re.compile(rf"(?!www\.)({LABEL}\.)+[a-z]{{2,}}")


def assign_split(rows):
    """Fill rows' split in place. Within each sector, sites are ordered by
    SHA-256(seed:domain): the first is dev, the next five test, the rest study.
    The order does not depend on the file's row order or the Python version.
    """
    for sector in {r["sector"] for r in rows}:
        drawn = sorted(
            (r for r in rows if r["sector"] == sector),
            key=lambda r: hashlib.sha256(f"{SEED}:{r['domain']}".encode()).digest(),
        )
        for i, row in enumerate(drawn):
            if i < DEV_PER_SECTOR:
                row["split"] = "dev"
            elif i < DEV_PER_SECTOR + TEST_PER_SECTOR:
                row["split"] = "test"
            else:
                row["split"] = "study"


def validate(file):
    """Return a list of problems in an open CSV file; empty means valid."""
    reader = csv.DictReader(file)
    if reader.fieldnames != COLUMNS:
        return [f"columns must be {','.join(COLUMNS)}, got {reader.fieldnames}"]
    rows = list(reader)
    errors = []
    if len(rows) != SECTORS * PER_SECTOR:
        errors.append(f"{len(rows)} rows, expected {SECTORS * PER_SECTOR}")
    for line, row in enumerate(rows, start=2):
        if None in row or None in row.values():
            return errors + [f"line {line}: wrong number of fields"]
        if not DOMAIN.fullmatch(row["domain"]):
            errors.append(
                f"line {line}: bad domain {row['domain']!r} "
                "(lower-case host name, no scheme, no www, no path)"
            )
        for column in ("name", "sector"):
            if not row[column].strip():
                errors.append(f"line {line}: empty {column}")
        if row["child_directed"] not in ("true", "false"):
            errors.append(f"line {line}: child_directed must be true or false")
        if row["split"] not in ("dev", "test", "study"):
            errors.append(f"line {line}: split must be dev, test or study")
    for domain, n in Counter(r["domain"] for r in rows).items():
        if n > 1:
            errors.append(f"duplicate domain {domain!r}")
    sectors = Counter(r["sector"] for r in rows)
    if len(sectors) != SECTORS:
        errors.append(f"{len(sectors)} sectors, expected {SECTORS}")
    for sector, n in sorted(sectors.items()):
        if n != PER_SECTOR:
            errors.append(f"sector {sector!r}: {n} sites, expected {PER_SECTOR}")
        splits = Counter(r["split"] for r in rows if r["sector"] == sector)
        for split, want in (("dev", DEV_PER_SECTOR), ("test", TEST_PER_SECTOR)):
            if splits[split] != want:
                errors.append(
                    f"sector {sector!r}: {splits[split]} {split}, expected {want}"
                )
    redrawn = [dict(r) for r in rows]
    assign_split(redrawn)
    off = sum(a["split"] != b["split"] for a, b in zip(rows, redrawn))
    if off:
        errors.append(f"{off} rows differ from the seeded draw (run with --assign)")
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path")
    parser.add_argument(
        "--assign", action="store_true", help="rewrite the split column"
    )
    args = parser.parse_args(argv)
    try:
        if args.assign:
            with open(args.path, newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                fields, rows = reader.fieldnames, list(reader)
            if fields != COLUMNS:
                print(
                    f"columns must be {','.join(COLUMNS)}, got {fields}",
                    file=sys.stderr,
                )
                return 1
            assign_split(rows)
            with open(args.path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        with open(args.path, newline="", encoding="utf-8") as f:
            errors = validate(f)
            f.seek(0)
            rows = list(csv.DictReader(f))
    except OSError as e:
        print(e, file=sys.stderr)
        return 1
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    # counts only: this output may end up in a public log
    for split in ("dev", "test", "study"):
        chosen = [r for r in rows if r["split"] == split]
        children = sum(r["child_directed"] == "true" for r in chosen)
        print(f"{split}: {len(chosen)} sites, {children} child-directed")
    print(f"OK: {len(rows)} sites, seed {SEED}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
