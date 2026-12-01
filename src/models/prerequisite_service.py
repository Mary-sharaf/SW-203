"""Prerequisite verification (FR-02, UC-02). Also used by FR-03 and FR-10.

Team rules used here (SRS FR-02 leaves them to team agreement):
- A course requires ALL of its listed prerequisites.
- A prerequisite is met when the student's best grade in it is at or above the minimum grade.
- A student with no recorded history gets "cannot be determined", never a guess (AC-02.4).
- A prerequisite with no minimum grade, a minimum grade that is not on the scale, or one that
  points to a course missing from the catalog, cannot be checked. Its result is unknown
  (met is None).
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from models.course_model import CourseModel, PrerequisiteInfo
from models.grade_scale import grade_points, is_known_grade, meets_minimum
from models.history_model import CompletedCourse, HistoryModel

SATISFIED = "satisfied"
NOT_SATISFIED = "not satisfied"
CANNOT_DETERMINE = "cannot be determined"

NO_HISTORY_NOTICE = (
    "Your completed-course history is not recorded, so your prerequisites cannot be checked."
)
INCOMPLETE_RULE_NOTICE = (
    "Some prerequisite information is not recorded, so the result cannot be determined."
)


@dataclass(frozen=True)
class PrerequisiteCheck:
    course_id: int
    code: Optional[str]  # None when the course is missing from the catalog
    name: Optional[str]
    min_grade: Optional[str]  # None when not recorded
    best_grade: Optional[str]  # None when the student has no grade for the course
    met: Optional[bool]  # None when it cannot be determined


@dataclass(frozen=True)
class PrerequisiteResult:
    course_code: str
    course_name: str
    status: str
    checks: Tuple[PrerequisiteCheck, ...]
    notice: Optional[str]

    @property
    def unmet(self) -> Tuple[PrerequisiteCheck, ...]:
        return tuple(check for check in self.checks if check.met is False)


class PrerequisiteService:
    def __init__(self, data_dir: str) -> None:
        self._courses = CourseModel(data_dir)
        self._history = HistoryModel(data_dir)

    def check(self, student_id: int, course_code: str) -> Optional[PrerequisiteResult]:
        """Classify one course for one student. Returns None if the course is not in the catalog."""
        course = self._courses.find_course(course_code)
        if course is None:
            return None

        rules = self._courses.get_prerequisites(course.course_id)
        if not rules:
            return PrerequisiteResult(course.code, course.name, SATISFIED, (), None)

        history = self._history.completed_courses(student_id)
        if not history:
            checks = tuple(_unknown_check(rule) for rule in rules)
            return PrerequisiteResult(
                course.code, course.name, CANNOT_DETERMINE, checks, NO_HISTORY_NOTICE
            )

        best = _best_grades(history)
        checks = tuple(_check_rule(rule, best.get(rule.course_id)) for rule in rules)
        status = _classify(checks)
        notice = INCOMPLETE_RULE_NOTICE if status == CANNOT_DETERMINE else None
        return PrerequisiteResult(course.code, course.name, status, checks, notice)


def _best_grades(history: List[CompletedCourse]) -> Dict[int, str]:
    """Best grade per course, so a repeated course counts with its highest grade."""
    best: Dict[int, str] = {}
    for record in history:
        current = best.get(record.course_id)
        if current is None or grade_points(record.grade) > grade_points(current):
            best[record.course_id] = record.grade
    return best


def _unknown_check(rule: PrerequisiteInfo) -> PrerequisiteCheck:
    return PrerequisiteCheck(rule.course_id, rule.code, rule.name, rule.min_grade, None, None)


def _check_rule(rule: PrerequisiteInfo, best_grade: Optional[str]) -> PrerequisiteCheck:
    # A rule that is missing, points to an unknown course, or has a minimum grade that is
    # not on the scale cannot be checked, so its result is unknown instead of an error.
    if rule.code is None or rule.min_grade is None or not is_known_grade(rule.min_grade):
        met: Optional[bool] = None
    else:
        met = best_grade is not None and meets_minimum(best_grade, rule.min_grade)
    return PrerequisiteCheck(rule.course_id, rule.code, rule.name, rule.min_grade, best_grade, met)


def _classify(checks: Tuple[PrerequisiteCheck, ...]) -> str:
    # All prerequisites are required, so one certain unmet one decides the result.
    if any(check.met is False for check in checks):
        return NOT_SATISFIED
    if any(check.met is None for check in checks):
        return CANNOT_DETERMINE
    return SATISFIED
