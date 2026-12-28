# ExtractCheck

[![ci](https://github.com/St-Gonne/extractcheck/actions/workflows/ci.yml/badge.svg)](https://github.com/St-Gonne/extractcheck/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

> Check what extraction lost before you trust what retrieval found.

ExtractCheck is a small offline benchmark for document extraction. It creates
synthetic spreadsheets, slides, PDFs and Word files, then checks which source
structures survive extraction and whether each result still points to its source.

It does not rank every parser. Use it to test a parser before you build search
or RAG on top of that parser's output.

## Try it

Python 3.11 or newer is required. The structural checks have no runtime dependencies.

```bash
git clone https://github.com/St-Gonne/extractcheck.git
cd extractcheck
python -m venv .venv
. .venv/bin/activate
python -m pip install .
extractcheck synthetic --output ./example-output
```

A passing run prints:

```json
{"all_passed": true, "network_attempts": 0, "report_sha256": "..."}
```

The command creates four synthetic documents and a hash-only report. Use a fresh
output directory for every run. To check reproducibility, run
`extractcheck synthetic --output ./second-output` and compare the two
`report.json` files byte for byte. Existing reports are protected.

Both commands print JSON and exit with status 1 if a completed report
contains a failed check. A passing report exits with status 0.

## Did the numbers survive?

A spreadsheet can keep all its rows while a reading of `1.2e-7` turns into
zero. In one proposed converter change, nine checks improved and four small
readings became zero. A higher total score would have hidden the regression.

Run 56 labelled checks across eight generated Excel, Word, PowerPoint and PDF
files. Install the optional readers in the virtual environment above.

```bash
python -m pip install ".[markitdown]"
extractcheck fidelity --output ./fidelity-control
extractcheck fidelity --adapter markitdown --output ./fidelity-before
```

The first run checks the source fixtures. The second tests MarkItDown and
returns exit code 1 if any values fail. Review `fidelity-before/fidelity.json`.
After changing the converter, compare with that reviewed baseline.

```bash
extractcheck fidelity --adapter markitdown --baseline ./fidelity-before/fidelity.json --output ./fidelity-after
```

New regressions or changed failures fail the comparison even if other cases
improve. See [the cases, measured results and scoring rules](docs/fidelity.md).

## See an adapter comparison

Version 0.2 adds a small reference adapter. It reads the synthetic files,
emits normalized units with typed locators, and compares them with a separate
structure census.

```bash
extractcheck compare --output ./comparison-output
```

Open `comparison-output/comparison.json` to see the expected and recovered
counts for sheets, cells, formulas, tables, charts, slides, shapes, pages and
paragraphs.

The reference adapter is an example, not a parser recommendation. It and the
census use separate code paths. Neither sees private files, and neither writes
an index or graph.

Try the [formula-loss exercise](docs/openpyxl-demo.md) to see what a cell-count check misses in openpyxl.
See [when text looks like a missing value](docs/xlsx-text.md) for a separate MarkItDown example.
Both modes recover the same five cell coordinates, but only one retains the
formula. It uses a generated workbook and optional dependencies.

## What it checks

| Format | Structural checks |
| --- | --- |
| Spreadsheet | sheets, cells, formulas, tables, charts and cell coordinates |
| Presentation | slides, shapes, tables, charts and slide locators |
| PDF | page objects and page locators |
| Word | paragraphs, tables and document structure |

ExtractCheck also checks source identity, output confinement, deterministic
reports, Python network attempts and resource limits. Its controller accepts
opaque manifest fields and requires an explicit resume after a crash. On POSIX
systems it sets owner-only output modes. On Windows, use an output folder whose
ACL already limits access to your account.

## Why I built it

I had years of work spread across spreadsheets, slides, PDFs, email and notes.
Search helped only when I remembered the right filename or phrase.

I first thought I needed a better index. The extraction tests changed my mind.
If a parser drops a formula, flattens a table or loses the source location, an
index cannot restore it. It can only search the damaged result.

I designed the problem, safeguards, evaluation method and acceptance gates.
OpenAI Codex implemented the core under my direction. For the
[fidelity suite](https://github.com/St-Gonne/extractcheck/pull/10), Codex
wrote the fixture generators and checks, ran the parser comparisons and
recorded the failures. I decide which problems to investigate next.
[amroquqa99-art](https://github.com/St-Gonne/extractcheck/commit/5280a6651904661405dc9ec12ef3a77ed2db8aab) contributed
the missing-cache case for the openpyxl exercise.

This public repository contains generated documents only. It contains no
private source files, private benchmark results or archive data.

## Bring another extractor

An adapter turns parser output into units checked by
`extractcheck.contracts.validate_unit`. Store the parser's original output
separately. Compare both forms with an independent source census. Do not let
the parser grade its own work.

The bundled implementation is in
[`reference_adapter.py`](src/extractcheck/reference_adapter.py). Its comparison
runner is in [`compare.py`](src/extractcheck/compare.py).

The restartable controller accepts opaque manifest fields only:

```python
from pathlib import Path
from extractcheck.runner import RunBudget, RunController, WorkerResult

items = [{
    "sample_id": "SYN-001",
    "format": "pdf",
    "source_kind": "synthetic",
    "source_sha256": "a" * 64,
    "source_size_bytes": 10,
}]

controller = RunController(
    Path("./local-runtime"),
    "candidate-run",
    items,
    budget=RunBudget(max_item_output_bytes=64 * 1024 * 1024),
)

def worker(item, context):
    context.write_json("result.json", {"sample_id": item["sample_id"]})
    return WorkerResult(units=1)

controller.run(worker)
```

The controller rejects manifest keys that may contain paths, message fields,
document content, values, tokens or email data.

## Limits

- The Python socket guard is not an operating-system network sandbox.
- The structural PDF check counts pages. Fidelity checks simple labelled text only.
- The in-process controller cannot kill a parser that hangs. Supervise third-party
  parsers in a separate process.
- The package is not a hardened hostile-document parser.
- Synthetic success does not prove that a parser will work on another corpus.
- Passing extraction tests does not prove that search or RAG works well.

Read the [methodology](docs/methodology.md), [threat model](docs/threat-model.md),
[result guide](docs/interpreting-results.md), and [public decision and failure
record](docs/public-decision-and-failure-record.md).

## Contribute

A useful first contribution is a small synthetic document that exposes a missed
structure, paired with its expected source locator. An independent run report
also helps: use the [benchmark-result form](https://github.com/St-Gonne/extractcheck/issues/new?template=benchmark-result.yml)
and say what passed, failed or was not checked.


Send focused bug reports, synthetic failure cases or adapter improvements. Do
not attach private documents or extracted private content. Read
[CONTRIBUTING.md](CONTRIBUTING.md) and the [security policy](SECURITY.md) first.

For local checks:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m extractcheck.cli synthetic --output ./example-output
PYTHONPATH=src python -m extractcheck.cli compare --output ./comparison-output
git archive --format=tar --output=../extractcheck-release.tar HEAD
mkdir ../extractcheck-release
python -m tarfile -e ../extractcheck-release.tar ../extractcheck-release
python tools/audit_release.py --release --root ../extractcheck-release
```

The release-audit commands use a fresh sibling directory and check committed
files. The audit intentionally rejects `.git` and generated output folders, so
running it directly against your working checkout will fail. Use an unused
archive path and directory for each audit.

Apache-2.0 licensed. Sharan Tulsiani designed and stewards the project. Codex
wrote the core implementation under his direction. See the credits above.
