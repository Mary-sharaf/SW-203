"""Validation summary of the proposed schedule (FR-10, UC-10; also feeds FR-09 and FR-12).

One call collects every finding of the plan:
- prerequisites (FR-02): not satisfied, or cannot be determined
- time conflicts and incomplete meeting data (FR-04)
- full sections and unrecorded capacity/status
- sections that are no longer offered (cancelled or missing)

The status is "No issues detected" ONLY when all checks completed without a warning
(SRS GR-1). The status is never stored: it is recalculated on every call (Design 4.4.2).
A data failure raises DataSourceError, so old results are never shown as current.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from models.conflict_detector import ConflictDetector, ConflictReport
from models.course_model import CANCELLED_STATUS, CourseModel, SectionDetails
from models.prerequisite_service import (
    CANNOT_DETERMINE,
    NOT_SATISFIED,
    PrerequisiteCheck,
    PrerequisiteService,
)

NO_ISSUES = "No issues detected"
HAS_WARNINGS = "Has warnings"
NO_SECTIONS = "No sections selected"

# Kinds of finding, in the order they are shown.
PREREQUISITE = "Prerequisite"
TIME_CONFLICT = "Time conflict"
FULL_SECTION = "Full section"
INCOMPLETE_DATA = "Incomplete data"
NOT_OFFERED = "No longer offered"
ISSUE_ORDER = (PREREQUISITE, TIME_CONFLICT, FULL_SECTION, INCOMPLETE_DATA, NOT_OFFERED)


@dataclass(frozen=True)
class ValidationIssue:
    kind: str
    message: str  # always names the affected course or section (GR-1)
    section_id: Optional[int]
    course_code: Optional[str]


@dataclass(frozen=True)
class PlanEntry:
    """One selected section as shown in the workspace table."""

    section_id: int
    course_code: Optional[str]  # None when the section no longer exists
    course_name: Optional[str]
    section_number: Optional[str]
    credit_hours: Optional[int]
    meetings: Tuple[str, ...]  # like "SUN 09:00-10:30"
    section_status: str  # "OPEN", "FULL", "CANCELLED" or "not available"
    offered: bool


@dataclass(frozen=True)
class ValidationSummary:
    entries: Tuple[PlanEntry, ...]
    issues: Tuple[ValidationIssue, ...]
    conflict_report: ConflictReport
    total_credits: int  # credit hours of the distinct offered courses; 0 for an empty plan

    @property
    def is_empty(self) -> bool:
        return len(self.entries) == 0

    @property
    def status(self) -> str:
        if self.is_empty:
            return NO_SECTIONS
        return HAS_WARNINGS if self.issues else NO_ISSUES

    @property
    def has_incomplete_data(self) -> bool:
        return any(issue.kind == INCOMPLETE_DATA for issue in self.issues)

    def issues_of_kind(self, kind: str) -> List[ValidationIssue]:
        return [issue for issue in self.issues if issue.kind == kind]


class ScheduleValidationService:
    def __init__(self, data_dir: str) -> None:
        self._courses = CourseModel(data_dir)
        self._prerequisites = PrerequisiteService(data_dir)

    def validate(self, student_id: int, section_ids: Sequence[int]) -> ValidationSummary:
        """Check the plan of one student. Raises DataSourceError when data cannot be read."""
        entries: List[PlanEntry] = []
        issues: List[ValidationIssue] = []
        offered: List[SectionDetails] = []

        for section_id in _without_repeats(section_ids):
            details = self._courses.get_section_details(section_id)
            if details is None:
                entries.append(_missing_entry(section_id))
                issues.append(ValidationIssue(
                    NOT_OFFERED,
                    "Section " + str(section_id) + " is no longer offered or does not exist.",
                    section_id,
                    None,
                ))
            elif details.section.status == CANCELLED_STATUS:
                entries.append(_entry(details, offered=False))
                issues.append(ValidationIssue(
                    NOT_OFFERED,
                    _label(details) + " is no longer offered (cancelled).",
                    section_id,
                    details.code,
                ))
            else:
                entries.append(_entry(details, offered=True))
                offered.append(details)
                issues.extend(_section_issues(details))

        issues.extend(self._prerequisite_issues(student_id, offered))

        report = ConflictDetector().detect(offered)
        issues.extend(_conflict_issues(report, offered))

        issues.sort(key=lambda issue: (ISSUE_ORDER.index(issue.kind), issue.section_id or 0))
        return ValidationSummary(tuple(entries), tuple(issues), report, _total_credits(offered))

    def _prerequisite_issues(
        self, student_id: int, offered: Sequence[SectionDetails]
    ) -> List[ValidationIssue]:
        issues = []
        checked_courses = set()
        for details in offered:
            if details.course_id in checked_courses:
                continue
            checked_courses.add(details.course_id)

            result = self._prerequisites.check(student_id, details.code)
            if result is None:
                issues.append(ValidationIssue(
                    INCOMPLETE_DATA,
                    details.code + ": the course was not found, so its prerequisites were not checked.",
                    details.section.section_id,
                    details.code,
                ))
            elif result.status == NOT_SATISFIED:
                unmet = ", ".join(_describe_unmet(check) for check in result.unmet)
                issues.append(ValidationIssue(
                    PREREQUISITE,
                    details.code + ": prerequisites not satisfied. Unmet: " + unmet + ".",
                    details.section.section_id,
                    details.code,
                ))
            elif result.status == CANNOT_DETERMINE:
                issues.append(ValidationIssue(
                    PREREQUISITE,
                    details.code + ": prerequisites cannot be determined. " + (result.notice or ""),
                    details.section.section_id,
                    details.code,
                ))
        return issues


# ================= helpers =================


def _without_repeats(section_ids: Sequence[int]) -> List[int]:
    unique: List[int] = []
    for section_id in section_ids:
        if section_id not in unique:
            unique.append(section_id)
    return unique


def _label(details: SectionDetails) -> str:
    return (
        details.code + " section " + details.section.section_number
        + " (ID " + str(details.section.section_id) + ")"
    )


def _meeting_texts(details: SectionDetails) -> Tuple[str, ...]:
    texts = []
    for meeting in details.section.meetings:
        if meeting.start_time and meeting.end_time:
            texts.append(meeting.day + " " + meeting.start_time + "-" + meeting.end_time)
        else:
            texts.append(meeting.day + " time not available")
    return tuple(texts)


def _entry(details: SectionDetails, offered: bool) -> PlanEntry:
    return PlanEntry(
        section_id=details.section.section_id,
        course_code=details.code,
        course_name=details.name,
        section_number=details.section.section_number,
        credit_hours=details.credit_hours,
        meetings=_meeting_texts(details),
        section_status=details.section.status or "not available",
        offered=offered,
    )


def _missing_entry(section_id: int) -> PlanEntry:
    return PlanEntry(section_id, None, None, None, None, (), "not available", False)


def _section_issues(details: SectionDetails) -> List[ValidationIssue]:
    """Full-section and unrecorded capacity/status findings of one offered section."""
    section = details.section
    issues = []

    capacity_reached = (
        section.max_capacity is not None
        and section.enrolled_count is not None
        and section.enrolled_count >= section.max_capacity
    )
    if section.status == "FULL" or capacity_reached:
        issues.append(ValidationIssue(
            FULL_SECTION, _label(details) + " is full.", section.section_id, details.code
        ))

    missing = []
    if section.status is None:
        missing.append("status")
    if section.max_capacity is None or section.enrolled_count is None:
        missing.append("capacity")
    if missing:
        issues.append(ValidationIssue(
            INCOMPLETE_DATA,
            _label(details) + ": " + " and ".join(missing) + " not recorded.",
            section.section_id,
            details.code,
        ))
    return issues


def _describe_unmet(check: PrerequisiteCheck) -> str:
    name = check.code or ("course " + str(check.course_id))
    return name + " (needs " + (check.min_grade or "unknown grade") + ", best grade " + (check.best_grade or "none") + ")"


def _conflict_issues(report: ConflictReport, offered: Sequence[SectionDetails]) -> List[ValidationIssue]:
    labels: Dict[int, str] = {details.section.section_id: _label(details) for details in offered}
    issues = []
    for conflict in report.conflicts:
        interval = conflict.day + " " + conflict.start + "-" + conflict.end
        first = labels[conflict.first_section_id]
        second = labels[conflict.second_section_id]
        # One warning for each of the two sections (SRS AC-03.2).
        issues.append(ValidationIssue(
            TIME_CONFLICT, first + " overlaps " + second + " on " + interval + ".",
            conflict.first_section_id, conflict.first_code,
        ))
        issues.append(ValidationIssue(
            TIME_CONFLICT, second + " overlaps " + first + " on " + interval + ".",
            conflict.second_section_id, conflict.second_code,
        ))
    for item in report.incomplete:
        issues.append(ValidationIssue(
            INCOMPLETE_DATA,
            labels[item.section_id] + ": incomplete check, " + item.reason + ".",
            item.section_id,
            item.course_code,
        ))
    return issues


def _total_credits(offered: Sequence[SectionDetails]) -> int:
    """Credit hours of each distinct course once, so two sections of a course count once."""
    by_course: Dict[int, int] = {}
    for details in offered:
        by_course[details.course_id] = details.credit_hours
    return sum(by_course.values())
