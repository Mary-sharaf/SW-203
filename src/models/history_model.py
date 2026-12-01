"""Model for a student's completed-course history (used by FR-02 and FR-05)."""
from dataclasses import dataclass
from typing import List

from models.csv_store import DataSourceError, read_rows, to_int
from models.grade_scale import normalize_grade


@dataclass(frozen=True)
class CompletedCourse:
    student_id: int
    course_id: int
    term_id: int
    grade: str


class HistoryModel:
    """Reads completed_courses.csv. It never changes it (SRS GR-3)."""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir

    def completed_courses(self, student_id: int) -> List[CompletedCourse]:
        """All recorded completed courses of one student. Empty when none are recorded."""
        records = []
        try:
            for row in read_rows(self._data_dir, "completed_courses.csv"):
                if to_int(row["student_id"], "student_id") != student_id:
                    continue
                records.append(
                    CompletedCourse(
                        student_id=student_id,
                        course_id=to_int(row["course_id"], "course_id"),
                        term_id=to_int(row["term_id"], "term_id"),
                        grade=normalize_grade(row["grade"]),
                    )
                )
        except KeyError as error:
            raise DataSourceError("completed_courses.csv is missing a column") from error
        return records
