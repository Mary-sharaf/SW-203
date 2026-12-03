"""Draft schedule model supporting section add/remove and validation updates (FR-03, FR-07)."""

from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from models.conflict_detector import ConflictDetector, ConflictDetail, SectionSlot
from models.course_model import MeetingTime

PLANNING_NOTICE = (
    "Planning notice: This proposed schedule is a planning artifact only and "
    "does not constitute official university registration."
)


@dataclass(frozen=True)
class ScheduleSection:
    section_id: int
    section_number: str
    course_id: int
    course_code: str
    course_name: str
    term_id: int
    credit_hours: Optional[int]
    status: Optional[str]
    max_capacity: Optional[int]
    enrolled_count: Optional[int]
    meetings: Tuple[MeetingTime, ...]


@dataclass(frozen=True)
class ScheduleWarning:
    kind: str  # "TIME_CONFLICT" | "FULL_SECTION" | "INCOMPLETE_DATA" | "PREREQUISITE"
    message: str
    affected_ids: Tuple[str, ...] = ()


@dataclass(frozen=True)
class PlanValidationSummary:
    status: str  # "No issues detected" | "Has warnings"
    total_credits: Optional[int]
    incomplete_credits: bool
    warnings: Tuple[ScheduleWarning, ...]
    conflicts: Tuple[ConflictDetail, ...]
    planning_notice: str = PLANNING_NOTICE


@dataclass(frozen=True)
class PlanUpdateResult:
    ok: bool
    action: str
    message: str
    sections: Tuple[ScheduleSection, ...]
    summary: PlanValidationSummary


