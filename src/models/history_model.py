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
    grade: str  # always on the grade scale


@dataclass(frozen=True)
class HistoryRecord:
    """A history row as recorded. The grade is not checked against the scale yet."""

    student_id: int
    course_id: int
    term_id: int
    grade: str


class HistoryModel:
    """Reads completed_courses.csv. It never changes it (SRS GR-3)."""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir

    def records(self, student_id: int) -> List[HistoryRecord]:
        """The student's history rows as recorded, so callers can report a bad grade per record."""
        records = []
        try:
            for row in read_rows(self._data_dir, "completed_courses.csv"):
                if to_int(row["student_id"], "student_id") != student_id:
                    continue
                records.append(
                    HistoryRecord(
                        student_id=student_id,
                        course_id=to_int(row["course_id"], "course_id"),
                        term_id=to_int(row["term_id"], "term_id"),
                        grade=(row["grade"] or "").strip().upper(),
                    )
                )
        except KeyError as error:
            raise DataSourceError("completed_courses.csv is missing a column") from error
        return records

    def completed_courses(self, student_id: int) -> List[CompletedCourse]:
        """All completed courses of one student. Raises DataSourceError for a grade off the scale."""
        return [
            CompletedCourse(
                student_id=record.student_id,
                course_id=record.course_id,
                term_id=record.term_id,
                grade=normalize_grade(record.grade),
            )
            for record in self.records(student_id)
        ]
