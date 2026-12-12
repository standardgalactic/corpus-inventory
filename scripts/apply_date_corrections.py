#!/usr/bin/env python3

import json
import csv
import hashlib

from pathlib import Path
from collections import Counter
from datetime import date

OUT = Path("chronology/derived")

BASE = OUT / "augmented-chronology-v5.jsonl"
OUTPUT = OUT / "augmented-chronology-v6.jsonl"

LEDGER = Path(
    "chronology/artifacts/authorial-date-corrections.jsonl"
)

def load(path):
    return [
        json.loads(line)
        for line in path.open()
        if line.strip()
    ]

groups = load(BASE)
corrections = load(LEDGER)

applied = []

for correction in corrections:

    date.fromisoformat(correction["date"])

    matches = [
        g for g in groups
        if (
            correction.get("artifact_id")
            in g["artifact_ids"]
            if "artifact_id" in correction
            else (g.get("title") or "").startswith(
                correction["title_prefix"]
            )
        )
    ]

    assert len(matches) == 1, (
        correction, len(matches)
    )

    group = matches[0]

    previous = {
        key: group.get(key)
        for key in (
            "chronological_start",
            "chronological_end",
            "chronological_precision",
            "chronological_basis",
        )
    }

    group["chronology_before_correction"] = previous
    group["authorial_date_correction"] = correction

    group["chronological_start"] = correction["date"]
    group["chronological_end"] = correction["date"]
    group["chronological_precision"] = "day"
    group["chronological_basis"] = correction["basis"]
    group["composition_date_verified"] = False

    applied.append({
        "title": group["title"],
        "previous_date": previous["chronological_start"],
        "corrected_date": correction["date"],
        "basis": correction["basis"],
    })

groups.sort(key=lambda g: (
    g.get("chronological_start") or "9999",
    (g.get("title") or "").casefold()
))

with OUTPUT.open("w", encoding="utf-8") as f:
    for group in groups:
        f.write(json.dumps(
            group, ensure_ascii=False
        ) + "\n")

def display_date(g):
    value = g.get("chronological_start") or ""
    precision = g.get("chronological_precision")

    if precision == "year":
        return value[:4]
    if precision == "month":
        return value[:7]
    return value

with (OUT / "augmented-chronology-v6.tsv").open(
    "w", encoding="utf-8", newline=""
) as f:

    writer = csv.writer(f, delimiter="\t")

    writer.writerow([
        "date", "title", "date_basis", "precision",
        "sources", "pdfs", "review_flags"
    ])

    for g in groups:
        writer.writerow([
            display_date(g),
            g.get("title") or "",
            g.get("chronological_basis") or "undated",
            g.get("chronological_precision") or "",
            g.get("source_records", 0),
            g.get("pdf_artifacts", 0),
            ";".join(g.get("structural_review_flags", [])),
        ])

bibliography = [
    g for g in groups
    if "parameterized_title" not in
        g.get("structural_review_flags", [])
]

with Path("chronological-bibliography.tsv").open(
    "w", encoding="utf-8", newline=""
) as f:

    writer = csv.writer(f, delimiter="\t")
    writer.writerow(["date", "title", "date_basis"])

    for g in bibliography:
        writer.writerow([
            display_date(g),
            g.get("title") or "",
            g.get("chronological_basis") or "undated",
        ])

with Path("chronological-bibliography.md").open(
    "w", encoding="utf-8"
) as f:

    f.write("# Chronological Bibliography of Flyxion\n\n")
    f.write("Provisional authorial catalogue, December 2026.\n\n")
    f.write(
        "Dates represent recovered documentary evidence, "
        "not necessarily original composition dates.\n\n"
    )

    previous_year = None

    for g in bibliography:

        d = display_date(g)
        year = d[:4] if d else "Undated"

        if year != previous_year:
            f.write(f"\n## {year}\n\n")
            previous_year = year

        title = g.get("title") or "[Title unresolved]"

        f.write(f"- **{d or 'Undated'}** — {title}\n")

summary = {
    "version": "augmented-chronology-v6",
    "corrections_applied": applied,
    "bibliographic_entries": len(bibliography),
    "dated_entries": sum(
        bool(g.get("chronological_start"))
        for g in bibliography
    ),
    "undated_entries": sum(
        not g.get("chronological_start")
        for g in bibliography
    ),
    "annual_distribution": dict(sorted(Counter(
        display_date(g)[:4] or "Undated"
        for g in bibliography
    ).items())),
    "input_sha256": hashlib.sha256(
        BASE.read_bytes()
    ).hexdigest(),
    "correction_ledger_sha256": hashlib.sha256(
        LEDGER.read_bytes()
    ).hexdigest(),
    "output_sha256": hashlib.sha256(
        OUTPUT.read_bytes()
    ).hexdigest(),
}

(OUT / "augmented-chronology-v6-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
