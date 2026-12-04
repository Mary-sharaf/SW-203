"""Shared helper for reading and writing the CSV data files."""
import csv
import os
from typing import Dict, List, Optional


class DataSourceError(Exception):
    """A data file is missing, unreadable or contains invalid values (SRS GR-1)."""


def read_rows(data_dir: str, file_name: str) -> List[Dict[str, str]]:
    """Return every row of a CSV file as a dict keyed by the header names."""
    path = os.path.join(data_dir, file_name)
    try:
        with open(path, newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))
    except (OSError, csv.Error, UnicodeDecodeError) as error:
        raise DataSourceError("Could not read " + file_name) from error


def write_rows(
    data_dir: str, file_name: str, fieldnames: List[str], rows: List[Dict[str, str]]
) -> None:
    """Replace a CSV file with the given rows.

    The rows go to a temporary file first, which then replaces the old file in one step,
    so a failed write never leaves a half-written file behind.
    """
    path = os.path.join(data_dir, file_name)
    temp_path = path + ".tmp"
    try:
        with open(temp_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temp_path, path)
    except (OSError, csv.Error) as error:
        raise DataSourceError("Could not write " + file_name) from error


def append_row(
    data_dir: str, file_name: str, fieldnames: List[str], row: Dict[str, str]
) -> None:
    """Add one row at the end of a CSV file. The file and its header are created if missing."""
    path = os.path.join(data_dir, file_name)
    try:
        is_new = not os.path.exists(path) or os.path.getsize(path) == 0
        with open(path, "a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            if is_new:
                writer.writeheader()
            writer.writerow(row)
    except (OSError, csv.Error) as error:
        raise DataSourceError("Could not write " + file_name) from error


def to_int(value: str, field: str) -> int:
    """Convert a required whole-number value, or raise DataSourceError."""
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise DataSourceError("Invalid value for " + field + ": " + repr(value)) from error


def to_optional_int(value: Optional[str], field: str) -> Optional[int]:
    """Convert an optional whole number. An empty cell means not recorded (None)."""
    if value is None or value.strip() == "":
        return None
    return to_int(value, field)


def to_required_text(value: Optional[str], field: str) -> str:
    """Return the stripped text, or raise DataSourceError when the cell is empty or missing."""
    if value is None or value.strip() == "":
        raise DataSourceError("Missing value for " + field)
    return value.strip()


def to_optional_text(value: Optional[str]) -> Optional[str]:
    """Return the stripped text, or None when the cell is empty (not recorded)."""
    if value is None or value.strip() == "":
        return None
    return value.strip()
