#!/usr/bin/env python3

import json
import re
import hashlib

from collections import defaultdict, Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "chronology/artifacts"
CORPUS = Path.home() / "flyxion-corpus"

CANDIDATES = ART / "unadmitted-source-candidates.jsonl"
PDFS = ART / "local-pdf-evidence.jsonl"

OUTPUT = ART / "manual-titlepage-evidence.jsonl"
REVIEW = ART / "manual-titlepage-review.txt"
SUMMARY = ART / "manual-titlepage-summary.json"

legacy = re.compile(
    r"\b" + "Nate" + r"\s+" + "Guimond" + r"\b",
    re.IGNORECASE,
)

def normalize_attribution(text):
    return legacy.sub("Flyxion", text or "")

def load(path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]

pdfs = {
    r["pdf_sha256"]: r
    for r in load(PDFS)
}

groups = defaultdict(list)

for row in load(CANDIDATES):
    groups[row["document_id"]].append(row)

counts = Counter()

with OUTPUT.open("w", encoding="utf-8") as out, \
     REVIEW.open("w", encoding="utf-8") as review:

    for doc_id, rows in sorted(
        groups.items(),
        key=lambda item: min(
            r.get("pdf_creation_date") or "undated"
            for r in item[1]
        )
    ):
        paths = [
            CORPUS / p
            for p in rows[0]["source_paths"]
        ]

        path = next(
            (p for p in paths if p.is_file()),
            None
        )

        if path is None:
            counts["unavailable"] += 1
            continue

        data = path.read_bytes()
        text = data.decode("utf-8", errors="replace")

        # Ignore ordinary TeX comments while searching
        # for bibliographic material.
        clean = re.sub(
            r"(?<!\\)%[^\n]*", "", text
        )

        titlepages = re.findall(
            r"\\begin\s*\{titlepage\}"
            r"(.*?)"
            r"\\end\s*\{titlepage\}",
            clean,
            flags=re.S,
        )

        start = re.search(
            r"\\begin\s*\{document\}", clean
        )

        opening = (
            clean[start.end():start.end()+5000]
            if start else clean[:5000]
        )

        author_contexts = []

        for match in re.finditer(
            r"\bFlyxion\b", clean, re.I
        ):
            left = max(0, match.start() - 150)
            right = min(len(clean), match.end() + 150)

            author_contexts.append(clean[left:right])

            if len(author_contexts) >= 5:
                break

        related = []

        for row in rows:
            pdf = pdfs[row["pdf_sha256"]]

            related.append({
                "pdf_sha256": row["pdf_sha256"],
                "creation_date":
                    pdf.get("creation_date"),
                "metadata_title":
                    normalize_attribution(
                        pdf.get("title")
                    ),
                "metadata_author":
                    normalize_attribution(
                        pdf.get("author")
                    ),
                "paths": pdf["paths"],
                "first_page_text":
                    normalize_attribution(
                        pdf.get("first_page_text")
                    ),
                "relationship_evidence":
                    row["evidence"],
            })

        record = {
            "version": "manual-titlepage-evidence-v1",
            "document_id": doc_id,
            "source_path": str(path),
            "observed_source_sha256":
                hashlib.sha256(data).hexdigest(),
            "manual_titlepages": [
                normalize_attribution(t)
                for t in titlepages
            ],
            "opening_document_text":
                normalize_attribution(opening),
            "author_contexts": [
                normalize_attribution(t)
                for t in author_contexts
            ],
            "pdf_candidates": related,
            "admission_status": "pending_review",
            "correspondence_verified": False,
            "attribution_normalized": True,
        }

        out.write(
            json.dumps(record, ensure_ascii=True)
            + "\n"
        )

        counts["sources_examined"] += 1

        if titlepages:
            counts["manual_titlepage_recovered"] += 1

        if author_contexts:
            counts["author_context_recovered"] += 1

        review.write("\n" + "=" * 72 + "\n")
        review.write(f"DOCUMENT: {doc_id}\n")
        review.write(f"SOURCE: {path}\n")

        review.write("\nSOURCE TITLE MATERIAL\n\n")

        material = (
            "\n\n".join(record["manual_titlepages"])
            if titlepages
            else record["opening_document_text"]
        )

        review.write(material[:4000] + "\n")

        review.write("\nAUTHORIAL CONTEXT\n\n")

        for context in record["author_contexts"][:2]:
            review.write(context + "\n\n")

        for pdf in related:
            review.write("\nPDF CANDIDATE\n")
            review.write(
                f"Date: {pdf['creation_date']}\n"
            )
            review.write(
                f"Path: {pdf['paths'][0]}\n"
            )
            review.write(
                pdf["first_page_text"][:3000] + "\n"
            )

SUMMARY.write_text(
    json.dumps(dict(counts), indent=2) + "\n"
)

print(json.dumps(dict(counts), indent=2))
