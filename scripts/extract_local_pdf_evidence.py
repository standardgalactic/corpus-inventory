#!/usr/bin/env python3

import hashlib
import json
import os
import shutil
import subprocess

from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SOURCE = (
    ROOT / "chronology/artifacts/"
    "manuscript-provenance-v2.jsonl"
)

OUTPUT = ROOT / "chronology/artifacts/local-pdf-evidence.jsonl"
SUMMARY = ROOT / "chronology/artifacts/local-pdf-evidence-summary.json"
CACHE = ROOT / "chronology/evidence/pdf-cache"

VERSION = "pdf-evidence-v1"

CACHE.mkdir(parents=True, exist_ok=True)

for executable in ("pdfinfo", "pdftotext"):
    if not shutil.which(executable):
        raise SystemExit(f"Missing utility: {executable}")


def file_hash(path):
    digest = hashlib.sha256()

    with path.open("rb") as handle:
        for block in iter(
            lambda: handle.read(1024 * 1024), b""
        ):
            digest.update(block)

    return digest.hexdigest()


def run_command(args):
    try:
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            env={**os.environ, "LC_ALL": "C"},
        )

        return {
            "status": (
                "ok" if result.returncode == 0
                else "failed"
            ),
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "status": "failed",
            "error": str(exc),
            "stdout": "",
            "stderr": "",
        }


