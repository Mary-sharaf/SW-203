"""Letter-grade scale shared by prerequisite checks (FR-02) and GPA (FR-05)."""
from types import MappingProxyType
from typing import Mapping

from models.csv_store import DataSourceError

# 4.0 scale. Read-only so no module can change it by mistake.
GRADE_POINTS: Mapping[str, float] = MappingProxyType(
    {
        "A": 4.0,
        "A-": 3.7,
        "B+": 3.3,
        "B": 3.0,
        "B-": 2.7,
        "C+": 2.3,
        "C": 2.0,
        "C-": 1.7,
        "D+": 1.3,
        "D": 1.0,
        "F": 0.0,
    }
)


def is_known_grade(grade: str) -> bool:
    """True when the grade is on the scale (any letter case). Never raises."""
    return (grade or "").strip().upper() in GRADE_POINTS


def normalize_grade(grade: str) -> str:
    """Return the grade in upper case, or raise DataSourceError if it is not on the scale."""
    normalized = (grade or "").strip().upper()
    if normalized not in GRADE_POINTS:
        raise DataSourceError("Unknown letter grade: " + repr(grade))
    return normalized


def grade_points(grade: str) -> float:
    return GRADE_POINTS[normalize_grade(grade)]


def meets_minimum(grade: str, minimum: str) -> bool:
    """True when the grade is equal to or better than the minimum grade."""
    return grade_points(grade) >= grade_points(minimum)
