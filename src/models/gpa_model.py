"""Estimated GPA (FR-05, UC-05).

GPA = sum(grade points x credit hours) / sum(credit hours)

Team rules used here (SRS FR-05 leaves them to team agreement):
- Grade points come from the shared 4.0 scale (models/grade_scale.py).
- Every recorded completed course is eligible. For a repeated course only the latest attempt
  counts; earlier attempts are listed as excluded with the reason.
- The displayed GPA is rounded half-up to 2 decimal places (3.125 -> 3.13).
- If any record is invalid (grade off the scale, credit hours missing or not above 0, unknown
  course or term), no GPA is shown and the invalid records are listed (GR-1).
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional, Sequence, Tuple, Union

from models.course_model import CourseModel
from models.csv_store import DataSourceError, read_rows, to_int
from models.grade_scale import GRADE_POINTS, is_known_grade
from models.history_model import HistoryModel, HistoryRecord

DISPLAY_PLACES = Decimal("0.01")

NO_HISTORY_MESSAGE = "No completed courses are recorded, so a GPA cannot be estimated."
INVALID_RECORDS_MESSAGE = (
    "GPA cannot be calculated because some completed-course records are missing or invalid."
)


@dataclass(frozen=True)
class GpaCourse:
    code: str
    name: str
    term_name: str
    grade: str
    credit_hours: int
    grade_points: Decimal


@dataclass(frozen=True)
class ExcludedCourse:
    code: str
    name: str
    term_name: str
    grade: str
    reason: str


@dataclass(frozen=True)
class InvalidRecord:
    record: str  # course and semester as far as they are known
    reason: str


@dataclass(frozen=True)
class GpaResult:
    gpa: Optional[Decimal] = None  # rounded for display; None when no GPA can be shown
    unrounded: Optional[Decimal] = None
    included: Tuple[GpaCourse, ...] = ()
    excluded: Tuple[ExcludedCourse, ...] = ()
    invalid: Tuple[InvalidRecord, ...] = ()
    total_credits: int = 0
    quality_points: Decimal = Decimal(0)
    message: Optional[str] = None


@dataclass(frozen=True)
class _Attempt:
    course_id: int
    term_rank: int
    course: GpaCourse


def weighted_gpa(entries: Sequence[Tuple[Decimal, int]]) -> Optional[Decimal]:
    """Credit-weighted average of grade points, or None when there are no credits."""
    total_credits = sum(credits for _, credits in entries)
    if total_credits <= 0:
        return None
    quality_points = sum((points * credits for points, credits in entries), Decimal(0))
    return quality_points / Decimal(total_credits)


def round_gpa(value: Decimal) -> Decimal:
    return value.quantize(DISPLAY_PLACES, rounding=ROUND_HALF_UP)


class GpaModel:
    """Calculates the estimated GPA from the recorded history. Read-only (GR-3)."""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir
        self._history = HistoryModel(data_dir)
        self._courses = CourseModel(data_dir)

    def calculate(self, student_id: int) -> GpaResult:
        records = self._history.records(student_id)
        if not records:
            return GpaResult(message=NO_HISTORY_MESSAGE)

        course_rows = self._load_course_rows()
        terms = {term.term_id: (rank, term.name) for rank, term in enumerate(self._courses.list_terms())}
        attempts: List[_Attempt] = []
        invalid: List[InvalidRecord] = []
        try:
            for record in records:
                checked = _check_record(record, course_rows, terms)
                if isinstance(checked, InvalidRecord):
                    invalid.append(checked)
                else:
                    attempts.append(checked)
        except KeyError as error:
            raise DataSourceError("courses.csv is missing a column") from error

        invalid.extend(_same_term_repeats(attempts))
        if invalid:
            return GpaResult(invalid=tuple(invalid), message=INVALID_RECORDS_MESSAGE)
        return _result_from(attempts)

    def _load_course_rows(self) -> Dict[int, Dict[str, str]]:
        try:
            return {
                to_int(row["course_id"], "course_id"): row
                for row in read_rows(self._data_dir, "courses.csv")
            }
        except KeyError as error:
            raise DataSourceError("courses.csv is missing a column") from error


def _check_record(
    record: HistoryRecord,
    course_rows: Dict[int, Dict[str, str]],
    terms: Dict[int, Tuple[int, str]],
) -> Union[_Attempt, InvalidRecord]:
    course_row = course_rows.get(record.course_id)
    term = terms.get(record.term_id)
    code = (course_row["code"] or "").strip() if course_row else ""
    name = (course_row["name"] or "").strip() if course_row else ""
    course_label = code or "Course " + str(record.course_id)
    term_label = term[1] if term else "semester " + str(record.term_id)
    label = course_label + " (" + term_label + ")"

    if course_row is None:
        return InvalidRecord(label, "The course is not in the course catalog.")
    if not code or not name:
        return InvalidRecord(label, "The course code or name is missing in the catalog.")
    if term is None:
        return InvalidRecord(label, "The semester is not recorded.")
    credits = _positive_credits(course_row["credit_hours"])
    if credits is None:
        return InvalidRecord(label, "The course credit hours are missing or not above 0.")
    if not is_known_grade(record.grade):
        shown = record.grade or "(empty)"
        return InvalidRecord(label, "The grade " + shown + " is not on the grade scale.")

    return _Attempt(
        course_id=record.course_id,
        term_rank=term[0],
        course=GpaCourse(
            code=code,
            name=name,
            term_name=term[1],
            grade=record.grade,
            credit_hours=credits,
            grade_points=Decimal(str(GRADE_POINTS[record.grade])),
        ),
    )


def _same_term_repeats(attempts: List[_Attempt]) -> List[InvalidRecord]:
    """Two attempts of one course in one semester: which grade counts is unclear (GR-1)."""
    seen: Dict[Tuple[int, int], _Attempt] = {}
    repeats = []
    for attempt in attempts:
        key = (attempt.course_id, attempt.term_rank)
        if key in seen:
            course = attempt.course
            repeats.append(
                InvalidRecord(
                    course.code + " (" + course.term_name + ")",
                    "The course is recorded twice in the same semester.",
                )
            )
        seen[key] = attempt
    return repeats


def _positive_credits(value: Optional[str]) -> Optional[int]:
    try:
        credits = int((value or "").strip())
    except ValueError:
        return None
    return credits if credits > 0 else None


def _result_from(attempts: List[_Attempt]) -> GpaResult:
    included, excluded = _latest_attempts(attempts)
    entries = [(course.grade_points, course.credit_hours) for course in included]
    unrounded = weighted_gpa(entries)
    if unrounded is None:
        return GpaResult(excluded=excluded, message="No eligible courses to include in the GPA.")
    return GpaResult(
        gpa=round_gpa(unrounded),
        unrounded=unrounded,
        included=included,
        excluded=excluded,
        total_credits=sum(credits for _, credits in entries),
        quality_points=sum((points * credits for points, credits in entries), Decimal(0)),
    )


def _latest_attempts(
    attempts: List[_Attempt],
) -> Tuple[Tuple[GpaCourse, ...], Tuple[ExcludedCourse, ...]]:
    """Keep the latest attempt of each course; earlier attempts are excluded."""
    by_course: Dict[int, List[_Attempt]] = {}
    for attempt in sorted(attempts, key=lambda item: item.term_rank):
        by_course.setdefault(attempt.course_id, []).append(attempt)

    included: List[_Attempt] = []
    excluded: List[ExcludedCourse] = []
    for course_attempts in by_course.values():
        latest = course_attempts[-1]
        included.append(latest)
        for earlier in course_attempts[:-1]:
            course = earlier.course
            reason = "Repeated: replaced by the attempt in " + latest.course.term_name + "."
            excluded.append(
                ExcludedCourse(course.code, course.name, course.term_name, course.grade, reason)
            )

    ordered = sorted(included, key=lambda item: (item.term_rank, item.course.code))
    return tuple(item.course for item in ordered), tuple(excluded)
