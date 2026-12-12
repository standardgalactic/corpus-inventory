#!/usr/bin/env python3

import re
import json
import hashlib
import calendar

from pathlib import Path
from datetime import date
from collections import Counter

ART = Path("chronology/artifacts")

INPUT = ART / "manual-titlepage-evidence.jsonl"
OUTPUT = ART / "manual-date-evidence.jsonl"
SUMMARY = ART / "manual-date-summary.json"
REVIEW = ART / "manual-date-review.tsv"

MONTHS = {
    name.casefold(): i
    for i, name in enumerate(calendar.month_name)
    if i
}

MONTHS.update({
    name.casefold(): i
    for i, name in enumerate(calendar.month_abbr)
    if i
})

MONTH = "|".join(
    sorted(MONTHS, key=len, reverse=True)
)

YEAR = r"(?:19\d{2}|20\d{2})"

PATTERNS = [
    (
        "iso_date",
        rf"\b(?P<year>{YEAR})-"
        r"(?P<month>\d{2})-(?P<day>\d{2})\b"
    ),
    (
        "english_day_first",
        rf"\b(?P<day>\d{{1,2}})\s+"
        rf"(?P<month>{MONTH})\.?\s+"
        rf"(?P<year>{YEAR})\b"
    ),
    (
        "english_month_first",
        rf"\b(?P<month>{MONTH})\.?\s+"
        r"(?P<day>\d{1,2}),?\s+"
        rf"(?P<year>{YEAR})\b"
    ),
    (
        "english_month_year",
        rf"\b(?P<month>{MONTH})\.?\s+"
        rf"(?P<year>{YEAR})\b"
    ),
    (
        "latin_roman_year",
        r"\bAnno\s+(?P<roman>[MDCLXVI]+)\b"
    ),
    (
        "standalone_year",
        rf"\b(?P<year>{YEAR})\b"
    ),
]

ROMAN_VALUES = {
    "I": 1, "V": 5, "X": 10,
    "L": 50, "C": 100,
    "D": 500, "M": 1000,
}

ROMAN_VALID = re.compile(
    r"M{0,3}(CM|CD|D?C{0,3})"
    r"(XC|XL|L?X{0,3})"
    r"(IX|IV|V?I{0,3})"
)

def roman_to_int(text):
    text = text.upper()

    if not text or not ROMAN_VALID.fullmatch(text):
        raise ValueError(text)

    values = [ROMAN_VALUES[c] for c in text]

    return sum(
        -v if i+1 < len(values)
        and v < values[i+1]
        else v
        for i, v in enumerate(values)
    )

def normalize(match):
    groups = match.groupdict()

    if groups.get("roman"):
        year = roman_to_int(groups["roman"])
    else:
        year = int(groups["year"])

    if not 1900 <= year <= 2099:
        raise ValueError(year)

    month = groups.get("month")
    day = groups.get("day")

    if month:
        month = (
            int(month) if month.isdigit()
            else MONTHS[month.casefold()]
        )

    if day:
        start = end = date(year, month, int(day))
        precision = "day"

    elif month:
        start = date(year, month, 1)
        end = date(
            year, month,
            calendar.monthrange(year, month)[1]
        )
        precision = "month"

    else:
        start = date(year, 1, 1)
        end = date(year, 12, 31)
        precision = "year"

    return {
        "date_precision": precision,
        "calendar_start": start.isoformat(),
        "calendar_end": end.isoformat(),
    }

def classify(context, pattern):
    if re.search(
        r"copyright|\\copyright|©",
        context, re.I
    ):
        return "copyright_year_candidate"

    if re.search(
        r"\b(draft|edition|revision|version)\b",
        context, re.I
    ):
        return "edition_or_draft_date_candidate"

    if pattern == "standalone_year":
        return "unqualified_year_candidate"

    return "declared_date_candidate"

def extract(text, region):
    occupied = []
    results = []

    for pattern_name, pattern in PATTERNS:

        for match in re.finditer(
            pattern, text, re.I
        ):
            start, end = match.span()

            if any(
                start < b and end > a
                for a, b in occupied
            ):
                continue

            try:
                normalized = normalize(match)
            except (ValueError, KeyError):
                continue

            occupied.append((start, end))

            context = text[
                max(0, start-80):end+80
            ]

            results.append({
                "raw_date_expression": match.group(),
                "pattern": pattern_name,
                "evidence_region": region,
                "region_start": start,
                "region_end": end,
                "context": context,
                "date_role": classify(
                    context, pattern_name
                ),
                "review_status": "pending_review",
                **normalized,
            })

    return results

records = []
counts = Counter()
precision = Counter()

with INPUT.open(encoding="utf-8") as f:

    for line in f:
        source = json.loads(line)
        counts["sources_examined"] += 1

        observations = []

        for i, titlepage in enumerate(
            source.get("manual_titlepages", [])
        ):
            observations.extend(extract(
                titlepage,
                f"manual_titlepage_{i+1}"
            ))

        # Search the opening as a fallback.
        # These observations require closer review.
        if not observations:
            observations.extend(extract(
                source.get(
                    "opening_document_text", ""
                )[:1500],
                "opening_document_fallback"
            ))

        if observations:
            counts["sources_with_date_candidates"] += 1
        else:
            counts["sources_without_date_candidates"] += 1

        for observation in observations:
            counts["date_observations"] += 1
            precision[
                observation["date_precision"]
            ] += 1

        records.append({
            "version": "manual-date-evidence-v1",
            "document_id": source["document_id"],
            "source_path": source["source_path"],
            "source_sha256":
                source.get("observed_source_sha256"),
            "date_observations": observations,
            "composition_date_verified": False,
        })

with OUTPUT.open("w", encoding="utf-8") as f:
    for record in records:
        f.write(json.dumps(
            record, ensure_ascii=True
        ) + "\n")

import csv

with REVIEW.open(
    "w", encoding="utf-8", newline=""
) as f:

    writer = csv.writer(f, delimiter="\t")

    writer.writerow([
        "calendar_start",
        "calendar_end",
        "precision",
        "role",
        "raw_expression",
        "region",
        "document_id",
        "source_path",
        "context",
    ])

    for record in records:
        for obs in record["date_observations"]:
            writer.writerow([
                obs["calendar_start"],
                obs["calendar_end"],
                obs["date_precision"],
                obs["date_role"],
                obs["raw_date_expression"],
                obs["evidence_region"],
                record["document_id"],
                record["source_path"],
                " ".join(obs["context"].split()),
            ])

summary = {
    "version": "manual-date-evidence-v1",
    "input_sha256": hashlib.sha256(
        INPUT.read_bytes()
    ).hexdigest(),
    "counts": dict(counts),
    "precision": dict(precision),
}

SUMMARY.write_text(
    json.dumps(summary, indent=2) + "\n",
    encoding="utf-8"
)

print(json.dumps(summary, indent=2))