class DraftSchedule:
    """Proposed schedule for a single term with add/remove and live validation."""

    def __init__(
        self,
        term_id: int,
        name: str = "Proposed Schedule",
        conflict_detector: Optional[ConflictDetector] = None,
        prerequisite_check: Optional[Callable[[ScheduleSection], Tuple[bool, Optional[str]]]] = None,
    ) -> None:
        self.term_id = term_id
        self.name = name
        self._conflict_detector = conflict_detector or ConflictDetector()
        self._prerequisite_check = prerequisite_check
        self._sections: List[ScheduleSection] = []

    @property
    def sections(self) -> Tuple[ScheduleSection, ...]:
        return tuple(self._sections)

    def add_section(self, section: ScheduleSection) -> PlanUpdateResult:
        if section.term_id != self.term_id:
            return PlanUpdateResult(
                ok=False,
                action="add",
                message=(
                    f"Cannot add section {section.section_id} ({section.course_code}): "
                    f"belongs to term {section.term_id}, expected term {self.term_id}."
                ),
                sections=self.sections,
                summary=self.evaluate(),
            )

        if (section.status or "").strip().upper() == "CANCELLED":
            return PlanUpdateResult(
                ok=False,
                action="add",
                message=(
                    f"Cannot add section {section.section_id} ({section.course_code}): "
                    "section is cancelled/unavailable."
                ),
                sections=self.sections,
                summary=self.evaluate(),
            )

        if any(item.section_id == section.section_id for item in self._sections):
            return PlanUpdateResult(
                ok=False,
                action="add",
                message=(
                    f"Section {section.section_id} ({section.course_code}) is already selected "
                    "in the proposed schedule."
                ),
                sections=self.sections,
                summary=self.evaluate(),
            )

        self._sections.append(section)
        return PlanUpdateResult(
            ok=True,
            action="add",
            message=f"Added section {section.section_id} ({section.course_code}).",
            sections=self.sections,
            summary=self.evaluate(),
        )

    def remove_section(self, section_id: int) -> PlanUpdateResult:
        before = len(self._sections)
        self._sections = [item for item in self._sections if item.section_id != section_id]
        if len(self._sections) == before:
            return PlanUpdateResult(
                ok=False,
                action="remove",
                message=f"Section {section_id} is not in the proposed schedule.",
                sections=self.sections,
                summary=self.evaluate(),
            )

        return PlanUpdateResult(
            ok=True,
            action="remove",
            message=f"Removed section {section_id} from the proposed schedule.",
            sections=self.sections,
            summary=self.evaluate(),
        )

    def clear_sections(self) -> PlanUpdateResult:
        self._sections.clear()
        return PlanUpdateResult(
            ok=True,
            action="clear",
            message="Cleared all selected sections from the proposed schedule.",
            sections=(),
            summary=self.evaluate(),
        )

    def evaluate(self) -> PlanValidationSummary:
        warnings: List[ScheduleWarning] = []

        # 1. Credit-hour total across distinct courses (FR-08 / GR-1)
        seen_courses = set()
        credit_sum = 0
        incomplete_credits = False
        for sec in self._sections:
            if sec.course_id in seen_courses:
                continue
            seen_courses.add(sec.course_id)
            if sec.credit_hours is None or sec.credit_hours <= 0:
                incomplete_credits = True
                warnings.append(
                    ScheduleWarning(
                        kind="INCOMPLETE_DATA",
                        message=f"Missing or invalid credit hours for {sec.course_code} (section {sec.section_id}).",
                        affected_ids=(sec.course_code, str(sec.section_id)),
                    )
                )
            else:
                credit_sum += sec.credit_hours

        # 2. Capacity, status, meeting completeness, and prerequisites (FR-03)
        slots: List[SectionSlot] = []
        for sec in self._sections:
            status_upper = (sec.status or "").strip().upper()
            is_full = status_upper == "FULL" or (
                sec.max_capacity is not None
                and sec.enrolled_count is not None
                and sec.enrolled_count >= sec.max_capacity
            )
            if is_full:
                warnings.append(
                    ScheduleWarning(
                        kind="FULL_SECTION",
                        message=f"Section {sec.section_id} ({sec.course_code}) is full.",
                        affected_ids=(sec.course_code, str(sec.section_id)),
                    )
                )

            if not sec.meetings:
                warnings.append(
                    ScheduleWarning(
                        kind="INCOMPLETE_DATA",
                        message=f"Section {sec.section_id} ({sec.course_code}) has unrecorded meeting times.",
                        affected_ids=(sec.course_code, str(sec.section_id)),
                    )
                )

            if self._prerequisite_check is not None:
                prereq_ok, prereq_msg = self._prerequisite_check(sec)
                if not prereq_ok:
                    warnings.append(
                        ScheduleWarning(
                            kind="PREREQUISITE",
                            message=prereq_msg or f"Prerequisite warning for {sec.course_code}.",
                            affected_ids=(sec.course_code, str(sec.section_id)),
                        )
                    )

            slots.append(
                SectionSlot(
                    section_id=sec.section_id,
                    section_number=sec.section_number,
                    course_code=sec.course_code,
                    meetings=sec.meetings,
                )
            )

        # 3. Conflict detection across selected sections (FR-04)
        conflict_report = self._conflict_detector.detect_conflicts(slots)
        for c in conflict_report.conflicts:
            warnings.append(
                ScheduleWarning(
                    kind="TIME_CONFLICT",
                    message=(
                        f"Conflict between {c.course_code_a} (sec {c.section_id_a}) and "
                        f"{c.course_code_b} (sec {c.section_id_b}) on {c.day} "
                        f"({c.overlap_interval})."
                    ),
                    affected_ids=(
                        c.course_code_a,
                        str(c.section_id_a),
                        c.course_code_b,
                        str(c.section_id_b),
                    ),
                )
            )

        if conflict_report.status == "INCOMPLETE":
            warnings.append(
                ScheduleWarning(
                    kind="INCOMPLETE_DATA",
                    message=conflict_report.message,
                    affected_ids=tuple(str(i) for i in conflict_report.incomplete_section_ids),
                )
            )

        status = "No issues detected" if not warnings else "Has warnings"
        return PlanValidationSummary(
            status=status,
            total_credits=None if incomplete_credits else credit_sum,
            incomplete_credits=incomplete_credits,
            warnings=tuple(warnings),
            conflicts=conflict_report.conflicts,
            planning_notice=PLANNING_NOTICE,
        )