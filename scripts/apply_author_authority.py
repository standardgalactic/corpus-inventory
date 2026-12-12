#!/usr/bin/env python3

import json
import re

from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "chronology/artifacts"

SOURCE = (
    Path.home()
    / "corpus-engine/experiments"
    / "representational-sufficiency"
    / "inventory-v4/documents.jsonl"
)

registry = json.loads(
    (ARTIFACTS / "author-authority.json").read_text()
)

OUTPUT = ARTIFACTS / "authorial-document-registry.jsonl"
PENDING = ARTIFACTS / "unresolved-authorial-documents.jsonl"
SUMMARY = ARTIFACTS / "authorial-population-summary.json"


def normalize(value):
    return " ".join((value or "").split())


authority = {
    (
        normalize(entry["original_author"]),
        normalize(entry["title"]),
    ): entry
    for entry in registry["entries"]
}

counts = Counter()
additional = Counter()
unresolved = Counter()

with SOURCE.open(encoding="utf-8") as source, \
     OUTPUT.open("w", encoding="utf-8") as output, \
     PENDING.open("w", encoding="utf-8") as pending:

    for line in source:
        doc = json.loads(line)

        author = normalize(doc.get("author"))
        title = normalize(doc.get("title"))

        counts["input_documents"] += 1

        entry = authority.get((author, title))

        primary = bool(
            re.match(r"^Flyxion", author, re.I)
        )

        if primary:
            decision = "include"
            attribution = "primary_attribution"
            basis = "existing_population_rule"

        elif entry:
            decision = entry["decision"]
            attribution = entry["attribution_type"]
            basis = entry["decision_basis"]

        else:
            decision = "unresolved"
            attribution = (
                "missing_attribution"
                if not author
                else "unreviewed_attribution"
            )
            basis = "no_authority_record"

        record = {
            "document_id": doc["id"],
            "file_sha256": doc["file_sha256"],
            "provisional_family_id":
                doc.get("provisional_family_id"),
            "title": doc.get("title"),
            "original_author": doc.get("author"),
            "extracted_date": doc.get("date"),
            "paths": doc.get("paths", []),
            "source_provenance":
                doc.get("source_provenance", []),
            "decision": decision,
            "attribution_type": attribution,
            "decision_basis": basis,
            "authority_version": registry["version"],
            "corpus_identity": (
                "Flyxion"
                if decision == "include"
                else None
            ),
        }

        counts[decision] += 1

        if decision == "include":
            output.write(
                json.dumps(
                    record, ensure_ascii=True
                ) + "\n"
            )

            if primary:
                counts["primary_documents"] += 1
            else:
                counts["additional_documents"] += 1
                additional[author] += 1

        elif decision == "unresolved":
            pending.write(
                json.dumps(
                    record, ensure_ascii=True
                ) + "\n"
            )

            unresolved[author or "[Missing author]"] += 1

summary = {
    "counts": dict(counts),
    "additional_documents_by_attribution":
        dict(additional.most_common()),
    "unresolved_documents_by_attribution":
        dict(unresolved.most_common()),
}

SUMMARY.write_text(
    json.dumps(
        summary, indent=2, ensure_ascii=False
    ) + "\n",
    encoding="utf-8",
)

print(json.dumps(
    summary, indent=2, ensure_ascii=False
))
