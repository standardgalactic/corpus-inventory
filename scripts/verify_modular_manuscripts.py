#!/usr/bin/env python3

import json
import re
import hashlib
import subprocess
import unicodedata

from pathlib import Path
from pylatexenc.latex2text import LatexNodes2Text

HOME = Path.home()
ART = Path("chronology/artifacts")

OUTPUT = ART / "modular-correspondence.jsonl"

TARGETS = [
    "alphabet/screenplay/the_incoherence/main-v1",
    "kitbash/paperbot/orientation-monograph",
    "memory/processing/dip-of-the-horizon",
    "kitbash/cognitive-dynamics/aniara",
]

converter = LatexNodes2Text(math_mode="text")

DEPENDENCY = re.compile(
    r"\\(?:input|include)\s*\{([^{}]+)\}"
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def remove_comments(text):
    return re.sub(r"(?<!\\)%[^\n]*", "", text)


def expand(path, root, manifest, stack=()):
    path = path.resolve()

    if path in stack:
        raise ValueError(
            f"Circular dependency: {path}"
        )

    data = path.read_bytes()

    manifest[str(path)] = {
        "sha256": sha256(data),
        "bytes": len(data),
    }

    text = remove_comments(
        data.decode("utf-8", errors="replace")
    )

    def substitute(match):
        name = Path(match.group(1).strip())

        if not name.suffix:
            name = name.with_suffix(".tex")

        candidates = [
            path.parent / name,
            root / name,
        ]

        for candidate in candidates:
            if candidate.is_file():
                return "\n" + expand(
                    candidate,
                    root,
                    manifest,
                    stack + (path,),
                ) + "\n"

        raise FileNotFoundError(
            f"{path}: unresolved {name}"
        )

    return DEPENDENCY.sub(substitute, text)


def tokenize(text):
    text = unicodedata.normalize(
        "NFKC", text
    ).casefold()

    text = text.replace("\u00ad", "")

    text = re.sub(
        r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)",
        "",
        text,
    )

    return re.findall(r"\w+", text)


def shingles(words, k):
    return {
        tuple(words[i:i+k])
        for i in range(len(words)-k+1)
    }


def compare(source, pdf, k):
    s = shingles(source, k)
    p = shingles(pdf, k)

    shared = len(s & p)

    return {
        "shared_sequences": shared,
        "pdf_in_source": shared / len(p) if p else None,
        "source_in_pdf": shared / len(s) if s else None,
    }


previous = [
    json.loads(line)
    for line in (
        ART / "opening-correspondence.jsonl"
    ).open()
]

with OUTPUT.open("w", encoding="utf-8") as out:

    for target in TARGETS:

        master = HOME / (target + ".tex")
        pdf = HOME / (target + ".pdf")

        print("\n" + "=" * 70)
        print(master.name)

        try:
            master_hash = sha256(master.read_bytes())
            pdf_hash = sha256(pdf.read_bytes())

            candidates = [
                r for r in previous
                if r["pdf_sha256"] == pdf_hash
            ]

            matching_ids = [
                r["document_id"]
                for r in candidates
                if r["source_sha256"] == master_hash
            ]

            manifest = {}

            expanded = expand(
                master,
                master.parent,
                manifest,
            )

            body = re.search(
                r"\\begin\s*\{document\}"
                r"(.*?)"
                r"\\end\s*\{document\}",
                expanded,
                re.S,
            )

            source = tokenize(
                converter.latex_to_text(
                    body.group(1) if body else expanded
                )
            )

            pdf_text = subprocess.check_output(
                ["pdftotext", "-enc", "UTF-8",
                 str(pdf), "-"],
                timeout=120,
            ).decode("utf-8", errors="replace")

            rendered = tokenize(pdf_text)

            metrics = {
                str(k): compare(source, rendered, k)
                for k in (5, 10, 20)
            }

            record = {
                "version": "modular-correspondence-v1",
                "master_path": str(master),
                "master_sha256": master_hash,
                "pdf_path": str(pdf),
                "pdf_sha256": pdf_hash,
                "matching_document_ids": matching_ids,
                "historical_master_hash_match":
                    bool(matching_ids),
                "dependency_manifest": manifest,
                "dependency_count": len(manifest) - 1,
                "source_words": len(source),
                "pdf_words": len(rendered),
                "metrics": metrics,
                "historical_dependency_versions_verified":
                    False,
                "exact_compilation_verified": False,
            }

            out.write(
                json.dumps(record, ensure_ascii=True)
                + "\n"
            )

            print("Historical master match:",
                  bool(matching_ids))

            print("Dependencies:",
                  len(manifest) - 1)

            print("Expanded source words:",
                  len(source))

            print("PDF words:", len(rendered))

            for k, values in metrics.items():
                print(k, "word sequences:", values)

        except Exception as exc:
            print("ERROR:", repr(exc))

            out.write(json.dumps({
                "master_path": str(master),
                "pdf_path": str(pdf),
                "error": repr(exc),
            }) + "\n")

