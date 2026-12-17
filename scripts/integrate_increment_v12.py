
import json
import hashlib
import re
import unicodedata

from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter

HOME = Path.home()
ROOT = HOME / "corpus-inventory"
CORPUS = HOME / "flyxion-corpus"

INC = (
    HOME / "corpus-engine"
    / "experiments/incremental-acquisition/registry"
)

AUTHORITY = ROOT / (
    "chronology/artifacts/"
    "authorial-document-registry-v5.jsonl"
)

UNIFIED = ROOT / (
    "chronology/derived/unified-chronology-v7.jsonl"
)

CHRONOLOGY = ROOT / (
    "chronology/derived/augmented-chronology-v11.jsonl"
)

AUTHORITY_OUT = AUTHORITY.with_name(
    "authorial-document-registry-v6.jsonl"
)

UNIFIED_OUT = UNIFIED.with_name(
    "unified-chronology-v8.jsonl"
)

CHRONOLOGY_OUT = CHRONOLOGY.with_name(
    "augmented-chronology-v12.jsonl"
)

CROSSWALK_OUT = CHRONOLOGY.with_name(
    "chronology-index-crosswalk-v11-v12.jsonl"
)

SUMMARY_OUT = CHRONOLOGY.with_name(
    "incremental-integration-v12-summary.json"
)

def load(path):
    return [
        json.loads(line)
        for line in path.read_text().splitlines()
        if line.strip()
    ]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write_jsonl(path, rows):
    with path.open("x") as f:
        for row in rows:
            f.write(
                json.dumps(row, ensure_ascii=False) + "\n"
            )

def normalize(title):
    title = unicodedata.normalize("NFKC", title)
    return " ".join(
        re.findall(r"\w+", title.casefold())
    )

def parse_pdf_date(value):
    # These nine PDF metadata timestamps use AST.
    assert value.endswith(" AST"), value

    local = datetime.strptime(
        value.removesuffix(" AST"),
        "%a %b %d %H:%M:%S %Y"
    )

    local = local.replace(
        tzinfo=timezone(timedelta(hours=-4))
    )

    return local.astimezone(timezone.utc)

def excluded(path):
    return any(
        "quarantine" in part.casefold()
        or "quaranteen" in part.casefold()
        for part in path.resolve().parts
    )

outputs = [
    AUTHORITY_OUT,
    UNIFIED_OUT,
    CHRONOLOGY_OUT,
    CROSSWALK_OUT,
    SUMMARY_OUT,
]

assert not any(p.exists() for p in outputs)

historical_hashes = {
    str(p): digest(p)
    for p in (AUTHORITY, UNIFIED, CHRONOLOGY)
}

authority = load(AUTHORITY)
unified = load(UNIFIED)
chronology = load(CHRONOLOGY)

assert len(authority) == 1631
assert len(unified) == 3219
assert len(chronology) == 1473

assert chronology[-1]["title"] == "#1 #2"
assert chronology[-1]["chronological_start"] is None

docs = load(INC / "documents-increment-v1.jsonl")

pdfs = {
    r["associated_source_sha256"]: r
    for r in load(INC / "pdf-increment-v1.jsonl")
}

identities = {
    r["document_id"]: r
    for r in load(
        INC / "identity-reconciliation-v1.jsonl"
    )
}

representations = {
    r["document_id"]: r
    for r in load(
        INC / "representations-increment-v1.jsonl"
    )
}

assert len(docs) == len(pdfs) == 9
assert len(identities) == len(representations) == 9

old_artifact_ids = {
    r["artifact_id"] for r in unified
}

old_document_ids = {
    r["document_id"] for r in authority
}

new_authority = []
new_artifacts = []
new_groups = []

