#!/usr/bin/env python3

import csv
import json
import hashlib
import subprocess
from pathlib import Path

ROOT = Path("chronology")

CHRONOLOGY = ROOT / "derived/augmented-chronology-v9.jsonl"
PROVENANCE = ROOT / "artifacts/manuscript-provenance-v5.jsonl"
OUTPUT = ROOT / "derived/pdf-date-git-audit.tsv"


def load(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def git(directory, *args):
    result = subprocess.run(
        ["git", "-C", str(directory), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    return result.stdout if result.returncode == 0 else None


provenance = {
    record["document_id"]: record
    for record in load(PROVENANCE)
    if "document_id" in record
}

groups = [
    g for g in load(CHRONOLOGY)
    if g.get("chronological_basis")
    == "candidate_pdf_metadata_creation"
]

fields = [
    "title",
    "catalogue_date",
    "artifact_id",
    "source_path",
    "first_git_date",
    "last_git_date",
    "commit_count",
    "latest_commit",
    "historical_hash_match",
    "status",
]

rows = []

for group in groups:
    for artifact in group.get("artifact_ids", []):
        if not artifact.startswith("tex:"):
            continue

        digest = artifact.removeprefix("tex:")
        record = provenance.get(digest, {})

        base = {
            "title": group.get("title") or "",
            "catalogue_date": group.get("chronological_start"),
            "artifact_id": artifact,
        }

        candidates = []

        for occurrence in record.get("source_occurrences", []):
            path = Path(occurrence["path"])

            if not path.is_file():
                continue

            # Ignore inventory caches.
            if "cache" in path.parts:
                continue

            root = git(path.parent, "rev-parse", "--show-toplevel")

            if not root:
                continue

            repo = Path(root.decode().strip())

            try:
                relative = path.relative_to(repo)
            except ValueError:
                continue

            history = git(
                repo, "log", "--follow",
                "--format=%H%x09%aI",
                "--", str(relative)
            )

            if not history:
                continue

            commits = [
                line.split("\t", 1)
                for line in history.decode().splitlines()
                if "\t" in line
            ]

            if not commits:
                continue

            latest_commit, latest_date = commits[0]
            _, first_date = commits[-1]

            historical = git(
                repo, "show",
                f"{latest_commit}:{relative}"
            )

            historical_match = (
                historical is not None
                and hashlib.sha256(historical).hexdigest() == digest
            )

            candidates.append({
                **base,
                "source_path": str(path),
                "first_git_date": first_date,
                "last_git_date": latest_date,
                "commit_count": len(commits),
                "latest_commit": latest_commit,
                "historical_hash_match": historical_match,
                "status": (
                    "exact_historical_match"
                    if historical_match
                    else "requires_review"
                ),
            })

        if candidates:
            rows.extend(candidates)
        else:
            rows.append({
                **base,
                "status": "no_git_evidence",
            })

with OUTPUT.open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(
        f, fieldnames=fields, delimiter="\t"
    )
    writer.writeheader()
    writer.writerows(rows)

print(f"Audited {len(groups)} title groups")
print(f"Produced {len(rows)} artifact-level records")
print(f"Output: {OUTPUT}")
