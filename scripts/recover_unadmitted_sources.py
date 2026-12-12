#!/usr/bin/env python3

import json
import re
import unicodedata

from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "chronology/artifacts"

SOURCE = (
    Path.home()
    / "corpus-engine/experiments"
    / "representational-sufficiency"
    / "inventory-v4/documents.jsonl"
)

PDF = ART / "unmatched-authorial-pdfs.jsonl"
ADMITTED = ART / "authorial-document-registry.jsonl"

OUTPUT = ART / "unadmitted-source-candidates.jsonl"
REVIEW = ART / "unadmitted-source-review.tsv"
SUMMARY = ART / "unadmitted-source-summary.json"


def load(path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def normalize(text):
    text = unicodedata.normalize(
        "NFKC", text or ""
    ).casefold()

    return "".join(
        c for c in text if c.isalnum()
    )


generic = {
    "main", "essay", "paper", "article",
    "document", "draft", "book", "report",
    "output", "manuscript", "notes", "index",
    "thesis", "untitled", "template", "test",
    "appendix", "chapter", "presentation",
}


def stem(path):
    value = normalize(Path(path).stem)

    if len(value) < 5 or value in generic:
        return None

    if re.fullmatch(
        r"(draft|chapter|essay|paper|main|document)\d+",
        value
    ):
        return None

    if re.fullmatch(r"[0-9a-f]{12,}", value):
        return None

    return value


# Normalize the former personal attribution
# without storing it literally.

legacy = re.compile(
    r"\b" + "Nate" + r"\s+" + "Guimond" + r"\b",
    re.IGNORECASE,
)


def redact(text):
    return legacy.sub("Flyxion", text or "")


admitted = {
    row["document_id"]
    for row in load(ADMITTED)
}

documents = {
    row["id"]: row
    for row in load(SOURCE)
    if row["id"] not in admitted
}

by_title = defaultdict(set)
by_stem = defaultdict(set)

for doc_id, doc in documents.items():
    title = normalize(doc.get("title"))

    if len(title) >= 5:
        by_title[title].add(doc_id)

    for path in doc.get("paths", []):
        value = stem(path)

        if value:
            by_stem[value].add(doc_id)


counts = Counter()
recovered = set()
review = []

with OUTPUT.open("w", encoding="utf-8") as out:
    for pdf in load(PDF):
        counts["pdfs_examined"] += 1

        candidates = defaultdict(set)

        title = normalize(pdf.get("title"))
        page = normalize(pdf.get("first_page_text"))

        for doc_id in by_title.get(title, ()):
            candidates[doc_id].add(
                "exact_metadata_title"
            )

        for title, ids in by_title.items():
            if len(title) >= 20 and title in page:
                for doc_id in ids:
                    candidates[doc_id].add(
                        "title_on_first_page"
                    )

        for path in pdf["paths"]:
            value = stem(path)

            if not value:
                continue

            for doc_id in by_stem.get(value, ()):
                candidates[doc_id].add(
                    "matching_filename"
                )

            for doc_id in by_title.get(value, ()):
                candidates[doc_id].add(
                    "filename_matches_title"
                )

        if candidates:
            counts["pdfs_with_candidates"] += 1
        else:
            counts["pdfs_still_unmatched"] += 1

        for doc_id, evidence in sorted(
            candidates.items()
        ):
            doc = documents[doc_id]
            recovered.add(doc_id)

            counts["candidate_relationships"] += 1

            record = {
                "pdf_sha256": pdf["pdf_sha256"],
                "pdf_paths": pdf["paths"],
                "pdf_creation_date":
                    pdf.get("creation_date"),
                "document_id": doc_id,
                "source_title":
                    redact(doc.get("title")),
                "source_author":
                    redact(doc.get("author")),
                "source_paths":
                    doc.get("paths", []),
                "evidence": sorted(evidence),
                "admission_status": "pending_review",
                "correspondence_verified": False,
            }

            out.write(
                json.dumps(record, ensure_ascii=True)
                + "\n"
            )

            review.append([
                record["pdf_creation_date"] or "",
                record["source_author"],
                record["source_title"],
                ", ".join(record["evidence"]),
                record["pdf_paths"][0],
                record["source_paths"][0]
                    if record["source_paths"] else "",
            ])


with REVIEW.open("w", encoding="utf-8") as out:
    for row in sorted(review):
        out.write(
            "\t".join(
                str(value)
                .replace("\t", " ")
                .replace("\n", " ")
                for value in row
            ) + "\n"
        )


summary = {
    "unadmitted_source_population": len(documents),
    "distinct_candidate_sources": len(recovered),
    "counts": dict(counts),
}

SUMMARY.write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
