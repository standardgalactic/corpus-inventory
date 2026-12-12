import json
from pathlib import Path
from datetime import date

ROOT = Path("chronology")
BASE = ROOT / "derived/augmented-chronology-v10.jsonl"
OUTPUT = ROOT / "derived/augmented-chronology-v11.jsonl"

DATE_LEDGER = ROOT / "artifacts/authorial-date-corrections.jsonl"
TITLE_LEDGER = ROOT / "artifacts/authorial-title-corrections.jsonl"


def read_jsonl(path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


groups = read_jsonl(BASE)
original_count = len(groups)

# Apply date corrections.

for correction in read_jsonl(DATE_LEDGER):
    artifact = correction.get("artifact_id")

    if artifact:
        matches = [
            g for g in groups
            if artifact in g.get("artifact_ids", [])
        ]
    else:
        matches = [
            g for g in groups
            if (g.get("title") or "").startswith(
                correction["title_prefix"]
            )
        ]

    if len(matches) != 1:
        raise ValueError(
            f"Expected one date match, found {len(matches)}: "
            f"{correction}"
        )

    g = matches[0]

    start = correction["date"]
    end = correction.get("date_end", start)
    precision = correction.get("precision", "day")

    if date.fromisoformat(end) < date.fromisoformat(start):
        raise ValueError("Invalid calendar interval")

    if (
        g.get("chronological_start") == start
        and g.get("chronological_end") == end
        and g.get("chronological_precision") == precision
        and g.get("chronological_basis") == correction["basis"]
    ):
        continue

    previous = g.get("chronological_start")

    g.setdefault("chronology_before_correction", {
        "chronological_start": previous,
        "chronological_end": g.get("chronological_end"),
        "chronological_precision": g.get("chronological_precision"),
        "chronological_basis": g.get("chronological_basis"),
    })

    g["authorial_date_correction"] = correction
    g["chronological_start"] = start
    g["chronological_end"] = end
    g["chronological_precision"] = precision
    g["chronological_basis"] = correction["basis"]
    g["composition_date_verified"] = False

    print(f"DATE: {previous} -> {start} ({precision}): {g['title']}")

# Apply the newly verified keyboard title correction.
# Earlier title corrections are left intact.

target = (
    "tex:9c95910b77ee4bfe7107f47f5eff58f809"
    "564e04f74c8787b288b67c6a77b479"
)

corrections = [
    c for c in read_jsonl(TITLE_LEDGER)
    if any(
        target == o.get("artifact_id")
        or target in o.get("artifact_ids", [])
        for o in c.get("occurrences", [])
    )
]

assert len(corrections) == 1

correction = corrections[0]

matches = [
    g for g in groups
    if target in g.get("artifact_ids", [])
]

assert len(matches) == 1

g = matches[0]
old = g["title"]
new = correction["corrected_title"]

if old != new:
    assert old == correction["original_title"]
    g.setdefault("title_before_correction", old)
    g["authorial_title_correction"] = correction
    g["title"] = new
    print(f"TITLE: {old} -> {new}")

# Preserve record count and chronological ordering.

assert len(groups) == original_count

groups.sort(key=lambda g: (
    g.get("chronological_start") or "9999",
    (g.get("title") or "").casefold()
))

with OUTPUT.open("w", encoding="utf-8") as f:
    for g in groups:
        f.write(json.dumps(g, ensure_ascii=False) + "\n")

print(f"Wrote {len(groups)} records to {OUTPUT}")
