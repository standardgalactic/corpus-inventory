import csv
import json
import re
import calendar
from pathlib import Path

source = Path.home() / "operating-systems/authored-titles-chronological.tex"
output = Path("authored-titles-chronological-v11.tex")

original = source.read_text(encoding="utf-8")

begin = r"\begin{multicols}{2}"
end = r"\end{multicols}"

prefix, remainder = original.split(begin, 1)
body, suffix = remainder.split(end, 1)

lines = body.splitlines()

with open("chronological-bibliography-corrected-v11.tsv",
          encoding="utf-8") as f:
    rows = list(csv.DictReader(f, delimiter="\t"))

groups = [
    json.loads(line)
    for line in Path(
        "chronology/derived/augmented-chronology-v11.jsonl"
    ).read_text(encoding="utf-8").splitlines()
    if line.strip()
]

targets = [
    "Abstraction as Reduction: Philosophical Version",
    "The Geometry of Spherepop A Recursive Geometry of Coherence",
    "Spherepop Calculus: A Formal Framework",
    "The Eight-Letter Keyboard: Finger-Channel Invariance",
    "Yarncrawler in Action",
]


def normalize(s):
    s = s.replace("’", "'")
    s = s.replace("–", "-").replace("—", "-")
    s = s.replace("---", "-").replace("--", "-")
    s = s.replace(r"\&", "&")
    s = s.replace(r"\%", "%")
    s = s.replace(r"\_", "_")
    return " ".join(s.split())


def entry_title(line):
    m = re.fullmatch(r"\\entry\{(.*)\}", line.strip())
    return normalize(m.group(1)) if m else None


def entry_count(lines):
    return sum(
        line.startswith(r"\entry{")
        for line in lines
    )


count = entry_count(lines)
assert count == 1440, count

pending = []

for target in targets:
    matches = [
        g for g in groups
        if g.get("authorial_date_correction")
        and g["title"].startswith(target)
    ]

    assert len(matches) == 1, target

    g = matches[0]
    title = g["title"]
    old = g.get("title_before_correction", title)

    matches = [
        i for i, line in enumerate(lines)
        if entry_title(line) in (
            normalize(old), normalize(title)
        )
    ]

    assert len(matches) == 1, (old, matches)

    line = lines.pop(matches[0])

    if old != title:
        line = r"\entry{" + title + "}"

    pending.append((g, line))

pending.sort(key=lambda pair: (
    pair[0]["chronological_start"],
    pair[0]["title"].casefold()
))

for g, line in pending:
    d = g["chronological_start"]
    year = d[:4]
    month = calendar.month_name[int(d[5:7])]

    year_header = r"\yearhead{" + year + "}"
    month_header = r"\monthhead{" + month + "}"

    y = lines.index(year_header)

    year_end = next(
        (i for i in range(y + 1, len(lines))
         if lines[i].startswith(r"\yearhead{")),
        len(lines)
    )

    m = lines.index(month_header, y + 1, year_end)

    month_end = next(
        (i for i in range(m + 1, year_end)
         if lines[i].startswith(r"\monthhead{")),
        year_end
    )

    positions = [
        i for i, r in enumerate(rows)
        if r["title"] == g["title"]
    ]

    assert len(positions) == 1, g["title"]

    preceding = {
        normalize(r["title"])
        for r in rows[:positions[0]]
    }

    anchors = [
        i for i in range(m + 1, month_end)
        if entry_title(lines[i]) in preceding
    ]

    insertion = anchors[-1] + 1 if anchors else m + 1

    lines.insert(insertion, line)

    print(f"{d}: {g['title']}")

assert entry_count(lines) == count

result = prefix + begin + "\n".join(lines) + "\n" + end + suffix

output.write_text(result, encoding="utf-8")

assert result.split(end, 1)[1] == suffix
assert result.split(begin, 1)[0] == prefix

print(f"Preserved {count} catalogue entries")
print(f"Wrote {output}")
