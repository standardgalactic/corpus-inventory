#!/usr/bin/env python3

import json
from pathlib import Path
from collections import Counter

ART = Path("chronology/artifacts")
OUT = Path("chronology/derived")

DID = "442eeca88ad66c911534727ced0528b6554406e3453ad56ee24088634afce935"
AID = "tex:" + DID

decision = {
    "document_id": DID,
    "title": "All line attractors are unstable, but some are more unstable than others",
    "decision": "exclude",
    "attribution_type": "external_author",
    "attributed_author": "Ábel Ságodi",
    "decision_basis": "historical_commented_author_declaration",
    "previous_decision": "include",
    "repository": "standardgalactic/topological_diversity",
    "preserve_artifact": True,
}

def load(path):
    return [
        json.loads(line)
        for line in path.read_text().splitlines()
        if line.strip()
    ]

def save(path, records):
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(
                record, ensure_ascii=False
            ) + "\n")

targets = [
    (
        ART / "authorial-document-registry-v3.jsonl",
        ART / "authorial-document-registry-v4.jsonl",
        "document_id", DID,
    ),
    (
        ART / "manuscript-provenance-v3.jsonl",
        ART / "manuscript-provenance-v4.jsonl",
        "document_id", DID,
    ),
    (
        OUT / "unified-chronology-v4.jsonl",
        OUT / "unified-chronology-v5.jsonl",
        "artifact_id", AID,
    ),
    (
        OUT / "git-temporal-evidence-v1.jsonl",
        OUT / "git-temporal-evidence-v2.jsonl",
        "artifact_id", AID,
    ),
]

# Validate all inputs before writing anything.

prepared = []

for source, destination, key, value in targets:
    records = load(source)
    removed = [r for r in records if r.get(key) == value]
    retained = [r for r in records if r.get(key) != value]

    assert len(removed) == 1, (
        source, "Expected exactly one matching record",
        len(removed)
    )

    prepared.append((
        source, destination, retained, removed
    ))

# Persist the authority correction.

ledger = ART / "authorial-exclusions.jsonl"

decisions = load(ledger) if ledger.exists() else []
decisions = [
    r for r in decisions
    if r.get("document_id") != DID
]
decisions.append(decision)

save(ledger, decisions)

# Produce corrected catalogues.

for source, destination, retained, removed in prepared:
    save(destination, retained)

    print(
        f"{destination}: "
        f"{len(retained) + len(removed)}"
        f" -> {len(retained)} records"
    )

print("\nAuthority correction recorded in:", ledger)
print("Original evidence preserved.")
