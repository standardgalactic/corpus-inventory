#!/usr/bin/env python3

import hashlib
import json
import os
import time
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "chronology/artifacts"

SOURCE = ARTIFACTS / "local-pdf-paths.nul"
OUTPUT = ARTIFACTS / "local-pdf-inventory.jsonl"
SUMMARY = ARTIFACTS / "local-pdf-inventory-summary.json"
ERRORS = ARTIFACTS / "local-pdf-inventory-errors.jsonl"

paths = [
    Path(os.fsdecode(raw))
    for raw in SOURCE.read_bytes().split(b"\0")
    if raw
]

groups = defaultdict(list)
errors = []
sizes = {}

start = time.monotonic()

def hash_file(path):
    digest = hashlib.sha256()

    with path.open("rb") as handle:
        while block := handle.read(1024 * 1024):
            digest.update(block)

    return digest.hexdigest()

for i, path in enumerate(paths, 1):
    try:
        before = path.stat()
        digest = hash_file(path)
        after = path.stat()

        if (
            before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
        ):
            raise RuntimeError("File changed during hashing")

        groups[digest].append(str(path))
        sizes[digest] = after.st_size

    except (OSError, RuntimeError) as exc:
        errors.append({
            "path": str(path),
            "error": str(exc),
        })

    if i % 100 == 0 or i == len(paths):
        print(
            f"{i}/{len(paths)} paths; "
            f"{len(groups)} distinct PDFs",
            flush=True,
        )

with OUTPUT.open("w", encoding="utf-8") as out:
    for digest, locations in sorted(groups.items()):
        record = {
            "inventory_version": "local-pdf-inventory-v1",
            "sha256": digest,
            "size_bytes": sizes[digest],
            "path_count": len(locations),
            "paths": sorted(locations),
        }

        out.write(
            json.dumps(record, ensure_ascii=True) + "\n"
        )

with ERRORS.open("w", encoding="utf-8") as out:
    for record in errors:
        out.write(json.dumps(record) + "\n")

observed_bytes = sum(
    sizes[digest] * len(locations)
    for digest, locations in groups.items()
)

distinct_bytes = sum(sizes.values())
verified_paths = sum(map(len, groups.values()))

summary = {
    "inventory_version": "local-pdf-inventory-v1",
    "input_paths": len(paths),
    "verified_paths": verified_paths,
    "distinct_pdfs": len(groups),
    "redundant_paths": verified_paths - len(groups),
    "errors": len(errors),
    "observed_bytes": observed_bytes,
    "distinct_bytes": distinct_bytes,
    "redundant_bytes": observed_bytes - distinct_bytes,
    "elapsed_seconds": round(
        time.monotonic() - start, 2
    ),
}

SUMMARY.write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
