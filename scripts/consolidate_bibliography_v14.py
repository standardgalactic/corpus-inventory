import csv
import io
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path.home() / "corpus-inventory"

TSV = ROOT / "chronological-bibliography-corrected-v13.tsv"
OUT = ROOT / "chronological-bibliography-corrected-v14.tsv"

AUDIT = ROOT / "chronology/artifacts/bibliographic-consolidation-v14.jsonl"

RECOVERY = ROOT / "chronology/artifacts/principia-title-recovery-v1.jsonl"

recovery = [
    json.loads(line)
    for line in RECOVERY.read_text().splitlines()
]

assert len(recovery) == 7
assert len({r["recovered_title"] for r in recovery}) == 6

def normalize(title):
    title = unicodedata.normalize("NFKC", title).casefold()
    return re.sub(r"[\W_]+", "", title)

with TSV.open() as f:
    rows = list(csv.DictReader(f, delimiter="\t"))

fields = ["date", "precision", "title"]

groups = defaultdict(list)
empty = []

for n, row in enumerate(rows, 2):
    if not row["title"].strip():
        empty.append((n, row))
        continue

    key = (
        row["date"],
        row["precision"],
        normalize(row["title"])
    )

    groups[key].append((n, row))

duplicates = [
    group for group in groups.values()
    if len(group) > 1
]

assert len(empty) == 15

expected_empty_lines = {
    192, 193, 194, 195, 196, 197, 198,
    272, 449, 621, 654, 684, 712, 917, 1209
}

assert {n for n, _ in empty} == expected_empty_lines
assert sum(
    r["date"] == "2025-10-30"
    for _, r in empty
) == 7
assert len(duplicates) == 19
assert sum(len(g) - 1 for g in duplicates) == 19

# Prefer the editorially corrected or typographically
# more complete title within each known duplicate group.

preferred_lines = {
    146, 148, 174, 182,
    485, 584, 598, 663,
    677, 687, 692, 733,
    738, 742, 874, 1012,
    1185, 1309, 1363
}

removed = set()
audit = []

for n, row in empty:
    removed.add(n)

    audit.append({
        "previous_tsv_line": n,
        "previous_record": row,
        "disposition": "suppress_empty_public_entry",
        "recovery_overlay": (
            str(RECOVERY.relative_to(ROOT))
            if row["date"] == "2025-10-30"
            else None
        ),
        "title_recovery_status": (
            "represented_by_named_principia_volume"
            if row["date"] == "2025-10-30"
            else "unresolved"
        ),
        "historical_artifact_removed": False
    })

for group in duplicates:
    preferred = [
        (n, row)
        for n, row in group
        if n in preferred_lines
    ]

    assert len(preferred) == 1, group

    keep_n, keep_row = preferred[0]

    for n, row in group:
        if n == keep_n:
            continue

        removed.add(n)

        audit.append({
            "previous_tsv_line": n,
            "previous_record": row,
            "retained_tsv_line": keep_n,
            "retained_record": keep_row,
            "disposition": "consolidate_public_title",
            "historical_artifact_removed": False,
            "abstract_removed": False
        })

retained = [
    row for n, row in enumerate(rows, 2)
    if n not in removed
]

assert len(removed) == 34
assert len(retained) == len(rows) - 34
assert all(r["title"].strip() for r in retained)

buffer = io.StringIO()

writer = csv.DictWriter(
    buffer,
    fieldnames=fields,
    delimiter="\t",
    lineterminator="\n"
)

writer.writeheader()
writer.writerows(retained)

OUT.write_text(buffer.getvalue())

with AUDIT.open("w") as f:
    for row in audit:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

print("Previous bibliography entries:", len(rows))
print("Empty entries suppressed:", len(empty))
print("Redundant titles consolidated:", len(duplicates))
print("Public entries suppressed:", len(removed))
print("Retained bibliography entries:", len(retained))
print("Historical artifacts removed: 0")
print("Abstracts removed: 0")
print("Additional paid requests: 0")
print("Created:", OUT)
print("Created:", AUDIT)
