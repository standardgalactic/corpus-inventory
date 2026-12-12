#!/usr/bin/env python3

import csv
import json
import hashlib
import re

from pathlib import Path
from collections import Counter
from datetime import date

OUT = Path("chronology/derived")

ARTIFACTS = OUT / "unified-chronology-v5.jsonl"
GROUPS = OUT / "title-chronology-v5.jsonl"

def load(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def digest(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

artifacts = {
    r["artifact_id"]: r
    for r in load(ARTIFACTS)
}

groups = load(GROUPS)

counts = Counter()
expression_types = Counter()
rows = []

def valid_interval(obs):

    start = obs.get("calendar_start")
    end = obs.get("calendar_end")
    precision = obs.get("date_precision")

    if precision not in ("day", "month", "year"):
        return False

    if not start or not end:
        return False

    try:
        return (
            date.fromisoformat(start)
            <= date.fromisoformat(end)
        )
    except ValueError:
        return False

for group in groups:

    r = dict(group)

    declarations = []
    structural_flags = []

    title = r.get("title") or ""

    if re.fullmatch(
        r"(?:#[1-9]\s*)+",
        title.strip()
    ):
        structural_flags.append(
            "parameterized_title"
        )

    direct = r.get("earliest_pdf_creation")
    candidate = r.get(
        "earliest_candidate_pdf_creation"
    )

    previously_undated = not (direct or candidate)

    for aid in r["artifact_ids"]:

        artifact = artifacts[aid]

        for entry in artifact.get(
            "temporal_observations", []
        ):

            kind = entry["evidence_type"]
            obs = entry.get("observation", {})

            if kind == "source_date_declaration":

                expression_type = obs.get(
                    "date_expression_type",
                    "unknown"
                )

                if previously_undated:
                    expression_types[
                        expression_type
                    ] += 1

                if (
                    expression_type
                    != "explicit_calendar"
                ):
                    continue

                if not valid_interval(obs):
                    continue

                declarations.append({
                    "artifact_id": aid,
                    "evidence_type": kind,
                    "calendar_start":
                        obs["calendar_start"],
                    "calendar_end":
                        obs["calendar_end"],
                    "precision":
                        obs["date_precision"],
                    "raw_expression":
                        obs.get(
                            "raw_date_expressions"
                        ),
                })

            elif kind == "manual_date_expression":

                if entry.get("interpretation") not in (
                    "explicit_authorial_date",
                    "explicit_calendar_context",
                ):
                    continue

                if not valid_interval(obs):
                    continue

                declarations.append({
                    "artifact_id": aid,
                    "evidence_type": kind,
                    "calendar_start":
                        obs["calendar_start"],
                    "calendar_end":
                        obs["calendar_end"],
                    "precision":
                        obs["date_precision"],
                    "raw_expression":
                        obs.get(
                            "raw_date_expression"
                        ),
                })

    declarations.sort(key=lambda d: (
        d["calendar_start"],
        d["calendar_end"],
        d["artifact_id"],
    ))

    r["declared_date_evidence"] = declarations
    r["structural_review_flags"] = structural_flags

    r["chronological_start"] = None
    r["chronological_end"] = None
    r["chronological_precision"] = None
    r["chronological_basis"] = "undated"

    if direct:

        r["chronological_start"] = direct[:10]
        r["chronological_end"] = direct[:10]
        r["chronological_precision"] = "day"
        r["chronological_basis"] = (
            "pdf_metadata_creation"
        )

    elif candidate:

        r["chronological_start"] = candidate[:10]
        r["chronological_end"] = candidate[:10]
        r["chronological_precision"] = "day"
        r["chronological_basis"] = (
            "candidate_pdf_metadata_creation"
        )

    elif declarations:

        earliest = declarations[0]

        r["chronological_start"] = earliest[
            "calendar_start"
        ]

        r["chronological_end"] = earliest[
            "calendar_end"
        ]

        r["chronological_precision"] = earliest[
            "precision"
        ]

        r["chronological_basis"] = earliest[
            "evidence_type"
        ]

        counts[
            "previously_undated_groups_recovered"
        ] += 1

    if declarations:

        intervals = {
            (
                d["calendar_start"],
                d["calendar_end"]
            )
            for d in declarations
        }

        r["distinct_declared_intervals"] = len(
            intervals
        )

        # Disjoint intervals may represent different
        # editions rather than contradictory evidence.
        r["disjoint_declared_intervals"] = (
            max(d["calendar_start"]
                for d in declarations)
            >
            min(d["calendar_end"]
                for d in declarations)
        )

    r["composition_date_verified"] = False

    counts[r["chronological_basis"]] += 1

    if structural_flags:
        counts["structurally_flagged_groups"] += 1

    rows.append(r)

rows.sort(key=lambda r: (
    not bool(r["chronological_start"]),
    r["chronological_start"] or "",
    (r["title"] or "").casefold(),
))

output = OUT / "augmented-chronology-v4.jsonl"

with output.open("w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(
            r, ensure_ascii=True
        ) + "\n")

def display_date(r):

    value = r["chronological_start"]

    if not value:
        return ""

    precision = r["chronological_precision"]

    if precision == "year":
        return value[:4]

    if precision == "month":
        return value[:7]

    return value

with (
    OUT / "augmented-chronology-v4.tsv"
).open("w", encoding="utf-8", newline="") as f:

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

    for r in rows:
        writer.writerow([
            display_date(r),
            r["title"],
            r["chronological_basis"],
            r["chronological_precision"],
            r["source_records"],
            r["pdf_artifacts"],
            ";".join(r["structural_review_flags"]),
        ])

summary = {
    "version": "augmented-chronology-v4",
    "title_groups": len(rows),
    "counts": dict(counts),
    "previously_undated_expression_types":
        dict(expression_types),
    "input_sha256": {
        "artifacts": digest(ARTIFACTS),
        "groups": digest(GROUPS),
    },
    "output_sha256": digest(output),
}

(OUT / "augmented-chronology-v4-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n",
    encoding="utf-8"
)

print(json.dumps(summary, indent=2))

