"""Time-conflict detection between selected sections (FR-04, UC-04).

Used by the validation summary (FR-10) and the conflict results page (FR-09).

Rule (SRS FR-04): two meetings conflict when they are on the same day AND
start1 < end2 AND start2 < end1. Back-to-back meetings (end1 == start2) do not conflict.
Overlap interval = [max(start1, start2), min(end1, end2)].

A meeting with a missing or invalid day or time (or start >= end) is never treated as
conflict-free: its section is reported as "incomplete" while valid conflicts are still listed.
"""
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from models.course_model import MeetingTime, SectionDetails

VALID_DAYS = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")
_TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


@dataclass(frozen=True)
class Conflict:
    first_code: str
    first_section_id: int
    second_code: str
    second_section_id: int
    day: str
    start: str  # overlap start, "HH:MM"
    end: str    # overlap end, "HH:MM"


@dataclass(frozen=True)
class IncompleteSection:
    section_id: int
    course_code: str
    reason: str


@dataclass(frozen=True)
class ConflictReport:
    conflicts: Tuple[Conflict, ...]
    incomplete: Tuple[IncompleteSection, ...]
    sections_checked: int

    @property
    def nothing_to_compare(self) -> bool:
        """Fewer than two sections: there is no pair to compare."""
        return self.sections_checked < 2

    @property
    def is_complete(self) -> bool:
        return len(self.incomplete) == 0

    @property
    def conflict_free(self) -> bool:
        """True only when pairs were compared, all data was valid and nothing overlaps."""
        return self.is_complete and not self.conflicts and not self.nothing_to_compare


class ConflictDetector:
    """Pure calculation. It reads and changes no stored data (SRS GR-3)."""

    def detect(self, sections: Sequence[SectionDetails]) -> ConflictReport:
        unique = _without_repeats(sections)
        valid_meetings: Dict[int, List[Tuple[str, int, int]]] = {}
        incomplete: List[IncompleteSection] = []

        for details in unique:
            section_id = details.section.section_id
            meetings, reason = _validate_meetings(details.section.meetings)
            valid_meetings[section_id] = meetings
            if reason is not None:
                incomplete.append(IncompleteSection(section_id, details.code, reason))

        conflicts: List[Conflict] = []
        for index, first in enumerate(unique):
            for second in unique[index + 1:]:
                conflicts.extend(_compare(first, second, valid_meetings))

        return ConflictReport(tuple(conflicts), tuple(incomplete), len(unique))


def _without_repeats(sections: Sequence[SectionDetails]) -> List[SectionDetails]:
    seen = set()
    result = []
    for details in sections:
        if details.section.section_id not in seen:
            seen.add(details.section.section_id)
            result.append(details)
    return result


def _validate_meetings(
    meetings: Sequence[MeetingTime],
) -> Tuple[List[Tuple[str, int, int]], Optional[str]]:
    """Return the usable meetings as (day, start, end) in minutes, and why any were unusable."""
    if len(meetings) == 0:
        return [], "no meeting times recorded"

    usable: List[Tuple[str, int, int]] = []
    problems: List[str] = []
    for meeting in meetings:
        start = _to_minutes(meeting.start_time)
        end = _to_minutes(meeting.end_time)
        if meeting.day not in VALID_DAYS:
            problems.append("invalid day " + repr(meeting.day))
        elif start is None or end is None:
            problems.append(meeting.day + " time not recorded or invalid")
        elif start >= end:
            problems.append(meeting.day + " start time is not before end time")
        else:
            usable.append((meeting.day, start, end))
    return usable, ("; ".join(problems) if problems else None)


def _to_minutes(value: Optional[str]) -> Optional[int]:
    match = _TIME_PATTERN.match((value or "").strip())
    if match is None:
        return None
    return int(match.group(1)) * 60 + int(match.group(2))


def _to_text(minutes: int) -> str:
    return str(minutes // 60).zfill(2) + ":" + str(minutes % 60).zfill(2)


def _compare(
    first: SectionDetails,
    second: SectionDetails,
    valid_meetings: Dict[int, List[Tuple[str, int, int]]],
) -> List[Conflict]:
    found = []
    for day1, start1, end1 in valid_meetings[first.section.section_id]:
        for day2, start2, end2 in valid_meetings[second.section.section_id]:
            if day1 == day2 and start1 < end2 and start2 < end1:
                found.append(
                    Conflict(
                        first_code=first.code,
                        first_section_id=first.section.section_id,
                        second_code=second.code,
                        second_section_id=second.section.section_id,
                        day=day1,
                        start=_to_text(max(start1, start2)),
                        end=_to_text(min(end1, end2)),
                    )
                )
    found.sort(key=lambda conflict: (VALID_DAYS.index(conflict.day), conflict.start))
    return found
