#!/usr/bin/env python3

import json
import hashlib

from pathlib import Path
from collections import defaultdict

HOME = Path.home()
ART = Path("chronology/artifacts")

DOCS = (
    HOME / "corpus-engine/experiments"
    / "representational-sufficiency"
    / "inventory-v4/documents.jsonl"
)

def load(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def write(path, records):
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(
                record, ensure_ascii=True
            ) + "\n")

def digest(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

original_path = ART / "authorial-document-registry.jsonl"
candidate_path = ART / "unadmitted-source-candidates.jsonl"

original = load(original_path)
candidates = load(candidate_path)

documents = {
    d["id"]: d for d in load(DOCS)
}

existing = {
    r["document_id"] for r in original
}

grouped = defaultdict(list)

for candidate in candidates:
    grouped[candidate["document_id"]].append(candidate)

assert len(original) == 1508
assert len(existing) == 1508
assert len(grouped) == 124
assert not existing.intersection(grouped)
assert set(grouped).issubset(documents)

supplementary = []

for doc_id, relationships in sorted(grouped.items()):

    doc = documents[doc_id]

    record = {
        "document_id": doc_id,
        "file_sha256": doc.get("file_sha256"),
        "provisional_family_id":
            doc.get("provisional_family_id"),
        "title": doc.get("title") or "",
        "original_author": doc.get("author") or "",
        "extracted_date": doc.get("date"),
        "paths": doc.get("paths", []),
        "source_provenance":
            doc.get("source_provenance", []),
        "decision": "include",
        "attribution_type":
            "author_confirmed_recovered_manuscript",
        "decision_basis":
            "explicit_authorial_attestation",
        "authority_version":
            "supplementary-authority-v1",
        "corpus_identity": "Flyxion",
        "candidate_pdf_sha256": sorted({
            r["pdf_sha256"]
            for r in relationships
        }),
        "correspondence_verified": False,
        "exact_compilation_verified": False,
    }

    supplementary.append(record)

combined = original + supplementary

assert len(combined) == 1632
assert len({
    r["document_id"] for r in combined
}) == 1632

# Maintain the established public attribution policy.
import re

legacy = re.compile(
    r"\b" + "Nate" + r"\s+" + "Guimond" + r"\b",
    re.IGNORECASE
)

for record in supplementary:
    for field in ("title", "original_author"):
        record[field] = legacy.sub(
            "Flyxion", record[field]
        )

write(
    ART / "supplementary-authorial-registry.jsonl",
    supplementary
)

write(
    ART / "authorial-document-registry-v3.jsonl",
    combined
)

summary = {
    "version": "authorial-registry-v3",
    "previously_admitted": len(original),
    "supplementary_admitted": len(supplementary),
    "combined_population": len(combined),
    "supplementary_pdf_candidates": len({
        r["pdf_sha256"] for r in candidates
    }),
    "previous_registry_sha256":
        digest(original_path),
    "candidate_inventory_sha256":
        digest(candidate_path),
    "source_inventory_sha256":
        digest(DOCS),
    "admission_basis":
        "explicit_authorial_attestation",
}

(ART / "authorial-registry-v3-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n",
    encoding="utf-8"
)

print(json.dumps(summary, indent=2))

