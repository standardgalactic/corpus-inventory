#!/usr/bin/env python3

import csv
import json
import subprocess
import hashlib

from pathlib import Path
from collections import Counter

HOME = Path.home()
CORPUS = HOME / "flyxion-corpus"
OUT = Path("chronology/derived")

QUEUE = OUT / "undated-manuscript-review.tsv"
CATALOGUE = OUT / "unified-chronology-v4.jsonl"

artifacts = {
    r["artifact_id"]: r
    for r in map(json.loads, CATALOGUE.open())
}

def git(repo, *args):
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=120,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None

def working_path(raw):

    p = Path(raw)

    if p.is_absolute():
        try:
            p = p.relative_to(CORPUS)
        except ValueError:
            return p

    parts = p.parts

    if parts[:2] in (
        ("imports", "local"),
        ("imports", "remote"),
        ("sources", "standardgalactic"),
    ):
        return HOME.joinpath(*parts[2:])

    return None

def locate_repo(path):

    parent = path.parent

    while not parent.exists():
        if parent == parent.parent:
            return None
        parent = parent.parent

    root = git(parent, "rev-parse", "--show-toplevel")

    if root:
        return Path(root)

    return None

def historical_blob(artifact, repo):

    expected = artifact.get("file_sha256")

    if not expected:
        return None

    for raw in artifact.get("paths", []):

        p = Path(raw)

        if not p.is_absolute():
            p = CORPUS / p

        if not p.is_file():
            continue

        if hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            continue

        return git(repo, "hash-object", str(p))

    return None

def parse_commits(output):

    records = []

    for line in (output or "").splitlines():

        parts = line.split("\t", 2)

        if len(parts) != 3:
            continue

        commit, author_date, committer_date = parts

        records.append({
            "commit": commit,
            "author_date": author_date,
            "committer_date": committer_date,
        })

    return records

FORMAT = "%H%x09%aI%x09%cI"

records = []
counts = Counter()
seen = set()
path_cache = {}
blob_cache = {}

with QUEUE.open() as f:

    for row in csv.DictReader(f, delimiter="\t"):

        aid = row["artifact_id"]

        if aid in seen:
            continue

        seen.add(aid)

        if row["artifact_type"] != "latex_document":
            counts["non_source_artifacts"] += 1
            continue

        if "parameterized_title" in row["review_flags"]:
            counts["structural_records_skipped"] += 1
            continue

        artifact = artifacts[aid]

        evidence = []
        visited = set()

        for raw in artifact.get("paths", []):

            path = working_path(raw)

            if path is None:
                continue

            repo = locate_repo(path)

            if repo is None:
                continue

            try:
                relative = str(path.relative_to(repo))
            except ValueError:
                continue

            key = (str(repo), relative)

            if key in visited:
                continue

            visited.add(key)

            if key not in path_cache:

                path_cache[key] = parse_commits(
                    git(
                        repo,
                        "log",
                        "--all",
                        "--format=" + FORMAT,
                        "--",
                        relative,
                    )
                )

            commits = path_cache[key]

            blob = historical_blob(artifact, repo)

            exact = []

            if blob:

                bkey = (str(repo), blob)

                if bkey not in blob_cache:

                    blob_cache[bkey] = parse_commits(
                        git(
                            repo,
                            "log",
                            "--all",
                            "--find-object=" + blob,
                            "--format=" + FORMAT,
                        )
                    )

                exact = blob_cache[bkey]

            if not commits and not exact:
                continue

            evidence.append({
                "repository": str(repo),
                "path": relative,
                "source_blob": blob,
                "path_history": commits,
                "blob_change_history": exact,
                "composition_date_verified": False,
            })

        record = {
            "artifact_id": aid,
            "title": row["title"],
            "evidence": evidence,
            "composition_date_verified": False,
        }

        records.append(record)

        counts["source_artifacts_examined"] += 1

        if evidence:
            counts["with_git_evidence"] += 1
        else:
            counts["without_git_evidence"] += 1

        if any(e["blob_change_history"] for e in evidence):
            counts["with_blob_history"] += 1

        print(
            counts["source_artifacts_examined"],
            "FOUND" if evidence else "MISSING",
            row["title"][:80],
            flush=True,
        )

output = OUT / "undated-git-evidence.jsonl"

with output.open("w") as f:
    for record in records:
        f.write(json.dumps(
            record, ensure_ascii=True
        ) + "\n")

summary = {
    "version": "undated-git-evidence-v1",
    "counts": dict(counts),
    "repositories_examined": len({
        e["repository"]
        for r in records
        for e in r["evidence"]
    }),
    "distinct_path_searches": len(path_cache),
    "distinct_blob_searches": len(blob_cache),
    "output_sha256": hashlib.sha256(
        output.read_bytes()
    ).hexdigest(),
}

(OUT / "undated-git-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))

