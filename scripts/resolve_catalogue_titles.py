#!/usr/bin/env python3

import json
import re
import hashlib
import unicodedata

from pathlib import Path
from collections import Counter

ART = Path("chronology/artifacts")
OUT = Path("chronology/derived")

INPUT = OUT / "unified-chronology-v1.jsonl"
EVIDENCE = ART / "pdf-title-evidence.jsonl"
OUTPUT = OUT / "unified-chronology-v2.jsonl"

def load(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def digest(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

def normalize(title):
    return " ".join(re.findall(
        r"\w+",
        unicodedata.normalize(
            "NFKC", title or ""
        ).casefold()
    ))

records = load(INPUT)

evidence = {
    r["pdf_sha256"]: r
    for r in load(EVIDENCE)
}

assert len(records) == 3220
assert len(evidence) == 1588

counts = Counter()
resolved_pdfs = {}

# Resolve rendered artifact titles first.

for r in records:

    r["version"] = "unified-chronology-v2"
    r["previous_title"] = r.get("title")

    if r["artifact_type"] != "pdf":
        continue

    h = r["pdf_sha256"]
    e = evidence[h]

    recovered = (
        e.get("recovered_title_evidence") or {}
    )

    printed = recovered.get("title")
    metadata = e.get("metadata_title")

    r["printed_title_candidate"] = printed
    r["metadata_title"] = metadata

    if printed:
        r["title"] = printed
        r["title_basis"] = (
            "first_page_title_candidate"
        )

    elif metadata:
        r["title"] = metadata
        r["title_basis"] = "pdf_metadata"

    else:
        r["title_basis"] = "filename_fallback"

    r["title_verified"] = False

    if printed and metadata:
        if normalize(printed) != normalize(metadata):
            counts["printed_metadata_disagreement"] += 1

    if r["title"] != r["previous_title"]:
        counts["pdf_titles_changed"] += 1

    counts[r["title_basis"]] += 1

    if recovered.get("declared_date_text"):
        r["temporal_observations"].append({
            "evidence_type":
                "pdf_printed_date_candidate",
            "raw_date_expression":
                recovered["declared_date_text"],
            "review_status": "pending_review",
            "composition_date_verified": False,
        })

    resolved_pdfs[h] = r

# Resolve missing source titles conservatively.

for r in records:

    if r["artifact_type"] != "latex_document":
        continue

    candidates = {}

    for relation in r["related_pdf_candidates"]:

        h = relation["pdf_sha256"]
        pdf = resolved_pdfs[h]

        relation["previous_title"] = relation.get(
            "title"
        )

        relation["title"] = pdf["title"]
        relation["title_basis"] = pdf["title_basis"]

        if pdf["title_basis"] == "filename_fallback":
            continue

        title = pdf["title"]
        key = normalize(title)

        if key:
            candidates.setdefault(key, set()).add(
                title
            )

    r["candidate_pdf_titles"] = sorted({
        title
        for variants in candidates.values()
        for title in variants
    })

    if r.get("title"):
        r["title_basis"] = "source_title"
        counts["source_titles_preserved"] += 1
        continue

    if len(candidates) == 1:

        variants = next(iter(candidates.values()))

        r["title"] = sorted(
            variants,
            key=lambda t: (-len(t), t)
        )[0]

        r["title_basis"] = (
            "unanimous_candidate_pdf_title"
        )

        counts["missing_source_titles_recovered"] += 1

    elif len(candidates) > 1:

        r["title_basis"] = "ambiguous"
        counts["ambiguous_source_titles"] += 1

    else:

        r["title_basis"] = "unresolved"
        counts["unresolved_source_titles"] += 1

    r["title_verified"] = False

with OUTPUT.open("w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(
            r, ensure_ascii=True
        ) + "\n")

summary = {
    "version": "unified-chronology-v2",
    "artifact_records": len(records),
    "counts": dict(counts),
    "previous_catalogue_sha256": digest(INPUT),
    "title_evidence_sha256": digest(EVIDENCE),
    "output_sha256": digest(OUTPUT),
}

(OUT / "title-resolution-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n",
    encoding="utf-8"
)

print(json.dumps(summary, indent=2))