for doc in docs:
    identity = identities[doc["id"]]
    representation = representations[doc["id"]]
    pdf = pdfs[doc["file_sha256"]]

    assert identity["disposition"] == (
        "distinct_new_work_candidate"
    )

    assert identity["primary_authorial_attribution"]
    assert doc["id"] not in old_document_ids

    assert identity["chronology_sha256"] == (
        historical_hashes[str(CHRONOLOGY)]
    )

    assert doc["date"] == "December 2026"

    title = doc["title"]
    tex_id = identity["tex_artifact_id"]
    pdf_id = identity["pdf_artifact_id"]

    assert tex_id not in old_artifact_ids
    assert pdf_id not in old_artifact_ids

    source = CORPUS / doc["paths"][0]
    pdf_source = Path(pdf["verified_source_path"])

    assert not excluded(source)
    assert not excluded(pdf_source)

    assert digest(source) == doc["file_sha256"]
    assert digest(pdf_source) == pdf["pdf_sha256"]

    selected = representation["selected"]
    assert digest(Path(selected["path"])) == (
        selected["sha256"]
    )

    creation = parse_pdf_date(
        pdf["creation_date_raw"]
    )

    timestamp = creation.isoformat()
    day = creation.date().isoformat()

    provenance = {
        "file_sha256": doc["file_sha256"],
        "paths": doc["paths"],
        "source_start_line": doc["source_start_line"],
        "source_end_line": doc["source_end_line"],
    }

    date_observation = {
        "source_sha256": doc["file_sha256"],
        "source_path": str(source),
        "source_start_line": doc["source_start_line"],
        "source_end_line": doc["source_end_line"],
        "raw_date_expressions": [doc["date"]],
        "date_expression_type": "explicit_calendar_date",
        "date_precision": "month",
        "calendar_start": "2026-12-01",
        "calendar_end": "2026-12-31",
    }

    new_authority.append({
        "document_id": doc["id"],
        "file_sha256": doc["file_sha256"],
        "provisional_family_id":
            doc["provisional_family_id"],
        "title": title,
        "original_author": doc["author"],
        "extracted_date": doc["date"],
        "paths": doc["paths"],
        "source_provenance": [provenance],
        "decision": "include",
        "attribution_type": "primary_attribution",
        "decision_basis":
            "explicit_authorial_attribution_and_acquisition",
        "authority_version":
            "incremental-authority-v1",
        "corpus_identity": "Flyxion",
        "candidate_pdf_sha256": [pdf["pdf_sha256"]],
        "correspondence_verified": False,
        "exact_compilation_verified": False,
    })

    new_artifacts.append({
        "version": "unified-chronology-v8",
        "artifact_type": "latex_document",
        "artifact_id": tex_id,
        "document_id": doc["id"],
        "title": title,
        "corpus_identity": "Flyxion",
        "file_sha256": doc["file_sha256"],
        "provisional_family_id":
            doc["provisional_family_id"],
        "paths": doc["paths"],
        "attribution_type": "primary_attribution",
        "temporal_observations": [{
            "evidence_type": "source_date_declaration",
            "observation": date_observation,
        }],
        "related_pdf_candidates": [{
            "pdf_sha256": pdf["pdf_sha256"],
            "title": title,
            "creation_date": timestamp,
            "relationship_status": "source_candidate",
            "exact_compilation_verified": False,
            "title_basis":
                "associated_source_and_compiled_concordance",
        }],
        "composition_date_verified": False,
        "previous_title": title,
        "candidate_pdf_titles": [title],
        "title_basis": "source_title",
    })

    new_artifacts.append({
        "version": "unified-chronology-v8",
        "artifact_type": "pdf",
        "artifact_id": pdf_id,
        "pdf_sha256": pdf["pdf_sha256"],
        "title": title,
        "title_basis":
            "associated_source_and_compiled_concordance",
        "corpus_identity": "Flyxion",
        "paths": [str(pdf_source)],
        "pages": str(pdf["pages"]),
        "temporal_observations": [{
            "evidence_type": "pdf_metadata_creation",
            "timestamp": timestamp,
            "composition_date_verified": False,
        }],
        "candidate_document_ids": [doc["id"]],
        "source_availability": "source_candidate_located",
        "composition_date_verified": False,
        "previous_title": pdf_source.stem,
        "printed_title_candidate": None,
        "metadata_title": pdf["title"] or None,
        "title_verified": False,
    })

    new_groups.append({
        "title": title,
        "title_variants": [title],
        "normalized_title": normalize(title),
        "source_records": 1,
        "pdf_artifacts": 1,
        "earliest_pdf_creation": timestamp,
        "latest_pdf_creation": timestamp,
        "earliest_candidate_pdf_creation": timestamp,
        "artifact_ids": [pdf_id, tex_id],
        "grouping_basis":
            "incremental_source_compiled_concordance",
        "bibliographic_identity_verified": False,
        "declared_date_evidence": [{
            "artifact_id": tex_id,
            "evidence_type": "source_date_declaration",
            "calendar_start": "2026-12-01",
            "calendar_end": "2026-12-31",
            "precision": "month",
            "raw_expression": [doc["date"]],
        }],
        "structural_review_flags": [],
        "chronological_start": day,
        "chronological_end": day,
        "chronological_precision": "day",
        "chronological_basis": "pdf_metadata_creation",
        "distinct_declared_intervals": 1,
        "disjoint_declared_intervals": False,
        "composition_date_verified": False,
        "git_temporal_evidence": [],
    })

