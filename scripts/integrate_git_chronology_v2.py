#!/usr/bin/env python3

import json
import csv
import hashlib

from pathlib import Path
from collections import Counter

OUT = Path("chronology/derived")

BASE = OUT / "augmented-chronology-v4.jsonl"
GIT = OUT / "git-temporal-evidence-v2.jsonl"
OUTPUT = OUT / "augmented-chronology-v5.jsonl"
TSV = OUT / "augmented-chronology-v5.tsv"

def load(path):
    return [
        json.loads(line)
        for line in path.read_text().splitlines()
        if line.strip()
    ]

groups = load(BASE)
git_records = load(GIT)

git_dates = {
    r["artifact_id"]: r
    for r in git_records
}

assert len(git_records) == 122
assert len(git_dates) == 122

excluded_id = (
    "tex:442eeca88ad66c911534727ced0528b655"
    "4406e3453ad56ee24088634afce935"
)

assert excluded_id not in git_dates

counts = Counter()

for group in groups:

    assert excluded_id not in group["artifact_ids"]

    evidence = [
        git_dates[aid]
        for aid in group["artifact_ids"]
        if aid in git_dates
    ]

    group["git_temporal_evidence"] = evidence
    group["composition_date_verified"] = False

    if group.get("chronological_start"):
        counts["previously_dated_groups"] += 1
        continue

    candidates = [
        e for e in evidence
        if e.get("provisional_date")
    ]

    if not candidates:
        counts["remaining_undated_groups"] += 1
        continue

    selected = min(
        candidates,
        key=lambda e: (
            e["provisional_date"],
            e["artifact_id"],
        )
    )

    date = selected["provisional_date"]

    group["chronological_start"] = date
    group["chronological_end"] = date
    group["chronological_precision"] = "day"
    group["chronological_basis"] = (
        selected["provisional_date_basis"]
    )

    group["selected_git_evidence"] = selected

    counts["newly_dated_groups"] += 1
    counts[group["chronological_basis"]] += 1

groups.sort(key=lambda g: (
    g.get("chronological_start") or "9999",
    g.get("title") or "",
))

with OUTPUT.open("w", encoding="utf-8") as f:
    for group in groups:
        f.write(
            json.dumps(group, ensure_ascii=False)
            + "\n"
        )

with TSV.open(
    "w", newline="", encoding="utf-8"
) as f:

    writer = csv.writer(f, delimiter="\t")

    writer.writerow([
        "date",
        "title",
        "date_basis",
        "precision",
        "sources",
        "pdfs",
        "review_flags",
    ])

    for g in groups:

        date = g.get("chronological_start") or ""
        precision = g.get("chronological_precision") or ""

        if precision == "year":
            date = date[:4]
        elif precision == "month":
            date = date[:7]

        writer.writerow([
            date,
            g.get("title") or "",
            g.get("chronological_basis") or "undated",
            precision,
            g.get("source_records", 0),
            g.get("pdf_artifacts", 0),
            ";".join(g.get(
                "structural_review_flags", []
            )),
        ])

summary = {
    "version": "augmented-chronology-v5",
    "title_groups": len(groups),
    "git_source_records": len(git_records),
    "counts": dict(counts),
    "date_basis_distribution": dict(Counter(
        g.get("chronological_basis") or "undated"
        for g in groups
    )),
    "input_sha256": {
        str(p): hashlib.sha256(
            p.read_bytes()
        ).hexdigest()
        for p in (BASE, GIT)
    },
    "output_sha256": hashlib.sha256(
        OUTPUT.read_bytes()
    ).hexdigest(),
    "composition_dates_verified": False,
}

summary_path = OUT / "augmented-chronology-v5-summary.json"

summary_path.write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))

print("\nRemaining undated groups:")

for g in groups:
    if not g.get("chronological_start"):
        print(
            repr(g.get("title")),
            g["artifact_ids"]
        )

