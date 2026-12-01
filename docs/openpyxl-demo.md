# A five-cell check that missed a formula

Imagine you're reviewing a workbook and need to explain how a number was
calculated. A simple first check is whether every nonempty cell came through
at the right address.

Try that check on this generated workbook. It has five nonempty cells. One is
a calculated result. Before you run the comparison, predict whether checking
the row and column addresses as well as the count will catch the lost formula.

## Run the comparison

On a fresh macOS checkout with Python 3.14, creating the environment,
installing the demo and getting both B2 results took 13 seconds. Allow a
few extra minutes to read the results and try the change yourself.

With Git and Python 3.11 or newer installed:

```sh
git clone https://github.com/St-Gonne/extractcheck.git
cd extractcheck
python -m venv .venv
```

Activate the environment (`. .venv/bin/activate` on macOS/Linux or
`.venv\Scripts\Activate.ps1` in PowerShell), then run:

```sh
python -m pip install ".[demo]"
python tools/demo_openpyxl.py --output openpyxl-demo-output
```

Use a new output directory for each run. Open
`openpyxl-demo-output/comparison.json` and compare the two readings of the
same workbook.

| Check | Cached values (`data_only=True`) | Formulas (`data_only=False`) |
| --- | --- | --- |
| Nonempty cells | 5 | 5 |
| Cell addresses | Same five | Same five |
| Formula cells | 0 | 1 |
| Formula addresses | None | Sheet index 0, cell B2 |

The first pass gets a usable value at `Example!B2`: the saved number `6`.
The second gets the expression `=A2*2`. At the same address and with the same
cell count, those are different answers to an audit question. The report now
shows the exact location in `formula_locators_missing_in_cached_values`.
The report uses zero-based sheet indices, so index 0 is the first sheet.

## Try the change yourself

After running the comparison, run this in a Python shell with `data_only=True`,
then change it to `False` and run it again. What changes in B2?

```python
from openpyxl import load_workbook

workbook = load_workbook("openpyxl-demo-output/synthetic.xlsx", data_only=True)
try:
    cell = workbook["Example"]["B2"]
    print(cell.coordinate, cell.value, cell.data_type)
finally:
    workbook.close()
```

The first run prints `B2 6 n`. The second prints `B2 =A2*2 f`. If you need to
explain the calculation, check that the formula is present at B2 as well as
checking workbook coverage.

## Give Codex the same check

Open the checkout in Codex and use this prompt after generating the report.

> Inspect `openpyxl-demo-output/comparison.json` and reproduce both readings
> of the generated workbook. Show me what the cell-count and address checks
> pass and what each reading returns at `Example!B2`. Add a test for a
> review workflow that requires formula evidence at B2. Prove that the
> formula reading passes the check and the cached-value reading fails it.
> Run the test and show me the output and the diff. Use only the generated
> workbook.

Before keeping the diff, check that the test would catch a formula missing
at B2 even if the cell is still present and the overall cell count matches.

To share your result, submit the two output lines or a synthetic
counterexample through the [benchmark result form](https://github.com/St-Gonne/extractcheck/issues/new?template=benchmark-result.yml).

## Try a formula with no saved result

Generate the same workbook with just the cached value removed from B2:

```sh
python tools/demo_openpyxl.py --omit-formula-cache --output openpyxl-uncached-output
```

The source census still counts five cells and one formula. Formula mode
returns all five cells, including the formula at B2. Cached-value mode
returns four cells: B2 is absent from its list of locators. In the original
fixture B2 survives at the same address with its saved value of 6.

## What the result covers

ExtractCheck generates the OOXML fixture without openpyxl. Its separate
source census counts the cell and formula nodes. Both openpyxl runs validate each
extracted cell against the same contract. The deterministic report records
counts, coordinates and source identity. The command generates its own input
and uses the project's Python network guard.

This exercise covers one generated workbook. Cached-value mode reads the saved
result. The comparison checks whether the formula survives extraction.
Verifying that the saved result is current or correct would require a separate
check. The core package remains dependency-free.

[openpyxl loading options](https://openpyxl.readthedocs.io/en/stable/api/openpyxl.reader.excel.html)
