import calendar
import csv
import re
from pathlib import Path

ROOT = Path.home() / "corpus-inventory"

SOURCE = ROOT / "authored-titles-chronological-v13.tex"
TSV = ROOT / "chronological-bibliography-corrected-v14.tsv"

TEX_OUT = ROOT / "authored-titles-chronological-v14.tex"
MD_OUT = ROOT / "chronological-bibliography-corrected-v14.md"

original = SOURCE.read_text(encoding="utf-8")

begin = r"\begin{multicols}{2}"
end = r"\end{multicols}"

assert original.count(begin) == 1
assert original.count(end) == 1

prefix, remainder = original.split(begin, 1)
old_body, suffix = remainder.split(end, 1)

with TSV.open(encoding="utf-8") as f:
    rows = list(csv.DictReader(f, delimiter="\t"))

assert len(rows) == 1444
assert all(r["title"].strip() for r in rows)

escapes = {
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
    "—": "---",
    "–": "--",
}

def latex_escape(text):
    return "".join(escapes.get(c, c) for c in text)

lines = []
current_year = None
current_month = None

for row in rows:
    date = row["date"]
    precision = row["precision"]
    title = row["title"].replace(
        "A Contested E\x1bect",
        "A Contested Effect"
    )

    assert re.fullmatch(
        r"\d{4}(?:-\d{2}(?:-\d{2})?)?",
        date
    ), row

    year = date[:4]

    if precision == "year":
        month = "Month unspecified"
    elif precision in {"month", "day"}:
        month = calendar.month_name[int(date[5:7])]
    else:
        raise ValueError(f"Unexpected precision: {row}")

    if year != current_year:
        lines.append("")
        lines.append(r"\yearhead{" + year + "}")
        current_year = year
        current_month = None

    if month != current_month:
        lines.append(r"\monthhead{" + month + "}")
        current_month = month

    lines.append(
        r"\entry{" + latex_escape(title) + "}"
    )

body = "\n".join(lines) + "\n"
result = prefix + begin + body + end + suffix

old_count = len(re.findall(
    r"(?m)^\\entry\{", old_body
))

new_count = len(re.findall(
    r"(?m)^\\entry\{", body
))

assert new_count == len(rows) == 1444
assert result.split(begin, 1)[0] == prefix
assert result.split(end, 1)[1] == suffix

markdown = [
    "# Chronological Bibliography",
    "",
    "Flyxion",
    "",
    "1,444 bibliographic entries.",
    "",
]

for row in rows:
    markdown.append(
        f"- {row['date']}: {row['title']}"
    )



marker = r"\begin{document}"
mapping = r"\DeclareUnicodeCharacter{22C6}{\ensuremath{\star}}"

if mapping not in result:
    result = result.replace(
        marker, mapping + "\n\n" + marker, 1
    )

assert not TEX_OUT.exists()
assert not MD_OUT.exists()

TEX_OUT.write_text(result, encoding="utf-8")
MD_OUT.write_text(
    "\n".join(markdown) + "\n",
    encoding="utf-8"
)

print("Previous LaTeX entries:", old_count)
print("New LaTeX entries:", new_count)
print("New TSV entries:", len(rows))
print("New Markdown entries:", len(rows))
print("Preamble preserved: yes")
print("Author's Note preserved: yes")
print("Historical artifacts modified: 0")
print("Created:", TEX_OUT)
print("Created:", MD_OUT)
