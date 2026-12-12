#!/usr/bin/env python3

import json
import re
import hashlib
import subprocess
import unicodedata

from collections import Counter
from functools import lru_cache
from pathlib import Path

from pylatexenc.latex2text import LatexNodes2Text

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "chronology/artifacts"

INPUT = ART / "opening-correspondence.jsonl"
OUTPUT = ART / "fulltext-correspondence.jsonl"
SUMMARY = ART / "fulltext-correspondence-summary.json"
REVIEW = ART / "fulltext-correspondence-review.tsv"
ERRORS = ART / "fulltext-correspondence-errors.jsonl"

VERSION = "fulltext-correspondence-v1"

converter = LatexNodes2Text(math_mode="verbatim")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tokenize(text):
    text = unicodedata.normalize(
        "NFKC", text or ""
    ).casefold()

    text = text.replace("\u00ad", "")

    text = re.sub(
        r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)",
        "",
        text,
    )

    return re.findall(r"\w+", text)


def shingles(words, k):
    return {
        tuple(words[i:i+k])
        for i in range(len(words) - k + 1)
    }


def ratio(numerator, denominator):
    return (
        numerator / denominator
        if denominator else None
    )


@lru_cache(maxsize=8)
def source_words(path, expected_hash):
    data = Path(path).read_bytes()

    if digest(data) != expected_hash:
        raise ValueError("Source hash mismatch")

    text = data.decode("utf-8", errors="replace")

    start = re.search(
        r"\\begin\s*\{document\}", text
    )

    end = re.search(
        r"\\end\s*\{document\}", text
    )

    if start and end and end.start() > start.end():
        text = text[start.end():end.start()]

    return tokenize(
        converter.latex_to_text(text)
    )


@lru_cache(maxsize=8)
def pdf_words(path, expected_hash):
    data = Path(path).read_bytes()

    if digest(data) != expected_hash:
        raise ValueError("PDF hash mismatch")

    result = subprocess.run(
        [
            "pdftotext",
            "-enc", "UTF-8",
            path, "-"
        ],
        capture_output=True,
        timeout=120,
        check=True,
    )

    return tokenize(
        result.stdout.decode(
            "utf-8", errors="replace"
        )
    )


def compare(source, pdf, k):
    s = shingles(source, k)
    p = shingles(pdf, k)

    shared = s.intersection(p)

    return {
        "source_shingles": len(s),
        "pdf_shingles": len(p),
        "shared_shingles": len(shared),
        "pdf_in_source": ratio(len(shared), len(p)),
        "source_in_pdf": ratio(len(shared), len(s)),
        "jaccard": ratio(len(shared), len(s | p)),
    }


def regional_coverage(source, pdf, k=5, regions=10):
    s = shingles(source, k)
    results = []

    for i in range(regions):
        start = len(pdf) * i // regions
        end = len(pdf) * (i + 1) // regions

        p = shingles(pdf[start:end], k)

        results.append(
            ratio(len(p.intersection(s)), len(p))
        )

    return results


def find_pdf(paths, expected_hash):
    for path in paths:
        p = Path(path)

        if p.is_file():
            if digest(p.read_bytes()) == expected_hash:
                return str(p)

    raise FileNotFoundError(
        "No PDF path with expected hash"
    )


counts = Counter()
review = []

rows = [
    json.loads(line)
    for line in INPUT.open(encoding="utf-8")
]

with OUTPUT.open("w", encoding="utf-8") as out, \
     ERRORS.open("w", encoding="utf-8") as errors:

    for index, row in enumerate(rows, 1):
        counts["relationships_examined"] += 1

        try:
            path = find_pdf(
                row["pdf_paths"],
                row["pdf_sha256"],
            )

            source = source_words(
                row["source_path"],
                row["source_sha256"],
            )

            pdf = pdf_words(
                path,
                row["pdf_sha256"],
            )

            metrics = {
                str(k): compare(source, pdf, k)
                for k in (5, 10, 20)
            }

            regions = regional_coverage(source, pdf)

            valid = [
                value for value in regions
                if value is not None
            ]

            regional_mean = (
                sum(valid) / len(valid)
                if valid else None
            )

            regional_minimum = (
                min(valid) if valid else None
            )

            c5 = metrics["5"]["pdf_in_source"]
            c10 = metrics["10"]["pdf_in_source"]

            # Provisional screening categories,
            # not calibrated proof thresholds.

            if c5 is None or c10 is None:
                status = "insufficient_text"

            elif (
                c5 >= 0.70
                and c10 >= 0.50
                and regional_minimum is not None
                and regional_minimum >= 0.30
            ):
                status = "strong_fulltext_agreement"

            elif c5 >= 0.30 and c10 >= 0.15:
                status = "partial_fulltext_agreement"

            else:
                status = "weak_fulltext_agreement"

            record = {
                "version": VERSION,
                "document_id": row["document_id"],
                "source_path": row["source_path"],
                "source_sha256": row["source_sha256"],
                "pdf_sha256": row["pdf_sha256"],
                "pdf_paths": row["pdf_paths"],
                "pdf_creation_date":
                    row["pdf_creation_date"],
                "source_word_count": len(source),
                "pdf_word_count": len(pdf),
                "metrics": metrics,
                "regional_5gram_coverage": regions,
                "regional_mean": regional_mean,
                "regional_minimum": regional_minimum,
                "opening_status": row["status"],
                "status": status,
                "source_hash_verified": True,
                "pdf_hash_verified": True,
                "exact_compilation_verified": False,
            }

            out.write(
                json.dumps(record, ensure_ascii=True)
                + "\n"
            )

            counts[status] += 1

            review.append((
                status,
                c5,
                c10,
                metrics["20"]["pdf_in_source"],
                metrics["5"]["source_in_pdf"],
                regional_minimum,
                len(source),
                len(pdf),
                path,
            ))

            print(
                f"[{index}/{len(rows)}] "
                f"{status}: {Path(path).name}",
                flush=True,
            )

        except Exception as exc:
            counts["errors"] += 1

            errors.write(json.dumps({
                "document_id": row["document_id"],
                "pdf_sha256": row["pdf_sha256"],
                "error_type": type(exc).__name__,
                "error": str(exc),
            }, ensure_ascii=True) + "\n")


def format_value(value):
    if value is None:
        return "NA"

    if isinstance(value, float):
        return f"{value:.4f}"

    return str(value)


with REVIEW.open("w", encoding="utf-8") as out:
    out.write(
        "status\tpdf_in_source_5\t"
        "pdf_in_source_10\tpdf_in_source_20\t"
        "source_in_pdf_5\tminimum_region\t"
        "source_words\tpdf_words\tpdf_path\n"
    )

    for row in sorted(
        review,
        key=lambda r: (
            r[0],
            r[1] if r[1] is not None else -1,
        ),
    ):
        out.write(
            "\t".join(
                format_value(v) for v in row
            ) + "\n"
        )


summary = {
    "version": VERSION,
    "input_sha256": digest(INPUT.read_bytes()),
    "counts": dict(counts),
}

SUMMARY.write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
