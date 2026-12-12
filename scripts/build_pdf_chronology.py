#!/usr/bin/env python3

import csv
import json
import hashlib

from pathlib import Path
from collections import Counter, defaultdict

ART = Path("chronology/artifacts")
REL = Path("chronology/relationships")
OUT = Path("chronology/derived")

OUT.mkdir(parents=True, exist_ok=True)

def load(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def write(path, records):
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(
                record, ensure_ascii=True
            ) + "\n")

def pdf_digest(record):
    digest = record.get("pdf_sha256") or record.get("sha256")

    if not digest:
        raise ValueError(
            f"No PDF hash found; fields: {sorted(record)}"
        )

    return digest


def index(rows):
    result = defaultdict(list)

    for row in rows:
        result[row["pdf_sha256"]].append(row)

    return result

pdfs = load(
    ART / "local-pdf-evidence.jsonl"
)

registry = load(
    ART / "authorial-document-registry-v3.jsonl"
)

admitted = {
    r["document_id"] for r in registry
}

original = index(load(
    REL / "pdf-manuscript-candidates.jsonl"
))

supplementary = index(load(
    ART / "unadmitted-source-candidates.jsonl"
))

unlocated = {
    pdf_digest(r)
    for r in load(
        ART / "unlocated-source-pdfs.jsonl"
    )
}

opening = index(load(
    ART / "opening-correspondence.jsonl"
))

fulltext = index(load(
    ART / "fulltext-correspondence.jsonl"
))

modular = index([
    r for r in load(
        ART / "modular-correspondence.jsonl"
    )
    if "pdf_sha256" in r
    and "error" not in r
])

# Reconstruct the previously identified PDF population
# using the original reconciliation decisions.

authorial_hashes = set(unlocated)
authorial_hashes.update(supplementary)

for pdf_hash, relationships in original.items():
    if any(
        r.get("authorial_name_match")
        for r in relationships
    ):
        authorial_hashes.add(pdf_hash)

assert len(authorial_hashes) == 1588, (
    "Unexpected authorial PDF population",
    len(authorial_hashes)
)

records = []

for pdf in pdfs:

    h = pdf_digest(pdf)

    if h not in authorial_hashes:
        continue

    old = original.get(h, [])
    new = supplementary.get(h, [])

    ids = sorted({
        r["document_id"]
        for r in old + new
        if r["document_id"] in admitted
    })

    if old:
        availability = "previous_source_candidate"
    elif new:
        availability = "supplementary_source_candidate"
    else:
        availability = "source_not_located"

    paths = pdf.get("paths", [])

    metadata_title = pdf.get("title") or ""

    if metadata_title.strip():
        title = metadata_title
        title_basis = "pdf_metadata"
    elif paths:
        title = Path(paths[0]).stem
        title_basis = "filename_fallback"
    else:
        title = ""
        title_basis = "unresolved"

    creation = pdf.get("creation_date")

    record = {
        "catalogue_version": "pdf-chronology-v1",
        "pdf_sha256": h,
        "title": title,
        "title_basis": title_basis,
        "corpus_identity": "Flyxion",
        "pdf_metadata_author": pdf.get("author"),
        "pdf_creation_date": creation,
        "pdf_modification_date":
            pdf.get("modification_date"),
        "raw_creation_date":
            pdf.get("raw_creation_date"),
        "pages": pdf.get("pages"),
        "paths": paths,
        "source_availability": availability,
        "candidate_document_ids": ids,
        "candidate_count": len(ids),
        "original_relationships": old,
        "supplementary_relationships": new,
        "opening_correspondence":
            opening.get(h, []),
        "fulltext_correspondence":
            fulltext.get(h, []),
        "modular_correspondence":
            modular.get(h, []),
        "composition_date_verified": False,
        "exact_compilation_verified": False,
    }

    records.append(record)

assert len(records) == 1588

records.sort(key=lambda r: (
    not bool(r["pdf_creation_date"]),
    r["pdf_creation_date"] or "",
    r["title"].casefold(),
    r["pdf_sha256"],
))

write(
    OUT / "pdf-chronology-v1.jsonl",
    records
)

with (
    OUT / "pdf-chronology-v1.tsv"
).open("w", encoding="utf-8", newline="") as f:

    writer = csv.writer(f, delimiter="\t")

    writer.writerow([
        "creation_date",
        "title",
        "title_basis",
        "pages",
        "source_availability",
        "source_candidates",
        "pdf_sha256",
        "path",
    ])

    for r in records:
        writer.writerow([
            r["pdf_creation_date"] or "",
            r["title"],
            r["title_basis"],
            r["pages"],
            r["source_availability"],
            r["candidate_count"],
            r["pdf_sha256"],
            r["paths"][0] if r["paths"] else "",
        ])

monthly = defaultdict(Counter)

for r in records:
    date = r["pdf_creation_date"]
    month = date[:7] if date else "undated"

    monthly[month]["total"] += 1
    monthly[month][r["source_availability"]] += 1

with (
    OUT / "pdf-chronology-monthly.tsv"
).open("w", encoding="utf-8", newline="") as f:

    writer = csv.writer(f, delimiter="\t")

    writer.writerow([
        "month",
        "total",
        "previous_source",
        "supplementary_source",
        "source_not_located",
    ])

    for month, c in sorted(monthly.items()):
        writer.writerow([
            month,
            c["total"],
            c["previous_source_candidate"],
            c["supplementary_source_candidate"],
            c["source_not_located"],
        ])

counts = Counter(
    r["source_availability"]
    for r in records
)

dated = sum(
    bool(r["pdf_creation_date"])
    for r in records
)

summary = {
    "version": "pdf-chronology-v1",
    "pdf_artifacts": len(records),
    "admitted_source_records": len(admitted),
    "dated_pdf_artifacts": dated,
    "undated_pdf_artifacts": len(records) - dated,
    "source_availability": dict(counts),
    "source_candidate_coverage":
        1 - counts["source_not_located"] / len(records),
    "catalogue_sha256": hashlib.sha256(
        (OUT / "pdf-chronology-v1.jsonl").read_bytes()
    ).hexdigest(),
}

(OUT / "pdf-chronology-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n",
    encoding="utf-8"
)

print(json.dumps(summary, indent=2))

