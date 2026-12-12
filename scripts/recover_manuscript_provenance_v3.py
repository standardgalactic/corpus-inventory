#!/usr/bin/env python3

import calendar
import hashlib
import json
import re

from collections import Counter
from datetime import date
from pathlib import Path

HOME = Path.home()
ROOT = Path(__file__).resolve().parents[1]
CORPUS = HOME / "flyxion-corpus"

SOURCE = (
    HOME / "corpus-engine/experiments/"
    "representational-sufficiency/inventory-v4/"
    "documents.jsonl"
)

OUTPUT = ROOT / "chronology/artifacts/manuscript-provenance-v3.jsonl"
SUMMARY = ROOT / "chronology/artifacts/manuscript-provenance-v3-summary.json"

VERSION = "manuscript-provenance-v3"

MONTHS = {
    name.lower(): number
    for number, name in enumerate(calendar.month_name)
    if name
}

MONTH_PATTERN = "|".join(MONTHS)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def mask_comments(text):
    # Preserve character positions and line boundaries.
    return re.sub(
        r"(?<!\\)%[^\n]*",
        lambda m: " " * len(m.group()),
        text,
    )


def date_arguments(text):
    masked = mask_comments(text)

    # Restrict the search to the document preamble.
    boundary = re.search(
        r"\\begin\s*\{document\}", masked
    )

    if boundary:
        masked = masked[:boundary.start()]

    results = []

    for match in re.finditer(
        r"\\date\s*\{", masked
    ):
        start = match.end()
        depth = 1
        i = start

        while i < len(masked):
            char = masked[i]

            if char == "\\":
                i += 2
                continue

            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1

                if depth == 0:
                    results.append(
                        text[start:i]
                    )
                    break

            i += 1

    return results


def normalize_date(expressions):
    result = {
        "date_expression_type": None,
        "date_precision": None,
        "calendar_start": None,
        "calendar_end": None,
    }

    if not expressions:
        result["date_expression_type"] = "missing"
        return result

    if len(expressions) > 1:
        result["date_expression_type"] = (
            "multiple_declarations"
        )
        return result

    raw = expressions[0].strip()

    if not raw:
        result["date_expression_type"] = "suppressed"
        return result

    if re.search(
        r"\\(?:today|year|month|day)\b", raw
    ):
        result["date_expression_type"] = "dynamic"
        return result

    text = mask_comments(raw)

    text = re.sub(
        r"\\(?:textit|textbf|emph|textnormal|textrm)\b",
        "",
        text,
    )

    text = text.replace("{", "").replace("}", "")
    text = " ".join(text.split()).strip()

    # Unknown macros are not evaluated.
    if "\\" in text:
        result["date_expression_type"] = "unresolved_macro"
        return result

    patterns = [
        (
            "day",
            rf"({MONTH_PATTERN})\s+(\d{{1,2}}),?\s+(\d{{4}})",
            "month_first",
        ),
        (
            "day",
            rf"(\d{{1,2}})\s+({MONTH_PATTERN})\s+(\d{{4}})",
            "day_first",
        ),
        (
            "day",
            r"(\d{4})-(\d{2})-(\d{2})",
            "iso",
        ),
        (
            "month",
            rf"({MONTH_PATTERN})\s+(\d{{4}})",
            "month",
        ),
        (
            "year",
            r"(\d{4})",
            "year",
        ),
    ]

    for precision, pattern, form in patterns:
        match = re.fullmatch(
            pattern, text, re.IGNORECASE
        )

        if not match:
            continue

        values = match.groups()

        try:
            if form == "month_first":
                month, day, year = values
                month = MONTHS[month.lower()]
                start = end = date(
                    int(year), month, int(day)
                )

            elif form == "day_first":
                day, month, year = values
                month = MONTHS[month.lower()]
                start = end = date(
                    int(year), month, int(day)
                )

            elif form == "iso":
                start = end = date(
                    *map(int, values)
                )

            elif form == "month":
                month, year = values
                month = MONTHS[month.lower()]
                year = int(year)

                start = date(year, month, 1)
                end = date(
                    year,
                    month,
                    calendar.monthrange(year, month)[1],
                )

            else:
                year = int(values[0])
                start = date(year, 1, 1)
                end = date(year, 12, 31)

        except ValueError:
            result["date_expression_type"] = "invalid_date"
            return result

        result.update({
            "date_expression_type": "explicit_calendar",
            "date_precision": precision,
            "calendar_start": start.isoformat(),
            "calendar_end": end.isoformat(),
        })

        return result

    result["date_expression_type"] = "unparsed_expression"
    return result


def candidate_locations(name):
    path = Path(name)

    if path.is_absolute():
        yield path, "recorded_absolute_path"
        return

    yield CORPUS / path, "corpus_relative_path"

    parts = path.parts

    if (
        len(parts) >= 4
        and parts[0] in {"sources", "imports"}
        and parts[1] in {"standardgalactic", "remote"}
    ):
        yield (
            HOME.joinpath(*parts[2:]),
            "inferred_working_tree_path",
        )


def pdf_candidates(source):
    for suffix in (".pdf", ".PDF"):
        candidate = source.with_suffix(suffix)

        if candidate.is_file():
            yield candidate


counts = Counter()
date_types = Counter()
pdf_paths = set()
verified_source_hashes = set()

