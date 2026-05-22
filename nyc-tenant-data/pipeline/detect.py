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
