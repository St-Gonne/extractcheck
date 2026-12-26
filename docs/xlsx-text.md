# When spreadsheet text looks like a missing value

A status of `NA` might mean North America. What survives conversion if
the sheet also contains an empty cell and a genuine spreadsheet error?

This extends [the two-cell report](https://github.com/microsoft/markitdown/issues/3142)
with [Kamal Mosadegh’s suggested controls](https://github.com/microsoft/markitdown/issues/3142#issuecomment-8071156269).
Use an isolated Python 3.11 environment with `markitdown[xlsx]==0.1.10`,
`openpyxl==3.1.5` and `pandas==3.1.2`. These are optional reproduction
dependencies. The example creates its own temporary workbook.

```python
from openpyxl import Workbook,load_workbook
from markitdown import MarkItDown
from tempfile import TemporaryDirectory
from pathlib import Path
with TemporaryDirectory() as d:
    path = Path(d) / "tokens.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.append(["case", "value"])
    sheet.append(["error", "#N/A"])
    sheet.append(["blank", None])
    for n, token in enumerate(["#N/A","NA","N/A","NULL","null","None","NaN","ordinary"],1):
        sheet.append([f"text{n}", token])
        sheet.cell(sheet.max_row, 2).data_type = "s"
    book.save(path)
    for label, cell in load_workbook(path).active.rows:
        print(label.value, cell.data_type, repr(cell.value))
    print(MarkItDown().convert_local(str(path)).markdown)

    import pandas as pd
    for mode in [True, False]:
        frame = pd.read_excel(path, keep_default_na=mode)
        print(mode, frame["value"].tolist())
```

The reopened workbook distinguishes the Excel error (type `e`) from
literal strings (type `s`) and the empty value. MarkItDown renders all
seven special strings, the error and the blank as `NaN`. Only `ordinary`
survives unambiguously. For literal `NaN`, the visible spelling alone
cannot tell us whether the text survived.

The direct pandas comparison isolates one cause. With default handling
the nine values become missing. With `keep_default_na=False` all seven
strings survive, the blank becomes an empty string and the error is still
missing. Recovering the original error code requires a separate check
while the cell type is available. This experiment tests one workbook
and one release. It does not change the converter or score other parsers.