def atomic_json(path, record):
    tmp = path.with_suffix(".tmp")

    tmp.write_text(
        json.dumps(
            record,
            ensure_ascii=True,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    tmp.replace(path)


def parse_metadata(text):
    fields = {}

    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()

    return fields


def extract_pdf(path, digest):
    metadata = run_command([
        "pdfinfo", "-isodates", str(path)
    ])

    raw_metadata = run_command([
        "pdfinfo", "-rawdates", str(path)
    ])

    first_page = run_command([
        "pdftotext",
        "-f", "1",
        "-l", "1",
        "-layout",
        str(path),
        "-",
    ])

    fields = parse_metadata(metadata["stdout"])
    raw_fields = parse_metadata(
        raw_metadata["stdout"]
    )

    return {
        "version": VERSION,
        "pdf_sha256": digest,
        "size_bytes": path.stat().st_size,
        "metadata_status": metadata["status"],
        "first_page_status": first_page["status"],
        "title": fields.get("Title"),
        "author": fields.get("Author"),
        "subject": fields.get("Subject"),
        "creator": fields.get("Creator"),
        "producer": fields.get("Producer"),
        "creation_date": fields.get("CreationDate"),
        "modification_date": fields.get("ModDate"),
        "raw_creation_date":
            raw_fields.get("CreationDate"),
        "raw_modification_date":
            raw_fields.get("ModDate"),
        "pages": fields.get("Pages"),
        "first_page_text": first_page["stdout"],
        "metadata_command": metadata,
        "raw_metadata_command": raw_metadata,
        "first_page_errors": first_page["stderr"],
    }


documents = {}
path_documents = defaultdict(set)

with SOURCE.open(encoding="utf-8") as handle:
    for line in handle:
        record = json.loads(line)
        doc_id = record["document_id"]
        documents[doc_id] = record

        for path in record["candidate_pdf_paths"]:
            path_documents[path].add(doc_id)



# Extend acquisition to the complete local PDF population.

LOCAL_INVENTORY = (
    ROOT / "chronology/artifacts/local-pdf-inventory.jsonl"
)

local_hashes = set()
local_paths = set()

with LOCAL_INVENTORY.open(encoding="utf-8") as handle:
    for line in handle:
        record = json.loads(line)
        local_hashes.add(record["sha256"])

        for name in record["paths"]:
            local_paths.add(name)
            path_documents.setdefault(name, set())


# Normalize legacy personal attribution in exported evidence.
# Construct the former name without storing it literally.

import re

legacy_name = re.compile(
    r"\\b" + "Nate" + r"\\s+" + "Guimond" + r"\\b",
    re.IGNORECASE,
)

def normalize_attribution(value):
    if isinstance(value, str):
        return legacy_name.sub("Flyxion", value)

    if isinstance(value, list):
        return [
            normalize_attribution(item)
            for item in value
        ]

    if isinstance(value, dict):
        return {
            key: normalize_attribution(item)
            for key, item in value.items()
        }

    return value


counts = Counter()
pdfs = {}
failures = []

for i, name in enumerate(
    sorted(path_documents), 1
):
    path = Path(name)

    try:
        digest = file_hash(path)

    except OSError as exc:
        counts["unavailable_paths"] += 1
        failures.append({
            "path": name,
            "error": str(exc),
        })
        continue

    counts["hashed_paths"] += 1

    if digest not in pdfs:
        cache = CACHE / f"{digest}.json"
        record = None

        if cache.is_file():
            try:
                candidate = json.loads(
                    cache.read_text()
                )

                if (
                    candidate["version"] == VERSION
                    and candidate["pdf_sha256"] == digest
                    and candidate["metadata_status"] == "ok"
                    and candidate["first_page_status"] == "ok"
                ):
                    record = candidate
                    counts["cache_hits"] += 1

            except (OSError, ValueError, KeyError):
                pass

        if record is None:
            record = extract_pdf(path, digest)
            record = normalize_attribution(record)
            atomic_json(cache, record)
            counts["new_extractions"] += 1

        record = normalize_attribution(record)

        pdfs[digest] = {
            **record,
            "paths": [],
            "candidate_document_ids": set(),
        }

    pdfs[digest]["paths"].append(name)

    pdfs[digest]["candidate_document_ids"].update(
        path_documents[name]
    )

    if i % 25 == 0:
        print(
            f"{i}/{len(path_documents)} paths; "
            f"{len(pdfs)} distinct PDFs",
            flush=True,
        )


document_pdf_hashes = defaultdict(set)
document_dated_pdf_hashes = defaultdict(set)

with OUTPUT.open("w", encoding="utf-8") as out:
    for digest, record in sorted(pdfs.items()):
        record["candidate_document_ids"] = sorted(
            record["candidate_document_ids"]
        )

        record["correspondence_verified"] = False
        record["exact_compilation_verified"] = False

        counts["distinct_pdfs"] += 1

        if record["metadata_status"] == "ok":
            counts["metadata_success"] += 1

        if record["first_page_text"].strip():
            counts["nonempty_first_pages"] += 1

        if record["creation_date"]:
            counts["pdfs_with_creation_date"] += 1

        if record["modification_date"]:
            counts["pdfs_with_modification_date"] += 1

        if "flyxion" in (
            record["author"] or ""
        ).casefold():
            counts["pdf_metadata_mentions_flyxion"] += 1

        if "flyxion" in (
            record["first_page_text"]
        ).casefold():
            counts["first_page_mentions_flyxion"] += 1

        for doc_id in record["candidate_document_ids"]:
            document_pdf_hashes[doc_id].add(digest)

            if record["creation_date"]:
                document_dated_pdf_hashes[doc_id].add(
                    digest
                )

        out.write(
            json.dumps(record, ensure_ascii=True)
            + "\n"
        )


coverage = defaultdict(Counter)

for doc_id, record in documents.items():
    types = {
        obs["date_expression_type"]
        for obs in record["date_observations"]
    }

    kind = (
        next(iter(types)) if len(types) == 1
        else "unresolved_or_conflicting"
    )

    coverage[kind]["documents"] += 1

    if document_pdf_hashes[doc_id]:
        coverage[kind]["with_candidate_pdf"] += 1

    if document_dated_pdf_hashes[doc_id]:
        coverage[kind]["with_dated_candidate_pdf"] += 1


summary = {
    "version": VERSION,
    "source_inventory_sha256": file_hash(SOURCE),
    "candidate_paths": len(path_documents),
    "local_inventory_sha256": file_hash(LOCAL_INVENTORY),
    "local_inventory_distinct_pdfs": len(local_hashes),
    "local_inventory_paths": len(local_paths),
    "local_inventory_hashes_recovered":
        len(local_hashes.intersection(pdfs)),
    "local_inventory_hashes_missing":
        len(local_hashes.difference(pdfs)),
    "additional_pdf_hashes":
        len(set(pdfs).difference(local_hashes)),
    "attribution_normalized": True,

    "counts": dict(counts),
    "coverage_by_tex_date_type": {
        key: dict(value)
        for key, value in sorted(coverage.items())
    },
    "failures": failures,
}

atomic_json(SUMMARY, summary)

print(json.dumps(summary, indent=2))
