"""Checks that the CSV seed files have the agreed columns and consistent references."""
import csv
import os
from typing import Dict, List, Set

import pytest

DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"
)

EXPECTED_COLUMNS = {
    "terms.csv": ["term_id", "name", "start_date", "end_date", "status"],
    "courses.csv": ["course_id", "code", "name", "credit_hours"],
    "sections.csv": [
        "section_id", "course_id", "term_id", "section_number",
        "max_capacity", "enrolled_count", "status",
    ],
    "meeting_times.csv": ["meeting_id", "section_id", "day_of_week", "start_time", "end_time"],
    "prerequisites.csv": ["course_id", "prerequisite_course_id", "min_grade"],
    "completed_courses.csv": ["student_id", "course_id", "term_id", "grade"],
}


def read_rows(file_name: str) -> List[Dict[str, str]]:
    with open(os.path.join(DATA_DIR, file_name), newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def column_values(file_name: str, column: str) -> Set[str]:
    return {row[column] for row in read_rows(file_name)}


@pytest.mark.parametrize("file_name, columns", EXPECTED_COLUMNS.items())
def test_file_has_expected_columns(file_name: str, columns: List[str]) -> None:
    with open(os.path.join(DATA_DIR, file_name), newline="", encoding="utf-8") as handle:
        header = next(csv.reader(handle))

    assert header == columns


@pytest.mark.parametrize(
    "file_name, column, target_file, target_column",
    [
        ("sections.csv", "course_id", "courses.csv", "course_id"),
        ("sections.csv", "term_id", "terms.csv", "term_id"),
        ("meeting_times.csv", "section_id", "sections.csv", "section_id"),
        ("prerequisites.csv", "course_id", "courses.csv", "course_id"),
        ("prerequisites.csv", "prerequisite_course_id", "courses.csv", "course_id"),
        ("completed_courses.csv", "course_id", "courses.csv", "course_id"),
        ("completed_courses.csv", "term_id", "terms.csv", "term_id"),
    ],
)
def test_references_point_to_existing_rows(
    file_name: str, column: str, target_file: str, target_column: str
) -> None:
    missing = column_values(file_name, column) - column_values(target_file, target_column)

    assert missing == set()


@pytest.mark.parametrize(
    "file_name, key",
    [
        ("terms.csv", "term_id"),
        ("courses.csv", "course_id"),
        ("courses.csv", "code"),
        ("sections.csv", "section_id"),
        ("meeting_times.csv", "meeting_id"),
    ],
)
def test_keys_are_unique(file_name: str, key: str) -> None:
    values = [row[key] for row in read_rows(file_name)]

    assert len(values) == len(set(values))


def test_recorded_meeting_times_start_before_they_end() -> None:
    for row in read_rows("meeting_times.csv"):
        if row["start_time"] and row["end_time"]:
            assert row["start_time"] < row["end_time"], row["meeting_id"]
