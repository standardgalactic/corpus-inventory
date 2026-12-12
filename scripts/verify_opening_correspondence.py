#!/usr/bin/env python3

import json
import re
import unicodedata

from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from pylatexenc.latex2text import LatexNodes2Text

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "chronology/artifacts"

SOURCE = ART / "manual-titlepage-evidence.jsonl"
OUTPUT = ART / "opening-correspondence.jsonl"
SUMMARY = ART / "opening-correspondence-summary.json"
REVIEW = ART / "opening-correspondence-review.tsv"

converter = LatexNodes2Text(math_mode="verbatim")


def tokenize(text):
    text = unicodedata.normalize(
        "NFKC", text or ""
    ).casefold()

    # Rejoin words broken across PDF lines.
    text = re.sub(
        r"(?<=\w)-\s*\n\s*(?=\w)",
        "",
        text,
    )

    return re.findall(r"\w+", text)


def authorial_mention(text):
    return bool(re.search(
        r"\bflyxion(?:is)?\b",
        text,
        re.I,
    ))


counts = Counter()
strong_sources = set()
strong_pdfs = set()
review = []

with SOURCE.open(encoding="utf-8") as inp, \
     OUTPUT.open("w", encoding="utf-8") as out:

    for line in inp:
        source = json.loads(line)

        opening = source["opening_document_text"]

        titlepages = "\n".join(
            source["manual_titlepages"]
        )

        source_text = converter.latex_to_text(
            titlepages + "\n" + opening
        )

        source_words = tokenize(source_text)

        for pdf in source["pdf_candidates"]:
            pdf_text = pdf["first_page_text"]
            pdf_words = tokenize(pdf_text)

            matcher = SequenceMatcher(
                None,
                source_words,
                pdf_words,
                autojunk=False,
            )

            blocks = matcher.get_matching_blocks()
            longest = max(
                blocks,
                key=lambda block: block.size
            )

            matched_words = sum(
                block.size
                for block in blocks
                if block.size >= 5
            )

            coverage = (
                matched_words / len(pdf_words)
                if pdf_words else 0.0
            )

            source_author = authorial_mention(
                source_text
            )

            pdf_author = authorial_mention(
                pdf_text + "\n" + pdf["metadata_author"]
            )

            if longest.size >= 40:
                status = "strong_opening_agreement"
            elif longest.size >= 15:
                status = "moderate_opening_agreement"
            else:
                status = "insufficient_opening_agreement"

            counts["relationships_examined"] += 1
            counts[status] += 1

            if status == "strong_opening_agreement":
                strong_sources.add(source["document_id"])
                strong_pdfs.add(pdf["pdf_sha256"])

            record = {
                "version": "opening-correspondence-v1",
                "document_id": source["document_id"],
                "source_path": source["source_path"],
                "source_sha256":
                    source["observed_source_sha256"],
                "pdf_sha256": pdf["pdf_sha256"],
                "pdf_paths": pdf["paths"],
                "pdf_creation_date": pdf["creation_date"],
                "longest_shared_word_sequence":
                    longest.size,
                "matched_words": matched_words,
                "pdf_opening_word_count": len(pdf_words),
                "pdf_opening_coverage": coverage,
                "source_authorial_mention": source_author,
                "pdf_authorial_mention": pdf_author,
                "shared_passage": " ".join(
                    source_words[
                        longest.a:
                        longest.a + longest.size
                    ]
                ),
                "status": status,
                "exact_compilation_verified": False,
                "admission_status": "pending_review",
            }

            out.write(
                json.dumps(record, ensure_ascii=True)
                + "\n"
            )

            review.append((
                status,
                longest.size,
                round(coverage, 3),
                source_author,
                pdf_author,
                pdf["paths"][0],
            ))

with REVIEW.open("w", encoding="utf-8") as out:
    out.write(
        "status\tlongest_match\tcoverage\t"
        "source_author\tpdf_author\tpdf_path\n"
    )

    for row in sorted(review):
        out.write(
            "\t".join(map(str, row)) + "\n"
        )

summary = {
    "counts": dict(counts),
    "distinct_strong_source_candidates":
        len(strong_sources),
    "distinct_strong_pdf_candidates":
        len(strong_pdfs),
}

SUMMARY.write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
