#!/usr/bin/env python3

import csv
import json
import hashlib
import re

from pathlib import Path
from collections import Counter, defaultdict

ART = Path("chronology/artifacts")
OUT = Path("chronology/derived")

VERSION = "unified-chronology-v1"

INPUTS = {
    "registry":
        ART / "authorial-document-registry-v3.jsonl",
    "provenance":
        ART / "manuscript-provenance-v3.jsonl",
    "manual_dates":
        ART / "manual-date-evidence.jsonl",
    "pdfs":
        OUT / "pdf-chronology-v1.jsonl",
}

def load(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def write(path, rows):
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(
                row, ensure_ascii=True
            ) + "\n")

def digest(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

data = {
    key: load(path)
    for key, path in INPUTS.items()
}

registry = {
    r["document_id"]: r
    for r in data["registry"]
}

provenance = {
    r["document_id"]: r
    for r in data["provenance"]
}

manual = {
    r["document_id"]: r
    for r in data["manual_dates"]
}

pdfs = {
    r["pdf_sha256"]: r
    for r in data["pdfs"]
}

assert len(registry) == 1632
assert len(provenance) == 1632
assert len(manual) == 124
assert len(pdfs) == 1588
assert set(registry) == set(provenance)
assert set(manual).issubset(registry)

linked_pdfs = defaultdict(list)

for pdf_hash, pdf in pdfs.items():
    for doc_id in pdf["candidate_document_ids"]:
        assert doc_id in registry

        linked_pdfs[doc_id].append({
            "pdf_sha256": pdf_hash,
            "title": pdf["title"],
            "creation_date":
                pdf.get("pdf_creation_date"),
            "relationship_status":
                "source_candidate",
            "exact_compilation_verified": False,
        })

def manual_status(obs):
    context = obs.get("context", "")
    raw = obs.get("raw_date_expression", "")
    role = obs.get("date_role", "")
    region = obs.get("evidence_region", "")

    if re.search(
        r"Sub signo Flyxionis",
        context, re.I
    ) and re.fullmatch(
        r"Anno\s+[MDCLXVI]+",
        raw, re.I
    ):
        return "explicit_authorial_date"

    if re.search(
        r"Anno Domini",
        context, re.I
    ):
        return "explicit_calendar_context"

    if role == "copyright_year_candidate":
        return "copyright_evidence_only"

    if role == "unqualified_year_candidate":
        return "ambiguous_year"

    if region.startswith("manual_titlepage"):
        return "titlepage_date_candidate"

    return "opening_date_candidate"

records = []
counts = Counter()

for doc_id, reg in registry.items():

    prov = provenance[doc_id]
    man = manual.get(doc_id, {})

    observations = []

    for obs in prov.get("date_observations", []):
        observations.append({
            "evidence_type":
                "source_date_declaration",
            "observation": obs,
        })

    for obs in man.get("date_observations", []):
        status = manual_status(obs)

        observations.append({
            "evidence_type":
                "manual_date_expression",
            "interpretation": status,
            "observation": obs,
        })

        counts["manual_" + status] += 1

    related = linked_pdfs.get(doc_id, [])

    records.append({
        "version": VERSION,
        "artifact_type": "latex_document",
        "artifact_id": "tex:" + doc_id,
        "document_id": doc_id,
        "title": reg.get("title") or "",
        "corpus_identity": "Flyxion",
        "file_sha256": reg.get("file_sha256"),
        "provisional_family_id":
            reg.get("provisional_family_id"),
        "paths": reg.get("paths", []),
        "attribution_type":
            reg.get("attribution_type"),
        "temporal_observations": observations,
        "related_pdf_candidates": related,
        "composition_date_verified": False,
    })

    counts["latex_documents"] += 1

    if related:
        counts["latex_with_pdf_candidates"] += 1
    else:
        counts["latex_without_pdf_candidates"] += 1

for pdf_hash, pdf in pdfs.items():

    observations = []

    for field, evidence_type in (
        (
            "pdf_creation_date",
            "pdf_metadata_creation"
        ),
        (
            "pdf_modification_date",
            "pdf_metadata_modification"
        ),
    ):
        if pdf.get(field):
            observations.append({
                "evidence_type": evidence_type,
                "timestamp": pdf[field],
                "composition_date_verified": False,
            })

    records.append({
        "version": VERSION,
        "artifact_type": "pdf",
        "artifact_id": "pdf:" + pdf_hash,
        "pdf_sha256": pdf_hash,
        "title": pdf["title"],
        "title_basis": pdf.get("title_basis"),
        "corpus_identity": "Flyxion",
        "paths": pdf.get("paths", []),
        "pages": pdf.get("pages"),
        "temporal_observations": observations,
        "candidate_document_ids":
            pdf["candidate_document_ids"],
        "source_availability":
            pdf["source_availability"],
        "composition_date_verified": False,
    })

    counts["pdf_artifacts"] += 1

assert len(records) == 3220
assert len({
    r["artifact_id"] for r in records
}) == 3220

output = OUT / "unified-chronology-v1.jsonl"

write(output, records)

summary = {
    "version": VERSION,
    "artifact_records": len(records),
    "counts": dict(counts),
    "input_sha256": {
        key: digest(path)
        for key, path in INPUTS.items()
    },
    "output_sha256": digest(output),
    "unique_bibliographic_works":
        "not_yet_determined",
    "composition_dates_verified": False,
}

(OUT / "unified-chronology-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n",
    encoding="utf-8"
)

print(json.dumps(summary, indent=2))

