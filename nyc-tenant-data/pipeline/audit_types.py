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
