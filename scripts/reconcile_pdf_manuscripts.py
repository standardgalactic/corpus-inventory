#!/usr/bin/env python3

import json
import re
import hashlib
import unicodedata

from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "chronology/artifacts"
REL = ROOT / "chronology/relationships"

REL.mkdir(parents=True, exist_ok=True)

TEX = ART / "manuscript-provenance-v2.jsonl"
PDF = ART / "local-pdf-evidence.jsonl"

OUTPUT = REL / "pdf-manuscript-candidates.jsonl"
UNMATCHED = ART / "unmatched-authorial-pdfs.jsonl"
SUMMARY = ART / "pdf-manuscript-reconciliation-summary.json"
MONTHLY = ART / "monthly-pdf-correspondence.tsv"

VERSION = "pdf-manuscript-reconciliation-v1"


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


def usable_stem(path):
    stem = normalize(Path(path).stem)

    if len(stem) < 5 or stem in generic:
        return None

    if re.fullmatch(
        r"(draft|chapter|essay|paper|main|document)\d+",
        stem
    ):
        return None

    if re.fullmatch(r"[0-9a-f]{12,}", stem):
        return None

    return stem


documents = load(TEX)
pdfs = load(PDF)

by_id = {
    doc["document_id"]: doc
    for doc in documents
}

assert len(by_id) == len(documents)

by_title = defaultdict(set)
by_stem = defaultdict(set)

for doc in documents:
    doc_id = doc["document_id"]
    title = normalize(doc.get("title"))

    if len(title) >= 5:
        by_title[title].add(doc_id)

    for occurrence in doc["source_occurrences"]:
        for key in ("path", "recorded_path"):
            path = occurrence.get(key)

            if path:
                stem = usable_stem(path)

                if stem:
                    by_stem[stem].add(doc_id)


counts = Counter()
monthly = defaultdict(Counter)
matched_documents = set()
title_matched_documents = set()

title_methods = {
    "exact_normalized_metadata_title",
    "manuscript_title_on_first_page",
}


with OUTPUT.open("w", encoding="utf-8") as out, \
     UNMATCHED.open("w", encoding="utf-8") as missing:

    for pdf in pdfs:
        counts["pdfs_examined"] += 1

        digest = pdf["pdf_sha256"]

        author = (pdf.get("author") or "").casefold()
        page = pdf.get("first_page_text") or ""

        name_match = (
            "flyxion" in author
            or "flyxion" in page.casefold()
        )

        month = (
            pdf.get("creation_date") or "undated"
        )[:7]

        adjacent = set(
            pdf.get("candidate_document_ids", [])
        ).intersection(by_id)

        candidates = defaultdict(set)

        for doc_id in adjacent:
            candidates[doc_id].add("adjacent_source")

        title = normalize(pdf.get("title"))

        if len(title) >= 5:
            for doc_id in by_title.get(title, ()):
                candidates[doc_id].add(
                    "exact_normalized_metadata_title"
                )

        normalized_page = normalize(page)

        for manuscript_title, ids in by_title.items():
            if (
                len(manuscript_title) >= 20
                and manuscript_title in normalized_page
            ):
                for doc_id in ids:
                    candidates[doc_id].add(
                        "manuscript_title_on_first_page"
                    )

        for path in pdf["paths"]:
            stem = usable_stem(path)

            if not stem:
                continue

            for doc_id in by_stem.get(stem, ()):
                candidates[doc_id].add(
                    "matching_source_filename"
                )

            for doc_id in by_title.get(stem, ()):
                candidates[doc_id].add(
                    "filename_matches_manuscript_title"
                )

        title_candidates = {
            doc_id
            for doc_id, evidence in candidates.items()
            if evidence.intersection(title_methods)
        }

        if name_match:
            counts["authorial_name_candidates"] += 1
            monthly[month]["total"] += 1

            if adjacent:
                monthly[month]["adjacent"] += 1

            if candidates:
                monthly[month]["reconciled"] += 1

            if title_candidates:
                monthly[month]["title_supported"] += 1

            if candidates and not adjacent:
                counts["newly_matched_authorial_pdfs"] += 1

        if not candidates:
            counts["pdfs_without_candidates"] += 1

            if name_match:
                counts["unmatched_authorial_candidates"] += 1

                missing.write(
                    json.dumps(pdf, ensure_ascii=True)
                    + "\n"
                )

            continue

        counts["pdfs_with_candidates"] += 1

        if name_match:
            counts["matched_authorial_candidates"] += 1

        if title_candidates:
            counts["pdfs_with_title_candidates"] += 1

        if len(candidates) == 1:
            counts["pdfs_with_unique_candidate"] += 1
        else:
            counts["pdfs_with_multiple_candidates"] += 1

        for doc_id, evidence in sorted(candidates.items()):
            matched_documents.add(doc_id)

            title_supported = bool(
                evidence.intersection(title_methods)
            )

            if title_supported:
                title_matched_documents.add(doc_id)

            counts["candidate_relationships"] += 1

            for method in evidence:
                counts[f"evidence:{method}"] += 1

            record = {
                "relationship_version": VERSION,
                "pdf_sha256": digest,
                "document_id": doc_id,
                "manuscript_title":
                    by_id[doc_id].get("title"),
                "pdf_metadata_title": pdf.get("title"),
                "pdf_creation_date":
                    pdf.get("creation_date"),
                "pdf_paths": pdf["paths"],
                "evidence": sorted(evidence),
                "evidence_count": len(evidence),
                "title_supported": title_supported,
                "authorial_name_match": name_match,
                "correspondence_verified": False,
                "exact_compilation_verified": False,
            }

            out.write(
                json.dumps(record, ensure_ascii=True)
                + "\n"
            )


summary = {
    "version": VERSION,
    "manuscript_inventory_sha256":
        hashlib.sha256(TEX.read_bytes()).hexdigest(),
    "pdf_inventory_sha256":
        hashlib.sha256(PDF.read_bytes()).hexdigest(),
    "manuscript_population": len(documents),
    "pdf_population": len(pdfs),
    "manuscripts_with_pdf_candidates":
        len(matched_documents),
    "manuscripts_with_title_supported_candidates":
        len(title_matched_documents),
    "manuscripts_without_pdf_candidates":
        len(documents) - len(matched_documents),
    "counts": dict(counts),
}

SUMMARY.write_text(
    json.dumps(summary, indent=2) + "\n"
)

with MONTHLY.open("w", encoding="utf-8") as out:
    out.write(
        "month\ttotal\tadjacent\treconciled"
        "\ttitle_supported\tunmatched\n"
    )

    for month, c in sorted(monthly.items()):
        out.write(
            f"{month}\t{c['total']}\t"
            f"{c['adjacent']}\t"
            f"{c['reconciled']}\t"
            f"{c['title_supported']}\t"
            f"{c['total'] - c['reconciled']}\n"
        )

print(json.dumps(summary, indent=2))