AUTHORITY = (
    ROOT / "chronology/artifacts/"
    "authorial-document-registry-v3.jsonl"
)

admitted = {}

with AUTHORITY.open(encoding="utf-8") as handle:
    for line in handle:
        record = json.loads(line)

        assert record["decision"] == "include"

        document_id = record["document_id"]

        assert document_id not in admitted

        admitted[document_id] = record

assert len(admitted) == 1632, (
    f"Unexpected admitted population: {len(admitted)}"
)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

with SOURCE.open(encoding="utf-8") as inp, \
     OUTPUT.open("w", encoding="utf-8") as out:

    for line in inp:
        doc = json.loads(line)

        authority = admitted.get(doc["id"])

        if authority is None:
            continue

        author = authority.get("original_author") or ""

        counts["authorial_documents"] += 1

        provenance = doc.get("source_provenance") or [{
            "file_sha256": doc["file_sha256"],
            "paths": doc.get("paths", []),
            "source_start_line": doc["source_start_line"],
            "source_end_line": doc["source_end_line"],
        }]

        occurrences = []
        date_observations = []
        seen_locations = set()
        seen_spans = set()
        document_pdfs = set()

        for origin in provenance:
            expected_hash = origin["file_sha256"]

            for recorded in origin.get("paths", []):
                for path, method in candidate_locations(
                    recorded
                ):
                    key = (
                        str(path),
                        expected_hash,
                        origin["source_start_line"],
                        origin["source_end_line"],
                    )

                    if key in seen_locations:
                        continue

                    seen_locations.add(key)

                    occurrence = {
                        "path": str(path),
                        "recorded_path": recorded,
                        "resolution_method": method,
                        "exists": path.is_file(),
                        "expected_sha256": expected_hash,
                        "observed_sha256": None,
                        "exact_source_match": False,
                        "adjacent_pdfs": [],
                    }

                    if path.is_file():
                        try:
                            data = path.read_bytes()
                            observed = sha256(data)

                            occurrence["observed_sha256"] = (
                                observed
                            )

                            exact = observed == expected_hash
                            occurrence["exact_source_match"] = exact

                            if exact:
                                verified_source_hashes.add(
                                    observed
                                )

                                start = origin["source_start_line"]
                                end = origin["source_end_line"]

                                span_key = (
                                    observed, start, end
                                )

                                if span_key not in seen_spans:
                                    lines = data.decode(
                                        "utf-8",
                                        errors="replace",
                                    ).splitlines(keepends=True)

                                    if 1 <= start <= end <= len(lines):
                                        seen_spans.add(span_key)

                                        segment = "".join(
                                            lines[start - 1:end]
                                        )

                                        expressions = date_arguments(
                                            segment
                                        )

                                        observation = {
                                            "source_sha256": observed,
                                            "source_path": str(path),
                                            "source_start_line": start,
                                            "source_end_line": end,
                                            "raw_date_expressions":
                                                expressions,
                                            **normalize_date(
                                                expressions
                                            ),
                                        }

                                        date_observations.append(
                                            observation
                                        )

                            else:
                                counts[
                                    "different_source_versions"
                                ] += 1

                        except OSError as exc:
                            occurrence["read_error"] = str(exc)

                    # Do not search beside content-addressed
                    # extraction-cache files.
                    if "cache" not in path.parts:
                        for pdf in pdf_candidates(path):
                            occurrence["adjacent_pdfs"].append(
                                str(pdf)
                            )

                            document_pdfs.add(str(pdf))
                            pdf_paths.add(str(pdf))

                    occurrences.append(occurrence)

        if date_observations:
            counts["documents_with_verified_source"] += 1

            types = {
                obs["date_expression_type"]
                for obs in date_observations
            }

            if len(types) == 1:
                date_types[next(iter(types))] += 1
            else:
                date_types["conflicting_types"] += 1

        else:
            counts["documents_without_verified_source"] += 1
            date_types["source_unresolved"] += 1

        if document_pdfs:
            counts["documents_with_adjacent_pdf"] += 1

        record = {
            "inventory_version": VERSION,
            "document_id": doc["id"],
            "title": doc.get("title"),
            "author": author,
            "attribution_type": authority["attribution_type"],
            "authority_version": authority["authority_version"],
            "corpus_identity": authority["corpus_identity"],
            "provisional_family_id":
                doc.get("provisional_family_id"),
            "previous_extracted_date": doc.get("date"),
            "source_occurrences": occurrences,
            "date_observations": date_observations,
            "candidate_pdf_paths": sorted(document_pdfs),
            "pdf_correspondence_verified": False,
        }

        out.write(
            json.dumps(record, ensure_ascii=True) + "\n"
        )

summary = {
    "inventory_version": VERSION,
    "source_inventory": str(SOURCE),
    "authority_registry": str(AUTHORITY),
    "authority_registry_sha256":
        sha256(AUTHORITY.read_bytes()),
    "admitted_population": len(admitted),
    "source_inventory_sha256":
        sha256(SOURCE.read_bytes()),
    "counts": dict(counts),
    "date_expression_types": dict(date_types),
    "distinct_verified_source_hashes":
        len(verified_source_hashes),
    "distinct_candidate_pdf_paths": len(pdf_paths),
}

SUMMARY.write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
