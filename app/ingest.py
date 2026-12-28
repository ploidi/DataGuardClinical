"""Read bounded, values-only CSV and Excel tables."""
import csv
import io
from datetime import date, datetime, time
from pathlib import PurePath
from zipfile import ZipFile

import pandas as pd
from openpyxl import load_workbook

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000
MAX_COLUMNS = 64
MAX_CELL = 512
MAX_EXPANDED = 25 * 1024 * 1024


class InputError(ValueError):
    pass


def csv_rows(raw):
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    yield from reader


def excel_rows(raw):
    with ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 128 or sum(item.file_size for item in entries) > MAX_EXPANDED:
            raise InputError("The workbook exceeds the expanded size limit.")
        if any(item.flag_bits & 1 or item.filename.lower().endswith("vbaproject.bin") for item in entries):
            raise InputError("Encrypted or macro-enabled workbooks are unsupported.")
    workbook = load_workbook(io.BytesIO(raw), read_only=True, keep_links=False)
    try:
        if len(workbook.worksheets) != 1:
            raise InputError("Upload an Excel workbook with exactly one worksheet.")
        sheet = workbook.worksheets[0]
        if (sheet.max_row or 0) > MAX_ROWS + 1 or (sheet.max_column or 0) > MAX_COLUMNS:
            raise InputError("The workbook exceeds the row or column limit.")
        sheet.reset_dimensions()
        # Bound parser dimensions even if the worksheet declares inaccurate dimensions.
        for row in sheet.iter_rows(max_col=MAX_COLUMNS + 1):
            if any(cell.data_type in {"f", "e"} for cell in row):
                raise InputError("Excel formulas and error cells are unsupported. Export values only.")
            values = [cell.value for cell in row]
            while values and values[-1] is None:
                values.pop()
            yield values
    finally:
        workbook.close()


def cell_text(value):
    if value is None:
        return ""
    if isinstance(value, datetime) and value.time() == time():
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def read_table(raw, filename):
    if not raw or len(raw) > MAX_BYTES:
        raise InputError("Provide a non-empty file of at most 5 MiB.")
    extension = PurePath(filename).suffix.lower()
    if extension not in {".csv", ".xlsx"}:
        raise InputError("Only .csv and .xlsx files are supported.")
    source = csv_rows(raw) if extension == ".csv" else excel_rows(raw)
    try:
        header = [cell_text(value).strip() for value in next(source, [])]
        if not header or len(header) > MAX_COLUMNS or any(
            not field or len(field) > 80 or not field.isprintable() for field in header
        ) or len(set(header)) != len(header):
            raise InputError("Column headers must be non-empty, unique and at most 80 characters.")
        records = []
        for number, row in enumerate(source, 1):
            if number > MAX_ROWS or len(row) > len(header):
                raise InputError("The file exceeds the row limit or has columns beyond the header.")
            if extension == ".csv" and len(row) != len(header):
                raise InputError("Each CSV record must match the header width.")
            values = [cell_text(value) for value in row]
            if any(len(value) > MAX_CELL or "\x00" in value for value in values):
                raise InputError("Cells must be at most 512 characters and contain no null bytes.")
            records.append(values + [""] * (len(header) - len(values)))
        if not records:
            raise InputError("Include at least one data record.")
        return pd.DataFrame(records, columns=header, dtype="string")
    except InputError:
        raise
    except Exception as exc:
        raise InputError("The file could not be read as UTF-8 CSV or a valid XLSX workbook.") from exc
    finally:
        source.close()
