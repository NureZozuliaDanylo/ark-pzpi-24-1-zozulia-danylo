"""Reading and writing of CSV files that open correctly in spreadsheet programs."""

import csv
import io
from collections.abc import Iterable, Sequence
from typing import Any

from app.core.errors import ImportFormatError

# The byte order mark tells spreadsheet programs that the text is in UTF-8.
BOM = "\ufeff"
# A text cell that starts with one of these characters would be executed as a formula.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
ESCAPE = "'"


def write_csv(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    buffer = io.StringIO()
    buffer.write(BOM)
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows([_protect(cell) for cell in row] for row in rows)
    return buffer.getvalue()


def read_csv(content: bytes, required_columns: Iterable[str]) -> list[tuple[int, dict[str, str]]]:
    """Return pairs (line number, row); raise ImportFormatError for a damaged file."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ImportFormatError("UTF-8") from error
    reader = csv.DictReader(io.StringIO(text), strict=True)
    missing = set(required_columns) - set(reader.fieldnames or ())
    if missing:
        raise ImportFormatError(", ".join(sorted(missing)))
    try:
        rows = [(reader.line_num, row) for row in reader]
    except csv.Error as error:
        raise ImportFormatError(str(reader.line_num)) from error
    for line, row in rows:
        # Extra cells are collected under the key None, absent cells are None.
        if None in row or None in row.values():
            raise ImportFormatError(str(line))
    return [(line, {name: _unprotect(cell) for name, cell in row.items()}) for line, row in rows]


def _protect(cell: Any) -> Any:
    return ESCAPE + cell if isinstance(cell, str) and cell.startswith(FORMULA_PREFIXES) else cell


def _unprotect(cell: str) -> str:
    return cell[1:] if cell.startswith(ESCAPE) and cell[1:].startswith(FORMULA_PREFIXES) else cell
