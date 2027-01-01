"""Read a class list (names and registration numbers) from a CSV or Excel file."""
import csv
import io
import re

NUMBER = re.compile(r"[a-z0-9_/.-]{3,30}")


def _rows(upload):
    data = upload.read()
    if upload.filename.lower().endswith(".xlsx"):
        from openpyxl import load_workbook
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet = next(s for s in book.worksheets if s.sheet_state == "visible")
        cells = sheet.iter_rows(max_row=2000, max_col=30, values_only=True)
    else:
        cells = csv.reader(io.StringIO(data.decode("utf-8-sig")))
    return [[" ".join(str(c).split()) if c is not None else "" for c in row] for row in cells]


def _number(cell):
    value = cell.lower()
    return value if NUMBER.fullmatch(value) and re.search(r"\d", value) else ""


def _name(cell):
    if not re.search(r"[^\W\d_]", cell) or re.search(r"\d", cell):
        return ""
    return cell.title() if cell.isupper() or cell.islower() else cell


def _columns(rows):
    """Find a heading row that names the registration and name columns."""
    for index, row in enumerate(rows[:30]):
        number = next((i for i, c in enumerate(row) if re.search(r"reg|roll", c, re.I)), None)
        name = next((i for i, c in enumerate(row) if i != number and re.search("name", c, re.I)), None)
        if number is not None and name is not None:
            return index + 1, number, name
    return None


def read_roster(upload):
    """Return (students, error), where students is a list of (name, registration number)."""
    try:
        rows = _rows(upload)
    except Exception:  # a broken or renamed file can fail in many ways inside the Excel reader
        return [], "The file could not be read. Upload an Excel (.xlsx) or CSV UTF-8 file."
    found, columns = [], _columns(rows)
    if columns:
        start, number_at, name_at = columns
        for row in rows[start:]:
            if max(number_at, name_at) < len(row):
                number, name = _number(row[number_at]), _name(row[name_at])
                if number and name:
                    found.append((name, number))
    else:
        for row in rows:
            at = next((i for i, c in enumerate(row) if _number(c) and re.search(r"[a-z-]", c, re.I)), None)
            if at is None:
                continue
            name = next((_name(c) for i, c in enumerate(row) if i != at and _name(c)), "")
            if name:
                found.append((name, _number(row[at])))
    if not found:
        return [], "No students found. The file needs a name column and a registration number column."
    return found, None