new_groups.sort(
    key=lambda r: r["earliest_pdf_creation"]
)

latest_historical_date = max(
    r["chronological_start"]
    for r in chronology
    if r["chronological_start"]
)

assert all(
    r["chronological_start"] > latest_historical_date
    for r in new_groups
)

authority_v6 = authority + new_authority
unified_v8 = unified + new_artifacts

chronology_v12 = (
    chronology[:-1]
    + new_groups
    + chronology[-1:]
)

assert len(authority_v6) == 1640
assert len(unified_v8) == 3237
assert len(chronology_v12) == 1482

assert len({
    r["artifact_id"] for r in unified_v8
}) == 3237

assert len({
    r["document_id"] for r in authority_v6
}) == 1640

assert chronology_v12[:1472] == chronology[:1472]
assert chronology_v12[-1] == chronology[-1]

known_artifacts = {
    r["artifact_id"] for r in unified_v8
}

assert all(
    artifact in known_artifacts
    for group in new_groups
    for artifact in group["artifact_ids"]
)

# Establish the crosswalk from artifact identity,
# rather than assuming that indices remain stable.

def identity_key(row):
    return tuple(sorted(row["artifact_ids"]))

successor_indices = {}

for index, row in enumerate(chronology_v12, 1):
    key = identity_key(row)

    assert key not in successor_indices
    successor_indices[key] = index

crosswalk = []

for index, row in enumerate(chronology, 1):
    successor = successor_indices[identity_key(row)]

    assert chronology_v12[successor - 1] == row

    crosswalk.append({
        "version": "chronology-index-crosswalk-v11-v12",
        "v11_index": index,
        "v12_index": successor,
        "title": row["title"],
        "artifact_ids": row["artifact_ids"],
        "v11_chronology_sha256":
            historical_hashes[str(CHRONOLOGY)],
        "historical_record_preserved": True,
    })

assert len(crosswalk) == 1473

assert sum(
    r["v11_index"] != r["v12_index"]
    for r in crosswalk
) == 1

assert all(
    digest(Path(path)) == sha
    for path, sha in historical_hashes.items()
)

write_jsonl(AUTHORITY_OUT, authority_v6)
write_jsonl(UNIFIED_OUT, unified_v8)
write_jsonl(CHRONOLOGY_OUT, chronology_v12)

successor_sha = digest(CHRONOLOGY_OUT)

for row in crosswalk:
    row["v12_chronology_sha256"] = successor_sha

write_jsonl(CROSSWALK_OUT, crosswalk)

summary = {
    "version": "incremental-integration-v12",
    "historical_authorial_records": 1631,
    "successor_authorial_records": 1640,
    "historical_artifacts": 3219,
    "successor_artifacts": 3237,
    "historical_chronology_records": 1473,
    "successor_chronology_records": 1482,
    "new_manuscripts": 9,
    "new_latex_artifacts": 9,
    "new_pdf_artifacts": 9,
    "historical_records_removed": 0,
    "historical_records_modified": 0,
    "historical_indices_preserved": 1472,
    "historical_indices_shifted": 1,
    "historical_hashes": historical_hashes,
    "successor_hashes": {
        str(p): digest(p)
        for p in outputs[:-1]
    },
    "representation_registry_sha256": digest(
        INC / "representations-increment-v1.jsonl"
    ),
    "bibliographic_identity_fully_verified": False,
    "composition_dates_verified": False,
}

with SUMMARY_OUT.open("x") as f:
    json.dump(summary, f, indent=2)
    f.write("\n")

print(json.dumps(summary, indent=2))

print("\nNew chronological entries:")

for index, row in enumerate(chronology_v12, 1):
    if 1473 <= index <= 1481:
        print(
            index,
            row["chronological_start"],
            row["title"],
            sep="\t"
        )

print("\nFinal undated record:")
print(1482, chronology_v12[-1]["title"])

