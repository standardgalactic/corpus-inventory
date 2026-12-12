#!/usr/bin/env python3

import hashlib
import json

from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "chronology/artifacts"

REGISTRY = ARTIFACTS / "author-authority.json"
TITLES = ARTIFACTS / "unattributed-titles.txt"

UNRESOLVED = {
    "Onset location for hyperspherical Bessel functions "
    "Airy/action derivation and numerical calibration "
    "of practical start rules"
}


def normalize(value):
    return " ".join((value or "").split())


titles = {
    normalize(line)
    for line in TITLES.read_text(
        encoding="utf-8"
    ).splitlines()
    if line.strip()
}

assert len(titles) == 32, (
    f"Expected 32 reviewed titles, found {len(titles)}"
)

assert UNRESOLVED <= titles, (
    "Unresolved title not found in reviewed inventory"
)

registry = json.loads(
    REGISTRY.read_text(encoding="utf-8")
)

entries = {
    (
        normalize(entry["original_author"]),
        normalize(entry["title"]),
    ): entry
    for entry in registry["entries"]
}

counts = Counter()

for title in sorted(titles):
    decision = (
        "unresolved"
        if title in UNRESOLVED
        else "include"
    )

    entries[("", title)] = {
        "original_author": "",
        "title": title,
        "decision": decision,
        "attribution_type": (
            "confirmed_unattributed_manuscript"
            if decision == "include"
            else "missing_attribution"
        ),
        "decision_basis": (
            "user_confirmed"
            if decision == "include"
            else "user_deferred"
        ),
        "scope": "reviewed_unattributed_title",
        "corpus_identity": (
            "Flyxion"
            if decision == "include"
            else None
        ),
        "original_attribution_preserved": True,
    }

    counts[decision] += 1

registry["version"] = "author-authority-v2"

registry["entries"] = [
    entries[key] for key in sorted(entries)
]

registry["counts"] = dict(
    Counter(
        entry["decision"]
        for entry in registry["entries"]
    )
)

registry["unattributed_review"] = {
    "source": str(TITLES.relative_to(ROOT)),
    "source_sha256": hashlib.sha256(
        TITLES.read_bytes()
    ).hexdigest(),
    "reviewed_titles": len(titles),
    "decisions": dict(counts),
}

tmp = REGISTRY.with_suffix(".tmp")

tmp.write_text(
    json.dumps(
        registry,
        indent=2,
        ensure_ascii=False,
    ) + "\n",
    encoding="utf-8",
)

tmp.replace(REGISTRY)

print(json.dumps({
    "version": registry["version"],
    "unattributed_review": dict(counts),
    "total_authority_counts": registry["counts"],
}, indent=2))
