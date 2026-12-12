#!/usr/bin/env python3

import json
import csv
import hashlib

from pathlib import Path
from datetime import datetime
from collections import Counter

OUT = Path("chronology/derived")

LOCAL = OUT / "undated-git-evidence.jsonl"
REMOTE = OUT / "undated-remote-git-evidence.jsonl"

local = {
    r["artifact_id"]: r
    for r in map(json.loads, LOCAL.open())
}

remote = {
    r["artifact_id"]: r
    for r in map(json.loads, REMOTE.open())
}

def earliest(commits, field):

    candidates = [
        c for c in commits
        if c.get(field)
    ]

    if not candidates:
        return None

    return min(
        candidates,
        key=lambda c: datetime.fromisoformat(
            c[field].replace("Z", "+00:00")
        )
    )

records = []
counts = Counter()

for aid, r in local.items():

    local_paths = []
    local_blobs = []
    remote_paths = []

    for e in r["evidence"]:

        provenance = {
            "repository": e["repository"],
            "path": e["path"],
            "history_scope": "local_all_refs",
        }

        local_paths.extend(
            {**c, **provenance}
            for c in e["path_history"]
        )

        local_blobs.extend(
            {
                **c,
                **provenance,
                "source_blob": e["source_blob"],
            }
            for c in e["blob_change_history"]
        )

    for e in remote.get(
        aid, {}
    ).get("remote_history", []):

        if e["status"] != "ok":
            continue

        remote_paths.extend(
            {
                **c,
                "repository": e["repository"],
                "path": e["path"],
                "history_scope": "remote_default_branch",
            }
            for c in e["commits"]
        )

    observations = {
        "local_path_author": earliest(
            local_paths, "author_date"
        ),
        "local_path_committer": earliest(
            local_paths, "committer_date"
        ),
        "local_blob_author": earliest(
            local_blobs, "author_date"
        ),
        "local_blob_committer": earliest(
            local_blobs, "committer_date"
        ),
        "remote_path_author": earliest(
            remote_paths, "author_date"
        ),
        "remote_path_committer": earliest(
            remote_paths, "committer_date"
        ),
    }

    if local_paths:
        counts["local_path_evidence"] += 1

    if local_blobs:
        counts["local_blob_change_evidence"] += 1

    if remote_paths:
        counts["remote_path_evidence"] += 1

    # Provisional chronological browsing policy.
    # This does not establish composition dates.

    if observations["local_path_committer"]:

        selected = observations["local_path_committer"]
        basis = "local_git_path_history"

    elif observations["remote_path_committer"]:

        selected = observations["remote_path_committer"]
        basis = "remote_git_path_history"

    elif observations["local_blob_committer"]:

        selected = observations["local_blob_committer"]
        basis = "local_git_blob_change_history"

    else:

        selected = None
        basis = "unresolved"

    counts[basis] += 1

    records.append({
        "version": "git-temporal-evidence-v1",
        "artifact_id": aid,
        "title": r["title"],
        "observations": observations,
        "provisional_date": (
            selected["committer_date"][:10]
            if selected else None
        ),
        "provisional_date_basis": basis,
        "selected_commit": selected,
        "blob_introduction_verified": False,
        "composition_date_verified": False,
    })

assert len(records) == 123

records.sort(key=lambda r: (
    r["provisional_date"] or "9999",
    r["title"],
    r["artifact_id"],
))

output = OUT / "git-temporal-evidence-v1.jsonl"

with output.open("w") as f:

    for r in records:
        f.write(json.dumps(
            r, ensure_ascii=True
        ) + "\n")

with (
    OUT / "git-temporal-evidence-v1.tsv"
).open("w", newline="") as f:

    writer = csv.writer(f, delimiter="\t")

    writer.writerow([
        "date",
        "title",
        "date_basis",
        "artifact_id",
        "repository",
        "commit",
    ])

    for r in records:

        selected = r["selected_commit"] or {}

        writer.writerow([
            r["provisional_date"] or "",
            r["title"],
            r["provisional_date_basis"],
            r["artifact_id"],
            selected.get("repository", ""),
            selected.get("commit", ""),
        ])

summary = {
    "records": len(records),
    "counts": dict(counts),
    "input_sha256": {
        str(p): hashlib.sha256(
            p.read_bytes()
        ).hexdigest()
        for p in (LOCAL, REMOTE)
    },
    "output_sha256": hashlib.sha256(
        output.read_bytes()
    ).hexdigest(),
    "composition_dates_verified": False,
}

(OUT / "git-temporal-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))

