#!/usr/bin/env python3

import json
import re
import hashlib
import unicodedata

from pathlib import Path

OUT = Path("chronology/derived")

INPUT = OUT / "unified-chronology-v3.jsonl"
OUTPUT = OUT / "unified-chronology-v4.jsonl"

def normalize(text):
    return " ".join(re.findall(
        r"\w+",
        unicodedata.normalize(
            "NFKC", text or ""
        ).casefold()
    ))

records = [
    json.loads(line)
    for line in INPUT.open()
]

corrections = []
unresolved = []

for r in records:

    r["version"] = "unified-chronology-v4"

    title = (r.get("title") or "").strip()

    if r["artifact_type"] != "latex_document":
        continue

    if not title.startswith(":"):
        continue

    suffix = normalize(title)
    matches = {}

    for pdf in r.get("related_pdf_candidates", []):

        candidate = pdf.get("title") or ""
        normalized = normalize(candidate)

        if not suffix:
            continue

        if not normalized.endswith(" " + suffix):
            continue

        if pdf.get("title_basis") not in (
            "first_page_title_candidate",
            "pdf_metadata",
        ):
            continue

        matches.setdefault(normalized, []).append({
            "title": candidate,
            "pdf_sha256": pdf["pdf_sha256"],
        })

    if len(matches) != 1:

        unresolved.append({
            "artifact_id": r["artifact_id"],
            "title": title,
            "matching_candidates": matches,
        })

        continue

    evidence = next(iter(matches.values()))

    restored = sorted(
        {e["title"] for e in evidence},
        key=lambda t: (-len(t), t)
    )[0]

    correction = {
        "artifact_id": r["artifact_id"],
        "previous_title": title,
        "restored_title": restored,
        "evidence": evidence,
        "basis": "unambiguous_pdf_title_suffix_match",
        "review_status": "provisional",
    }

    r["title_before_restoration"] = title
    r["title"] = restored
    r["title_basis"] = "pdf_supported_title_restoration"
    r["title_restoration"] = correction
    r["title_verified"] = False

    corrections.append(correction)

assert len(records) == 3220

with OUTPUT.open("w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(
            r, ensure_ascii=True
        ) + "\n")

summary = {
    "artifact_records": len(records),
    "restored_titles": len(corrections),
    "unresolved_titles": len(unresolved),
    "corrections": corrections,
    "unresolved": unresolved,
    "input_sha256": hashlib.sha256(
        INPUT.read_bytes()
    ).hexdigest(),
    "output_sha256": hashlib.sha256(
        OUTPUT.read_bytes()
    ).hexdigest(),
}

(OUT / "title-restoration-summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False)
    + "\n",
    encoding="utf-8"
)

for correction in corrections:
    print("BEFORE:", correction["previous_title"])
    print("AFTER: ", correction["restored_title"])
    print()

print("Restored:", len(corrections))
print("Unresolved:", len(unresolved))

