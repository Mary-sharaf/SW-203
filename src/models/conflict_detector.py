"""Conflict detection algorithm for overlapping weekly section meeting times (FR-04)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, List, Optional, Sequence, Tuple

from models.course_model import MeetingTime

VALID_DAYS = {"SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"}


@dataclass(frozen=True)
class SectionSlot:
    section_id: int
    section_number: str
    course_code: str
    meetings: Tuple[MeetingTime, ...]


@dataclass(frozen=True)
class ConflictDetail:
    course_code_a: str
    section_id_a: int
    section_number_a: str
    course_code_b: str
    section_id_b: int
    section_number_b: str
    day: str
    overlap_start: str
    overlap_end: str

    @property
    def overlap_interval(self) -> str:
        return f"{self.overlap_start}-{self.overlap_end}"


@dataclass(frozen=True)
class ConflictReport:
    status: str  # "NOTHING_TO_COMPARE" | "NO_CONFLICTS" | "CONFLICTS_FOUND" | "INCOMPLETE"
    message: str
    conflicts: Tuple[ConflictDetail, ...]
    incomplete_section_ids: Tuple[int, ...]


@dataclass(frozen=True)
class _ParsedMeeting:
    section_id: int
    section_number: str
    course_code: str
    day: str
    start_minutes: int
    end_minutes: int


def _parse_minutes(value: Optional[str]) -> Optional[int]:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            dt = datetime.strptime(text, fmt)
            return dt.hour * 60 + dt.minute
        except ValueError:
            continue
    return None


def _format_minutes(minutes: int) -> str:
    hours, mins = divmod(minutes, 60)
    return f"{hours:02d}:{mins:02d}"


class ConflictDetector:
    """Checks pairs of selected sections for same-day meeting overlaps (FR-04)."""

    def is_overlapping(
        self,
        day_a: str,
        start_a: int,
        end_a: int,
        day_b: str,
        start_b: int,
        end_b: int,
    ) -> bool:
        if day_a != day_b:
            return False
        # Back-to-back meetings (end_a == start_b or end_b == start_a) are not a conflict.
        return start_a < end_b and start_b < end_a

    def compute_overlap_interval(
        self, start_a: int, end_a: int, start_b: int, end_b: int
    ) -> Tuple[str, str]:
        overlap_start = max(start_a, start_b)
        overlap_end = min(end_a, end_b)
        return _format_minutes(overlap_start), _format_minutes(overlap_end)

    def detect_conflicts(self, sections: Iterable[SectionSlot]) -> ConflictReport:
        section_list = list(sections)
        if len(section_list) < 2:
            incomplete_ids = self._collect_incomplete_ids(section_list)
            if incomplete_ids:
                ids_text = ", ".join(str(i) for i in incomplete_ids)
                return ConflictReport(
                    status="INCOMPLETE",
                    message=f"Incomplete check: invalid or missing meeting time for section(s) {ids_text}.",
                    conflicts=(),
                    incomplete_section_ids=tuple(incomplete_ids),
                )
            return ConflictReport(
                status="NOTHING_TO_COMPARE",
                message="Nothing to compare.",
                conflicts=(),
                incomplete_section_ids=(),
            )

        valid_meetings: List[_ParsedMeeting] = []
        incomplete_set = set()

        for sec in section_list:
            if not sec.meetings:
                incomplete_set.add(sec.section_id)
                continue
            for m in sec.meetings:
                day = (m.day or "").strip().upper()
                start_min = _parse_minutes(m.start_time)
                end_min = _parse_minutes(m.end_time)
                if (
                    day not in VALID_DAYS
                    or start_min is None
                    or end_min is None
                    or start_min >= end_min
                ):
                    incomplete_set.add(sec.section_id)
                else:
                    valid_meetings.append(
                        _ParsedMeeting(
                            section_id=sec.section_id,
                            section_number=sec.section_number,
                            course_code=sec.course_code,
                            day=day,
                            start_minutes=start_min,
                            end_minutes=end_min,
                        )
                    )

        conflicts: List[ConflictDetail] = []
        total = len(valid_meetings)
        for i in range(total):
            a = valid_meetings[i]
            for j in range(i + 1, total):
                b = valid_meetings[j]
                if a.section_id == b.section_id:
                    continue
                if self.is_overlapping(
                    a.day, a.start_minutes, a.end_minutes,
                    b.day, b.start_minutes, b.end_minutes,
                ):
                    ov_start, ov_end = self.compute_overlap_interval(
                        a.start_minutes, a.end_minutes, b.start_minutes, b.end_minutes
                    )
                    conflicts.append(
                        ConflictDetail(
                            course_code_a=a.course_code,
                            section_id_a=a.section_id,
                            section_number_a=a.section_number,
                            course_code_b=b.course_code,
                            section_id_b=b.section_id,
                            section_number_b=b.section_number,
                            day=a.day,
                            overlap_start=ov_start,
                            overlap_end=ov_end,
                        )
                    )

        incomplete_ids_tuple = tuple(sorted(incomplete_set))
        conflicts_tuple = tuple(conflicts)

        if incomplete_ids_tuple:
            ids_text = ", ".join(str(i) for i in incomplete_ids_tuple)
            msg = f"Incomplete check: affected sections {ids_text}."
            if conflicts_tuple:
                msg += f" {len(conflicts_tuple)} conflict(s) found."
            return ConflictReport(
                status="INCOMPLETE",
                message=msg,
                conflicts=conflicts_tuple,
                incomplete_section_ids=incomplete_ids_tuple,
            )

        if conflicts_tuple:
            return ConflictReport(
                status="CONFLICTS_FOUND",
                message=f"{len(conflicts_tuple)} schedule conflict(s) detected.",
                conflicts=conflicts_tuple,
                incomplete_section_ids=(),
            )

        return ConflictReport(
            status="NO_CONFLICTS",
            message="No conflicts detected.",
            conflicts=(),
            incomplete_section_ids=(),
        )

    @staticmethod
    def _collect_incomplete_ids(sections: Sequence[SectionSlot]) -> List[int]:
        bad: List[int] = []
        for sec in sections:
            if not sec.meetings:
                if sec.section_id not in bad:
                    bad.append(sec.section_id)
                continue
            for m in sec.meetings:
                day = (m.day or "").strip().upper()
                start_min = _parse_minutes(m.start_time)
                end_min = _parse_minutes(m.end_time)
                if day not in VALID_DAYS or start_min is None or end_min is None or start_min >= end_min:
                    if sec.section_id not in bad:
                        bad.append(sec.section_id)
        return bad
