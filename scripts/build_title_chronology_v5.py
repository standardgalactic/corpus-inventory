#!/usr/bin/env python3

import csv
import json
import re
import unicodedata

from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone

OUT = Path("chronology/derived")

def load(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def normalize(title):
    title = unicodedata.normalize(
        "NFKC", title
    ).casefold()

    return " ".join(
        re.findall(r"\w+", title)
    )

def timestamp(value):
    if not value:
        return None

    try:
        dt = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if dt.tzinfo is None:
            return None

        return dt.astimezone(timezone.utc)

    except ValueError:
        return None

records = load(
    OUT / "unified-chronology-v5.jsonl"
)

groups = defaultdict(list)

for record in records:
    title = record.get("title") or ""

    key = normalize(title)

    if not key:
        key = record["artifact_id"]

    groups[key].append(record)

catalogue = []

for key, members in groups.items():

    sources = [
        r for r in members
        if r["artifact_type"] == "latex_document"
    ]

    pdfs = [
        r for r in members
        if r["artifact_type"] == "pdf"
    ]

    dates = []

    for pdf in pdfs:
        for obs in pdf["temporal_observations"]:

            if (
                obs["evidence_type"]
                != "pdf_metadata_creation"
            ):
                continue

            dt = timestamp(obs.get("timestamp"))

            if dt:
                dates.append(dt)

    # Candidate associations are retained separately.
    candidate_dates = []

    for source in sources:
        for pdf in source["related_pdf_candidates"]:

            dt = timestamp(
                pdf.get("creation_date")
            )

            if dt:
                candidate_dates.append(dt)

    titles = sorted({
        r["title"]
        for r in members
        if r.get("title")
    })

    source_titles = sorted({
        r["title"]
        for r in sources
        if r.get("title")
    })

    title = (
        source_titles[0] if source_titles
        else titles[0] if titles
        else ""
    )

    catalogue.append({
        "title": title,
        "title_variants": titles,
        "normalized_title": key,
        "source_records": len(sources),
        "pdf_artifacts": len(pdfs),
        "earliest_pdf_creation":
            min(dates).isoformat()
            if dates else None,
        "latest_pdf_creation":
            max(dates).isoformat()
            if dates else None,
        "earliest_candidate_pdf_creation":
            min(candidate_dates).isoformat()
            if candidate_dates else None,
        "artifact_ids": sorted(
            r["artifact_id"] for r in members
        ),
        "grouping_basis":
            "normalized_title_equality",
        "bibliographic_identity_verified": False,
    })

catalogue.sort(key=lambda r: (
    not bool(
        r["earliest_pdf_creation"]
        or r["earliest_candidate_pdf_creation"]
    ),
    r["earliest_pdf_creation"]
    or r["earliest_candidate_pdf_creation"]
    or "",
    r["title"].casefold(),
))

with (
    OUT / "title-chronology-v5.jsonl"
).open("w", encoding="utf-8") as f:

    for record in catalogue:
        f.write(json.dumps(
            record, ensure_ascii=True
        ) + "\n")

with (
    OUT / "title-chronology-v5.tsv"
).open("w", encoding="utf-8", newline="") as f:

    writer = csv.writer(f, delimiter="\t")

    writer.writerow([
        "date",
        "date_basis",
        "title",
        "sources",
        "pdfs",
    ])

    for r in catalogue:

        direct = r["earliest_pdf_creation"]
        candidate = r["earliest_candidate_pdf_creation"]

        dt = direct or candidate or ""

        basis = (
            "pdf_metadata" if direct
            else "candidate_pdf_metadata" if candidate
            else "undated"
        )

        writer.writerow([
            dt[:10],
            basis,
            r["title"],
            r["source_records"],
            r["pdf_artifacts"],
        ])

print("Artifact records:", len(records))
print("Provisional title groups:", len(catalogue))

print("Groups with source records:", sum(
    bool(r["source_records"])
    for r in catalogue
))

print("Groups with PDF artifacts:", sum(
    bool(r["pdf_artifacts"])
    for r in catalogue
))

print("Groups with direct PDF dates:", sum(
    bool(r["earliest_pdf_creation"])
    for r in catalogue
))

print("Groups without PDF-derived dates:", sum(
    not (
        r["earliest_pdf_creation"]
        or r["earliest_candidate_pdf_creation"]
    )
    for r in catalogue
))

