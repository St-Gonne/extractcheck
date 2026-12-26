# Does a converter fix one cell and damage another?

A region code can disappear when a spreadsheet reader treats `NA` as missing.
Keeping the text can also change the type of the whole column. In three
proposed changes we tested, small positive and negative readings then rendered
as zero. We want a release check that catches both kinds of loss.

## What this adds

[OmniDocBench](https://github.com/opendatalab/OmniDocBench) evaluates document
parsing with metrics including text edit distance and table similarity.
[Docling Eval](https://github.com/docling-project/docling-eval) provides evaluation
pipelines and metrics. [BizDocBench](https://github.com/DocSlicer/BizDocBench)
compares parsers on business documents across six dimensions.

ExtractCheck asks a narrower question. Which specific labelled values changed
when you replaced a parser or changed a setting? A single sign error can fail
a run even when nine other cells improve. All inputs are generated in memory.
There is no dataset download or model API.

## Run it

From a checkout in a fresh Python 3.11+ environment, install `python -m pip
install ".[native]"` for the source controls, or install both lanes together.

```sh
python -m pip install ".[markitdown]"
extractcheck fidelity --output fidelity-control
extractcheck fidelity --adapter markitdown --output fidelity-before
```

The second command can exit 1 with a complete report. Review the failures
before accepting the report as a baseline. Change the converter in an isolated
environment, keeping fixture dependencies fixed, then run the comparison.

```sh
extractcheck fidelity --adapter markitdown --baseline fidelity-before/fidelity.json --output fidelity-after
```

- Without a baseline, exit 0 requires every check to pass.
- With a baseline, exit 0 permits existing unchanged failures. A new failure,
  a changed failing output or a detected network attempt returns 1.
  Improvements never offset regressions. Inspect `all_passed` separately from
  the CLI's `gate_passed`.
- Exit 2 indicates invalid arguments, a rejected baseline or an incomplete
  run. Use fresh output directories. Only use trusted, reviewed baselines.
  The digest detects accidental changes. It does not authenticate the author.
- The adapter, suite, source hashes and case keys must match. Regenerate a
  baseline deliberately if a fixture dependency changes the source bytes.

## Eight small files, 56 checks

| Generated source | Checks | What to look for |
| --- | ---: | --- |
| tokens.xlsx | 10 | Text, Excel errors, blanks and a normal string with distinct row labels |
| codes.xlsx | 3 | Leading zeros and a phone prefix |
| blank.xlsx | 4 | Two signed small readings and a true zero beside an empty cell |
| region.xlsx | 4 | Same numbers beside the text NA |
| amounts.xlsx | 5 | Debit and credit signs, decimal precision, cached formula results including zero |
| table.docx | 10 | Labelled values in a Word table |
| slide.pptx | 10 | Same cases inside a slide table |
| page.pdf | 10 | Same cases as selectable text on one page |

The [case definitions](../src/extractcheck/probes.py) specify what to expect.
The source control reads documents with openpyxl, python-docx, python-pptx
and pypdf before testing MarkItDown. A failed control stops the run.
Some writers and controls share libraries. Passing the controls is a fixture
sanity check, not an independent parser ranking.

Each report entry gives the source location, case type, verdict and a hash of
the observed values. For example, `blank.xlsx/negative` is Probe!B4. The sheet,
table, row, column and block indexes are zero-based. Page and slide numbers
start at one. Locations come from the fixture. We associate output by unique
label and make no claim that the converter supplied a native coordinate.

Exact decimal comparisons accept equivalent scientific notation. Text checks
are case-sensitive after trimming layout whitespace. A missing or duplicated
label fails even if the right value occurs elsewhere. An empty string must have
a labelled row. Cached answers are compared without evaluating formulas.
A visible error code can pass without proving that the output retained the
Excel cell type. These cases do not score arbitrary Markdown, extra unrelated
rows, reading order, layout, OCR, images or general document accuracy.

## Worked comparison, 26 December 2026

Python 3.11, pandas 3.1.2 and openpyxl 3.1.5. Each row below applies only
the XLSX converter diff from the linked proposal to Microsoft MarkItDown
[3ad018d](https://github.com/microsoft/markitdown/commit/3ad018d).
We ran each separately with the same eight generated files. Source overlays
may share the installed distribution version, so record the revision alongside
the report when testing a patch.

| Converter | Passed | Fixed | Newly failed |
| --- | ---: | ---: | ---: |
| Base and released 0.1.10, each | 41/56 | — | — |
| [3152](https://github.com/microsoft/markitdown/pull/3152) 6baf746c, [2824](https://github.com/microsoft/markitdown/pull/2824) c1e0b05b, [2922](https://github.com/microsoft/markitdown/pull/2922) 0fb46c68, each | 46/56 | 9 | 4 |
| [2708](https://github.com/microsoft/markitdown/pull/2708) db8286f0 and [3109](https://github.com/microsoft/markitdown/pull/3109) 82415160, each | 44/56 | 3 | 0 |
| [2533](https://github.com/microsoft/markitdown/pull/2533) d362f081 and [2634](https://github.com/microsoft/markitdown/pull/2634) 370e8e2e, each | 42/56 | 1 | 0 |

The four new failures were the two signed readings in both blank.xlsx and
region.xlsx. [Upstream test proposal](https://github.com/microsoft/markitdown/pull/3154).
All 30 non-Excel cases passed in these runs. The sample intentionally stresses
spreadsheet edge cases. The totals do not estimate a real-world error rate.

## Extending the suite

Add an invented labelled case, its expected type and a control that would catch
a plausible wrong result. Keep labels unique within a file. Test a good and
a damaged result with the same row count. Update the expected check count,
review baseline changes and run the full suite. No private documents,
third-party parser logs or raw extracted text belong in the repository.
