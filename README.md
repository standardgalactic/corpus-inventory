# Corpus Inventory

Provenance, inventory, and consolidation records for the
Flyxion research corpus.

This repository preserves dated corpus measurements,
content hashes, remote repository inventories, import
records, and exclusion decisions.

The primary research corpus is maintained separately
in flyxion-corpus.

## Initial inventory

December 9, 2026:

- 4,915 LaTeX files
- 3,878 distinct file contents
- 1,851 standalone document candidates
- 1,459 explicitly attributed manuscripts
- 1,337 distinct title-abstract pairs
- 1,214 distinct cleaned titles
- 1,026 records containing abstracts
- 216,635 abstract words

Exact content identity does not imply work identity.
Absence of explicit attribution does not establish
external authorship.

Author: Flyxion

### Recovered Lambiscopolix publication history

The original userland repository was recovered from the
local archive at `~/backup-userland`.

The commit `f3111fb`, dated December 10, 2025, and titled
"Lambiscopolix Papers", introduced 19 PDF documents and
8 LaTeX sources, comprising 27 publication artifacts
and 7,917 inserted lines of LaTeX.

The publication constitutes an author-confirmed collection
intended for eventual assembly into an extended composite
literary work.

Eleven PDF documents have no corresponding LaTeX source
in the publication commit. Their compiled representations
are therefore independently important to corpus preservation.

The original repository history is retained separately
from the subsequently repurposed userland repository.

Publication artifact identity is established through
historical Git blobs and SHA-256 content hashes.

## Historical Identity and Lexical Concordance

Exact artifact identity, textual similarity, titular correspondence,
intellectual identity, and historical continuity are distinct relations.

The corpus-engine reconciliation experiment identified three instructive
cases:

| Case | Word-fivegram Jaccard | Interpretation |
|---|---:|---|
| Automap specification | 0.00% | Developmental continuity |
| Eloi treatises | 2.32% | Probable independent compositions |
| Watermarked authorship essay | 24.54% | Known representational transformation |

In the watermark case, 98.2075% positional character identity was
preserved despite substantial attenuation of lexical concordance.

Consequently, neither identical titles nor low lexical overlap can
independently establish whether two artifacts constitute the same work.

Archival adjudication must distinguish manuscript revisions,
translations, adaptations, supporting components, composite works,
independent compositions, and deliberate representational transformations.

Historical records and original artifacts remain preserved while
proposed corrections are recorded in separate adjudication overlays.
Candidate discovery does not itself authorize chronological admission,
record separation, or source replacement.

See [Corpus Engine](https://github.com/standardgalactic/corpus-engine)
for the quantitative reconciliation experiments and
[Syntropy](https://github.com/standardgalactic/syntropy)
for the original watermark case.
