#!/usr/bin/env python3

import json
import hashlib
import subprocess

from pathlib import Path
from collections import Counter
from urllib.parse import urlencode, quote

HOME = Path.home()
CORPUS = HOME / "flyxion-corpus"
OUT = Path("chronology/derived")
CACHE = Path("chronology/evidence/remote-git-cache")

CACHE.mkdir(parents=True, exist_ok=True)

OWNER = "standardgalactic"

artifacts = {
    r["artifact_id"]: r
    for r in map(json.loads, (
        OUT / "unified-chronology-v4.jsonl"
    ).open())
}

local = list(map(json.loads, (
    OUT / "undated-git-evidence.jsonl"
).open()))

def original_location(raw):

    p = Path(raw)

    if p.is_absolute():
        try:
            p = p.relative_to(CORPUS)
        except ValueError:
            return None

    parts = p.parts

    if len(parts) < 4:
        return None

    if parts[:2] not in (
        ("imports", "remote"),
        ("imports", "local"),
        ("sources", "standardgalactic"),
    ):
        return None

    return parts[2], "/".join(parts[3:])


def fetch_history(repo, path):

    key = hashlib.sha256(
        f"{OWNER}/{repo}\0{path}".encode()
    ).hexdigest()

    cache = CACHE / f"{key}.json"

    if cache.exists():
        return json.loads(cache.read_text())

    query = urlencode({
        "path": path,
        "per_page": 100,
    })

    endpoint = (
        f"repos/{OWNER}/{quote(repo, safe='')}"
        f"/commits?{query}"
    )

    try:
        result = subprocess.run(
            [
                "gh", "api",
                "--paginate",
                "--slurp",
                endpoint,
            ],
            capture_output=True,
            text=True,
            timeout=180,
        )

    except (OSError, subprocess.TimeoutExpired) as e:

        return {
            "status": "request_error",
            "error": str(e),
            "repository": repo,
            "path": path,
        }

    if result.returncode != 0:

        return {
            "status": "api_error",
            "error": result.stderr.strip(),
            "repository": repo,
            "path": path,
        }

    try:
        pages = json.loads(result.stdout)

        commits = [
            {
                "commit": c["sha"],
                "author_date": c["commit"]["author"]["date"],
                "committer_date": c["commit"]["committer"]["date"],
            }
            for page in pages
            for c in page
        ]

    except (ValueError, KeyError, TypeError) as e:

        return {
            "status": "response_error",
            "error": str(e),
            "repository": repo,
            "path": path,
        }

    record = {
        "status": "ok" if commits else "empty_history",
        "repository": repo,
        "path": path,
        "commits": commits,
        "history_scope": "default_branch",
        "exact_source_version_verified": False,
        "composition_date_verified": False,
    }

    cache.write_text(
        json.dumps(record, ensure_ascii=True) + "\n"
    )

    return record


records = []
counts = Counter()
repositories = set()

for r in local:

    if r["evidence"]:
        continue

    artifact = artifacts[r["artifact_id"]]

    locations = {
        location
        for raw in artifact.get("paths", [])
        if (location := original_location(raw))
    }

    evidence = []

    for repo, path in sorted(locations):

        repositories.add(repo)

        observation = fetch_history(repo, path)

        evidence.append(observation)

        counts[observation["status"]] += 1

    recovered = any(
        e["status"] == "ok"
        for e in evidence
    )

    counts["artifacts_examined"] += 1

    counts[
        "artifacts_recovered"
        if recovered
        else "artifacts_unresolved"
    ] += 1

    records.append({
        "artifact_id": r["artifact_id"],
        "title": r["title"],
        "remote_history": evidence,
        "composition_date_verified": False,
    })

    print(
        counts["artifacts_examined"],
        "FOUND" if recovered else "MISSING",
        r["title"][:80],
        flush=True,
    )

output = OUT / "undated-remote-git-evidence.jsonl"

with output.open("w") as f:

    for r in records:
        f.write(json.dumps(
            r, ensure_ascii=True
        ) + "\n")

summary = {
    "version": "undated-remote-git-evidence-v1",
    "counts": dict(counts),
    "repositories_examined": len(repositories),
    "repositories": sorted(repositories),
    "output_sha256": hashlib.sha256(
        output.read_bytes()
    ).hexdigest(),
}

(OUT / "undated-remote-git-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))

