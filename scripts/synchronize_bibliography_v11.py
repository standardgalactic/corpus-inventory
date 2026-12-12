import csv
import json
from pathlib import Path
from collections import Counter

ROOT = Path(".")
BASE = ROOT / "chronology/derived/augmented-chronology-v11.jsonl"

groups = [
    json.loads(line)
    for line in BASE.read_text(encoding="utf-8").splitlines()
    if line.strip()
]

targets = [
    "Abstraction as Reduction: Philosophical Version",
    "The Geometry of Spherepop A Recursive Geometry of Coherence",
    "Spherepop Calculus: A Formal Framework",
    "The Eight-Letter Keyboard: Finger-Channel Invariance",
    "Yarncrawler in Action",
]

corrections = []

for prefix in targets:
    matches = [
        g for g in groups
        if g.get("authorial_date_correction")
        and (g.get("title") or "").startswith(prefix)
    ]

    assert len(matches) == 1, (prefix, len(matches))
    corrections.append(matches[0])


def display_date(g):
    d = g["chronological_start"]
    precision = g["chronological_precision"]

    if precision == "year":
        return d[:4]
    if precision == "month":
        return d[:7]
    return d


def synchronize(path):
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        rows = list(reader)
        fields = reader.fieldnames

    assert fields == ["date", "precision", "title"], fields

    original_count = len(rows)

    for g in corrections:
        title = g["title"]
        old_title = g.get("title_before_correction", title)

        matches = [
            r for r in rows
            if r["title"] in (old_title, title)
        ]

        assert len(matches) == 1, (title, len(matches))

        r = matches[0]

        print(
            f"{r['date']} -> {display_date(g)}: "
            f"{title}"
        )

        r["date"] = display_date(g)
        r["precision"] = g["chronological_precision"]
        r["title"] = title

    rows.sort(key=lambda r: (
        r["date"] or "9999",
        r["title"].casefold()
    ))

    assert len(rows) == original_count

    output = path.with_name(path.stem + "-v11.tsv")

    with output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=fields, delimiter="\t"
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} entries to {output}")
    return rows


synchronize(ROOT / "chronological-bibliography.tsv")

rows = synchronize(
    ROOT / "chronological-bibliography-corrected.tsv"
)

# Generate the Markdown preview.

output = ROOT / "chronological-bibliography-corrected-v11.md"

with output.open("w", encoding="utf-8") as f:
    f.write("# Chronological Bibliography\n\n")
    f.write(
        "Dates represent recovered documentary evidence, "
        "not necessarily verified dates of composition. "
        "Calendar precision is preserved where available.\n\n"
    )

    previous_year = None

    for r in rows:
        d = r["date"]
        year = d[:4] if d else "Undated"

        if year != previous_year:
            f.write(f"\n## {year}\n\n")
            previous_year = year

        f.write(f"- {d or 'Undated'}: {r['title']}\n")

print(f"Wrote {output}")

print("\nAnnual distribution:")
for year, count in sorted(Counter(
    r["date"][:4] or "Undated" for r in rows
).items()):
    print(year, count)
