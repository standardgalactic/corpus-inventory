#!/usr/bin/env python3

import csv
import hashlib
import json
import re

from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "chronology/artifacts"

SOURCE = ARTIFACTS / "author-title-index.tsv"
OUTPUT = ARTIFACTS / "author-authority.json"

INCLUDED = {
    "Alyssa Pierce": "literary_pseudonym",
    "Toru-9": "literary_persona",
    "Archivist–Interpreter Toru-9 147th Syntactic Cohort of the Intervolsorial Pediments":
        "literary_persona",
    "Archivist–Interpreter Toru-9147th Syntactic Cohort of the Intervolsorial Pediments":
        "literary_persona",
    "Flyxion Independent Researcher":
        "personal_attribution",
    "Anonymous": "anonymous_attribution",
    "CLIO Research Programme": "project_attribution",
    "Independent Researcher": "unnamed_attribution",
    "the constellation": "alternative_attribution",
    "Thinking Like Rust": "textbook_attribution",
    "Audit note prepared for Flyxion":
        "associated_research_document",
}

EXTERNAL_PREFIXES = (
    "Julien Lesgourgues",
    "Ábel Ságodi",
    "Ábel. Ságodi",
    "Kévin Polisano",
    "Maxime Deloche",
    "CARRE Ludovic",
)


def normalize(value):
    return " ".join((value or "").split())


def classify(author):
    if re.match(r"^Flyxion", author, re.I):
        return (
            "include",
            "primary_attribution",
            "existing_population_rule",
        )

    if author in INCLUDED:
        return (
            "include",
            INCLUDED[author],
            "user_confirmed",
        )

    if author.startswith(EXTERNAL_PREFIXES):
        return (
            "exclude",
            "apparently_external",
            "provisional_external_classification",
        )

    return (
        "unresolved",
        "unresolved_attribution",
        "pending_review",
    )


entries = []
seen = set()
counts = Counter()

with SOURCE.open(encoding="utf-8") as handle:
    for row in csv.reader(
        handle, delimiter="\t",
        quoting=csv.QUOTE_NONE
    ):
        if len(row) != 2:
            raise ValueError(f"Unexpected TSV row: {row!r}")

        author, title = map(normalize, row)
        key = (author, title)

        if key in seen:
            continue

        seen.add(key)

        decision, attribution, basis = classify(author)

        entry = {
            "original_author": author,
            "title": title,
            "decision": decision,
            "attribution_type": attribution,
            "decision_basis": basis,
            "scope": "reviewed_author_title_pair",
            "corpus_identity": (
                "Flyxion"
                if decision == "include"
                else None
            ),
            "original_attribution_preserved": True,
        }

        entries.append(entry)
        counts[decision] += 1

registry = {
    "version": "author-authority-v1",
    "corpus_identity": "Flyxion",
    "source_index": str(SOURCE.relative_to(ROOT)),
    "source_index_sha256": hashlib.sha256(
        SOURCE.read_bytes()
    ).hexdigest(),
    "policy": {
        "default_decision": "unresolved",
        "preserve_original_attribution": True,
        "inclusion_implies_sole_authorship": False,
        "alternative_attributions_require_reviewed_pair":
            True,
        "external_classifications_are_provisional": True,
    },
    "counts": dict(counts),
    "entries": entries,
}

OUTPUT.write_text(
    json.dumps(
        registry,
        indent=2,
        ensure_ascii=False,
    ) + "\n",
    encoding="utf-8",
)

print(json.dumps(dict(counts), indent=2))
print("Registry:", OUTPUT)
