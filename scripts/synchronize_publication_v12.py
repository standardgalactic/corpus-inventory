
import csv
import json
import re
import hashlib
import unicodedata

from pathlib import Path
from collections import Counter

ROOT = Path.home() / "corpus-inventory"
PUBLIC = Path.home() / "standardgalactic"
DERIVED = ROOT / "chronology/derived"

def load(path):
    return [
        json.loads(line)
        for line in path.read_text().splitlines()
        if line.strip()
    ]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def entries(text):
    return re.findall(
        r"^\\entry\{(.*)\}$",
        text,
        flags=re.M
    )

def normalize(title):
    title = unicodedata.normalize("NFKC", title)
    return " ".join(
        re.findall(r"\w+", title.casefold())
    )

def sort_key(title):
    title = normalize(title)
    return re.sub(r"^(the|an|a) ", "", title)

def latex_escape(title):
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }

    return "".join(
        replacements.get(c, c) for c in title
    )

def entry(title):
    return "\\entry{" + latex_escape(title) + "}"

old_chronology = load(
    DERIVED / "augmented-chronology-v11.jsonl"
)

new_chronology = load(
    DERIVED / "augmented-chronology-v12.jsonl"
)

assert len(old_chronology) == 1473
assert len(new_chronology) == 1482

assert new_chronology[:1472] == old_chronology[:1472]
assert new_chronology[-1] == old_chronology[-1]

additions = new_chronology[1472:1481]

assert len(additions) == 9

titles = [r["title"] for r in additions]

assert len(set(map(normalize, titles))) == 9

alpha_source = PUBLIC / "authored-titles.tex"
chrono_source = PUBLIC / "authored-titles-chronological.tex"

frozen_chrono = ROOT / "authored-titles-chronological-v11.tex"

assert digest(chrono_source) == digest(frozen_chrono)

alpha = alpha_source.read_text()
chrono = chrono_source.read_text()

old_alpha_entries = entries(alpha)
old_chrono_entries = entries(chrono)

assert len(old_chrono_entries) > 0

for title in titles:
    for population in (
        old_alpha_entries,
        old_chrono_entries
    ):
        assert normalize(title) not in {
            normalize(t) for t in population
        }, title

# Extend the chronological catalogue.

anchor = (
    r"\entry{The Filesystem as Lexicon Names, "
    r"Streams and the Command-Line Environment}"
)

assert chrono.count(anchor) == 1

assert old_chrono_entries[-1] == (
    "The Filesystem as Lexicon Names, "
    "Streams and the Command-Line Environment"
)

chrono_v12 = chrono.replace(
    anchor,
    anchor + "\n" + "\n".join(map(entry, titles)),
    1
)

assert entries(chrono_v12) == (
    old_chrono_entries
    + [latex_escape(t) for t in titles]
)

assert len(entries(chrono_v12)) == len(old_chrono_entries) + 9

# Insert into existing alphabetical sections.
# Do not reorder historical entries.

alpha_lines = alpha.splitlines(keepends=True)

placements = []

for title in sorted(titles, key=sort_key):
    key = sort_key(title)
    letter = key[0].upper()

    heading = "\\letterhead{" + letter + "}"

    headings = [
        i for i, line in enumerate(alpha_lines)
        if line.strip() == heading
    ]

    assert len(headings) == 1, (title, heading)

    start = headings[0] + 1
    end = start

    while end < len(alpha_lines):
        line = alpha_lines[end].strip()

        if (
            line.startswith(r"\letterhead{")
            or line == r"\end{multicols}"
        ):
            break

        end += 1

    position = end

    for i in range(start, end):
        match = re.fullmatch(
            r"\\entry\{(.*)\}",
            alpha_lines[i].strip()
        )

        if match and sort_key(match[1]) > key:
            position = i
            break

    previous = (
        alpha_lines[position - 1].strip()
        if position else ""
    )

    following = (
        alpha_lines[position].strip()
        if position < len(alpha_lines) else ""
    )

    placements.append({
        "title": title,
        "letter": letter,
        "previous_line": previous,
        "following_line": following,
    })

    alpha_lines.insert(
        position,
        entry(title) + "\n"
    )

