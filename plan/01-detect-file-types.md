# Step 01 — Detect File Types by Magic Bytes

## Goal
Confirm which files in `raw/html/` are actually PDFs mis-saved with the wrong extension. Create the `pipeline/` directory and write the type detection function.

## Context
~25 of the 35 files in `raw/html/` start with `%PDF-1.4` binary headers. The collect.py script saved them with `.html` extensions because that's what the server returned. Every downstream parser must detect by magic bytes, not file extension.

## Prerequisites
- None. This is the first step.

## Instructions

### 1. Create the pipeline directory

```
nyc-tenant-data/pipeline/
```

Create `nyc-tenant-data/pipeline/__init__.py` (empty file).

### 2. Create `nyc-tenant-data/pipeline/detect.py`

```python
from pathlib import Path
from typing import Literal

def detect_file_type(path: Path) -> Literal["pdf", "html", "csv"]:
    """Detect actual file type by content, ignoring file extension."""
    header = path.read_bytes()[:4]
    if header == b"%PDF":
        return "pdf"
    ext = path.suffix.lower()
    if ext == ".csv":
        return "csv"
    return "html"
```

### 3. Create `nyc-tenant-data/pipeline/audit_types.py`

This script scans all raw files and reports actual vs declared type:

```python
from pathlib import Path
from detect import detect_file_type

RAW_DIR = Path(__file__).parent.parent / "raw"

results = {"html_is_pdf": [], "html_is_html": [], "pdf_is_pdf": [], "csv_is_csv": []}

for folder in ["html", "pdf", "csv"]:
    folder_path = RAW_DIR / folder
    for f in sorted(folder_path.iterdir()):
        if f.suffix == ".yml" or f.name.startswith("."):
            continue
        actual = detect_file_type(f)
        declared = folder
        if actual == "pdf" and declared == "html":
            results["html_is_pdf"].append(f.name)
        elif actual == "html" and declared == "html":
            results["html_is_html"].append(f.name)
        elif actual == "pdf" and declared == "pdf":
            results["pdf_is_pdf"].append(f.name)
        elif actual == "csv" and declared == "csv":
            results["csv_is_csv"].append(f.name)

print(f"\n=== FILES IN raw/html/ THAT ARE ACTUALLY PDFs ({len(results['html_is_pdf'])} files) ===")
for name in results["html_is_pdf"]:
    print(f"  {name}")

print(f"\n=== FILES IN raw/html/ THAT ARE TRUE HTML ({len(results['html_is_html'])} files) ===")
for name in results["html_is_html"]:
    print(f"  {name}")

print(f"\n=== TRUE PDFs IN raw/pdf/ ({len(results['pdf_is_pdf'])} files) ===")
for name in results["pdf_is_pdf"]:
    print(f"  {name}")

print(f"\n=== CSVs IN raw/csv/ ({len(results['csv_is_csv'])} files) ===")
for name in results["csv_is_csv"]:
    print(f"  {name}")
```

### 4. Run the audit

```bash
cd nyc-tenant-data/pipeline
python audit_types.py
```

## Verify Before Moving On

- [ ] `pipeline/` directory exists with `__init__.py` and `detect.py`
- [ ] `audit_types.py` runs without errors
- [ ] Output shows 20–25 files under "FILES IN raw/html/ THAT ARE ACTUALLY PDFs"
- [ ] HCR fact sheets (1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 16, 17, 18, 19, 21, 22, 24, 28, 38) all appear in the PDF list
- [ ] `ny_ag_tenants_rights_guide.html` appears in the true HTML list
- [ ] Save the output — you'll reference the exact lists in step 04

## Next Step
→ `02-schema-and-db-init.md`
