"""Shared helper for reading the CSV data files."""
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