alpha_v12 = "".join(alpha_lines)

assert len(entries(alpha_v12)) == (
    len(old_alpha_entries) + 9
)

assert Counter(entries(alpha_v12)) == (
    Counter(old_alpha_entries)
    + Counter(map(latex_escape, titles))
)

# Verify historical alphabetical order is unchanged.

added_entries = set(map(latex_escape, titles))

assert [
    t for t in entries(alpha_v12)
    if t not in added_entries
] == old_alpha_entries

# Extend the existing documentary bibliography.

tsv_source = (
    ROOT / "chronological-bibliography-corrected-v11.tsv"
)

with tsv_source.open(newline="") as f:
    reader = csv.DictReader(f, delimiter="\t")
    old_rows = list(reader)

    assert reader.fieldnames == [
        "date", "precision", "title"
    ]

new_rows = [
    {
        "date": r["chronological_start"],
        "precision": r["chronological_precision"],
        "title": r["title"],
    }
    for r in additions
]

assert len(old_rows) == 1469

assert old_rows[-1]["date"] == "2026-12-12"

for row in new_rows:
    assert row["date"] > old_rows[-1]["date"]

    assert normalize(row["title"]) not in {
        normalize(r["title"]) for r in old_rows
    }

rows = old_rows + new_rows

assert len(rows) == len(old_rows) + 9

# Preserve the existing Markdown bibliography.

md_source = (
    ROOT / "chronological-bibliography-corrected-v11.md"
)

md = md_source.read_text()

assert md.rstrip().endswith(
    old_rows[-1]["date"]
    + ": "
    + old_rows[-1]["title"]
)

md_v12 = md.rstrip() + "\n"

for row in new_rows:
    md_v12 += (
        f"- {row['date']}: {row['title']}\n"
    )

# All validation precedes output creation.

alpha_out = ROOT / "authored-titles-v12.tex"
chrono_out = ROOT / "authored-titles-chronological-v12.tex"

tsv_out = (
    ROOT / "chronological-bibliography-corrected-v12.tsv"
)

md_out = (
    ROOT / "chronological-bibliography-corrected-v12.md"
)

report_out = DERIVED / "publication-v12-summary.json"

outputs = [
    alpha_out,
    chrono_out,
    tsv_out,
    md_out,
    report_out,
]

assert not any(p.exists() for p in outputs)

for path, text in [
    (alpha_out, alpha_v12),
    (chrono_out, chrono_v12),
    (md_out, md_v12),
]:
    with path.open("x") as f:
        f.write(text)

with tsv_out.open("x", newline="") as f:
    writer = csv.DictWriter(
        f,
        fieldnames=["date", "precision", "title"],
        delimiter="\t"
    )

    writer.writeheader()
    writer.writerows(rows)

report = {
    "version": "publication-v12",
    "alphabetical_previous": len(old_alpha_entries),
    "alphabetical_current": len(entries(alpha_v12)),
    "chronological_previous": len(old_chrono_entries),
    "chronological_current": len(entries(chrono_v12)),
    "bibliography_previous": len(old_rows),
    "bibliography_current": len(rows),
    "new_titles": titles,
    "historical_entries_removed": 0,
    "historical_entries_reordered": 0,
    "author_note_modified": False,
    "alphabetical_placements": placements,
    "source_hashes": {
        str(p): digest(p)
        for p in [
            alpha_source,
            chrono_source,
            tsv_source,
            md_source,
        ]
    },
    "output_hashes": {
        str(p): digest(p)
        for p in outputs[:-1]
    },
    "chronology_sha256": digest(
        DERIVED / "augmented-chronology-v12.jsonl"
    ),
}

with report_out.open("x") as f:
    json.dump(report, f, indent=2, ensure_ascii=False)
    f.write("\n")

print(json.dumps(report, indent=2, ensure_ascii=False))

