#!/usr/bin/env python3

import csv
import json
import re
import hashlib

from pathlib import Path
from collections import Counter

ART = Path("chronology/artifacts")
OUT = Path("chronology/derived")

INPUT = ART / "local-pdf-evidence.jsonl"
CATALOGUE = OUT / "pdf-chronology-v1.jsonl"

def load(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def digest(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

def pdf_hash(record):
    return (
        record.get("pdf_sha256")
        or record.get("sha256")
    )

AUTHOR = re.compile(
    r"^(?:by\s+)?Flyxion(?:is)?$",
    re.I
)

DATE = re.compile(
    r"^(?:"
    r"(?:January|February|March|April|May|June|"
    r"July|August|September|October|November|December)"
    r"\s+(?:\d{1,2},?\s+)?\d{4}"
    r"|\d{4}-\d{2}-\d{2}"
    r"|\d{4}"
    r")$",
    re.I
)

def recover(text):

    lines = [
        " ".join(line.split())
        for line in text.splitlines()
        if line.strip()
    ]

    if not lines:
        return None, "empty_first_page"

    for i, line in enumerate(lines[:20]):

        if not AUTHOR.fullmatch(line):
            continue

        preceding = lines[:i]

        if not preceding:
            return None, "author_without_title"

        if len(preceding) > 8:
            return None, "excessive_title_lines"

        if any(
            re.match(
                r"^(abstract|contents|introduction)$",
                item, re.I
            )
            for item in preceding
        ):
            return None, "ambiguous_opening"

        title = " ".join(preceding)

        if not 5 <= len(title) <= 500:
            return None, "unusual_title_length"

        following = lines[i+1:i+4]

        declared_date = next(
            (
                item for item in following
                if DATE.fullmatch(item)
            ),
            None
        )

        return {
            "title": title,
            "title_lines": preceding,
            "authorial_line": line,
            "declared_date_text": declared_date,
            "following_lines": following,
            "evidence_type":
                "first_page_author_boundary",
            "review_status": "pending_review",
        }, "recovered"

    return None, "no_standalone_author_line"

pdfs = {
    pdf_hash(r): r
    for r in load(INPUT)
}

catalogue = load(CATALOGUE)

records = []
counts = Counter()

for pdf in catalogue:

    h = pdf["pdf_sha256"]
    evidence = pdfs[h]

    recovered, status = recover(
        evidence.get("first_page_text") or ""
    )

    metadata_title = (
        evidence.get("title")
        or evidence.get("metadata_title")
    )

    counts[status] += 1

    if metadata_title:
        counts["metadata_title_available"] += 1

    if recovered and not metadata_title:
        counts["recovered_without_metadata"] += 1

    records.append({
        "version": "pdf-title-evidence-v1",
        "pdf_sha256": h,
        "previous_title": pdf.get("title"),
        "previous_title_basis":
            pdf.get("title_basis"),
        "metadata_title": metadata_title,
        "recovered_title_evidence": recovered,
        "recovery_status": status,
        "paths": pdf.get("paths", []),
        "bibliographic_identity_verified": False,
    })

output = ART / "pdf-title-evidence.jsonl"

with output.open("w", encoding="utf-8") as f:
    for record in records:
        f.write(json.dumps(
            record, ensure_ascii=True
        ) + "\n")

with (
    ART / "pdf-title-review.tsv"
).open("w", encoding="utf-8", newline="") as f:

    writer = csv.writer(f, delimiter="\t")

    writer.writerow([
        "previous_title",
        "metadata_title",
        "recovered_title",
        "declared_date",
        "pdf_sha256",
        "path",
    ])

    for record in records:

        recovered = record[
            "recovered_title_evidence"
        ]

        if not recovered:
            continue

        writer.writerow([
            record["previous_title"],
            record["metadata_title"],
            recovered["title"],
            recovered["declared_date_text"],
            record["pdf_sha256"],
            record["paths"][0]
            if record["paths"] else "",
        ])

summary = {
    "version": "pdf-title-evidence-v1",
    "pdf_artifacts": len(records),
    "counts": dict(counts),
    "input_sha256": digest(INPUT),
    "catalogue_sha256": digest(CATALOGUE),
    "output_sha256": digest(output),
}

(ART / "pdf-title-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n",
    encoding="utf-8"
)

print(json.dumps(summary, indent=2))

