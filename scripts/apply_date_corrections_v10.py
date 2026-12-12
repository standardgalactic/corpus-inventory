#!/usr/bin/env python3

import json
from pathlib import Path
from datetime import date

ROOT = Path("chronology")
BASE = ROOT / "derived/augmented-chronology-v9.jsonl"
OUTPUT = ROOT / "derived/augmented-chronology-v10.jsonl"
LEDGER = ROOT / "artifacts/authorial-date-corrections.jsonl"


def load(path):
    return [
        json.loads(line)
        for line in path.read_text().splitlines()
        if line.strip()
    ]


groups = load(BASE)
corrections = load(LEDGER)

for correction in corrections:
    corrected = correction["date"]
    date.fromisoformat(corrected)

    matches = [
        g for g in groups
        if (
            correction["artifact_id"]
            in g.get("artifact_ids", [])
            if "artifact_id" in correction
            else (g.get("title") or "").startswith(
                correction["title_prefix"]
            )
        )
    ]

    assert len(matches) == 1, (
        correction, len(matches)
    )

    g = matches[0]
    previous = g.get("chronological_start")

    if (
        previous == corrected
        and g.get("chronological_end") == corrected
        and g.get("chronological_precision") == "day"
        and g.get("chronological_basis") == correction["basis"]
    ):
        continue

    g.setdefault(
        "chronology_before_correction",
        {
            key: g.get(key)
            for key in (
                "chronological_start",
                "chronological_end",
                "chronological_precision",
                "chronological_basis",
            )
        }
    )

    g["authorial_date_correction"] = correction
    g["chronological_start"] = corrected
    g["chronological_end"] = corrected
    g["chronological_precision"] = "day"
    g["chronological_basis"] = correction["basis"]
    g["composition_date_verified"] = False

    print(f"{previous} -> {corrected}: {g['title']}")

groups.sort(key=lambda g: (
    g.get("chronological_start") or "9999",
    (g.get("title") or "").casefold()
))

with OUTPUT.open("w", encoding="utf-8") as f:
    for g in groups:
        f.write(json.dumps(g, ensure_ascii=False) + "\n")

print(f"Wrote {len(groups)} records to {OUTPUT}")
