#!/usr/bin/env python3

import json
import os
import re
import unicodedata

from collections import Counter, defaultdict
from pathlib import Path

HOME = Path.home()
ROOT = Path(__file__).resolve().parents[1]

SOURCE = (
    ROOT / "chronology/artifacts/"
    "manuscript-provenance-v2.jsonl"
)

OUTPUT = (
    ROOT / "chronology/relationships/"
    "local-pdf-candidates-v2.jsonl"
)

EXPANDED = (
    ROOT / "chronology/artifacts/"
    "manuscript-provenance-v2-expanded.jsonl"
)

SUMMARY = (
    ROOT / "chronology/artifacts/"
    "local-pdf-discovery-v2-summary.json"
)

EXCLUDED = {
    ".git",
    ".cache",
    ".venv",
    ".local",
    "node_modules",
    "__pycache__",
    "snap",
    ".rustup",
    ".cargo",
}

GENERIC = {
    "main",
    "paper",
    "document",
    "article",
    "book",
    "essay",
    "draft",
    "output",
    "report",
    "manuscript",
    "thesis",
    "index",
}


def normalize(value):
    value = unicodedata.normalize(
        "NFKC", value
    ).casefold()

    return "".join(
        char for char in value
        if char.isalnum()
    )


def informative(value):
    return (
        len(value) >= 8
        and value not in GENERIC
        and not re.fullmatch(
            r"[0-9a-f]{40}|[0-9a-f]{64}",
            value,
        )
    )


pdf_index = defaultdict(set)
counts = Counter()

for directory, dirs, files in os.walk(
    HOME, followlinks=False
):
    dirs[:] = [
        name for name in dirs
        if name not in EXCLUDED
    ]

    for name in files:
        path = Path(directory) / name

        if path.suffix.casefold() != ".pdf":
            continue

        counts["local_pdf_paths"] += 1

        key = normalize(path.stem)

        if informative(key):
            pdf_index[key].add(str(path))


documents = [
    json.loads(line)
    for line in SOURCE.read_text().splitlines()
    if line.strip()
]

all_candidates = set()
new_candidates = set()

with OUTPUT.open("w", encoding="utf-8") as relations, \
     EXPANDED.open("w", encoding="utf-8") as expanded:

    for doc in documents:
        counts["documents"] += 1

        existing = set(
            doc["candidate_pdf_paths"]
        )

        matches = defaultdict(set)

        for occurrence in doc["source_occurrences"]:
            source = Path(occurrence["path"])
            key = normalize(source.stem)

            if not informative(key):
                continue

            for pdf in pdf_index.get(key, set()):
                matches[pdf].add(
                    "normalized_source_basename"
                )

        title_key = normalize(
            doc.get("title") or ""
        )

        if informative(title_key):
            for pdf in pdf_index.get(
                title_key, set()
            ):
                matches[pdf].add(
                    "normalized_document_title"
                )

        additional = set(matches) - existing
        combined = existing | set(matches)

        if existing:
            counts["previously_matched_documents"] += 1

        if combined:
            counts["matched_documents"] += 1

        if additional:
            counts["documents_with_additional_candidates"] += 1

        if additional and not existing:
            counts["newly_matched_documents"] += 1

        for pdf in sorted(additional):
            relation = {
                "document_id": doc["document_id"],
                "title": doc["title"],
                "pdf_path": pdf,
                "matching_methods": sorted(
                    matches[pdf]
                ),
                "relationship":
                    "candidate_correspondence",
                "content_correspondence_verified":
                    False,
                "exact_version_verified":
                    False,
            }

            relations.write(
                json.dumps(
                    relation,
                    ensure_ascii=True,
                ) + "\n"
            )

            counts["additional_relationships"] += 1
            new_candidates.add(pdf)

        record = {
            **doc,
            "original_candidate_pdf_paths":
                sorted(existing),
            "additional_candidate_pdf_paths":
                sorted(additional),
            "candidate_pdf_paths":
                sorted(combined),
        }

        expanded.write(
            json.dumps(
                record,
                ensure_ascii=True,
            ) + "\n"
        )

        all_candidates.update(combined)

summary = {
    "version": "local-pdf-discovery-v2",
    "counts": dict(counts),
    "distinct_normalized_pdf_names":
        len(pdf_index),
    "distinct_additional_candidate_paths":
        len(new_candidates),
    "distinct_total_candidate_paths":
        len(all_candidates),
}

SUMMARY.write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
