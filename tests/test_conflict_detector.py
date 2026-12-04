"""Tests for time-conflict detection (FR-04), including SRS acceptance criteria AC-04.1 to AC-04.7."""
from typing import List, Optional, Tuple

import pytest

from models.conflict_detector import ConflictDetector
from models.course_model import MeetingTime, Section, SectionDetails


def make_section(
    section_id: int, code: str, meetings: List[Tuple[str, Optional[str], Optional[str]]]
) -> SectionDetails:
    section = Section(
        section_id=section_id, section_number="1", max_capacity=40, enrolled_count=10,
        status="OPEN", meetings=tuple(MeetingTime(*meeting) for meeting in meetings),
    )
    return SectionDetails(
        course_id=section_id, code=code, name=code, credit_hours=3, term_name="Fall 2026",
        section=section, prerequisites=(),
    )


def detect(first: SectionDetails, second: SectionDetails):
    return ConflictDetector().detect([first, second])


def test_overlap_gives_conflict_with_interval() -> None:  # AC-04.1
    report = detect(
        make_section(1, "A", [("MON", "09:00", "10:30")]),
        make_section(2, "B", [("MON", "10:00", "11:30")]),
    )
    assert len(report.conflicts) == 1
    conflict = report.conflicts[0]
    assert (conflict.first_code, conflict.second_code, conflict.day) == ("A", "B", "MON")
    assert (conflict.start, conflict.end) == ("10:00", "10:30")


def test_back_to_back_is_not_a_conflict() -> None:  # AC-04.2
    report = detect(
        make_section(1, "A", [("MON", "09:00", "10:30")]),
        make_section(2, "B", [("MON", "10:30", "12:00")]),
    )
    assert report.conflicts == () and report.conflict_free


def test_different_days_are_not_a_conflict() -> None:  # AC-04.3
    report = detect(
        make_section(1, "A", [("MON", "09:00", "10:30")]),
        make_section(2, "B", [("TUE", "09:00", "10:30")]),
    )
    assert report.conflicts == () and report.conflict_free


def test_only_the_overlapping_day_is_reported() -> None:  # AC-04.4
    report = detect(
        make_section(1, "A", [("MON", "09:00", "10:00"), ("WED", "09:00", "10:00")]),
        make_section(2, "B", [("WED", "09:30", "10:30")]),
    )
    assert [(c.day, c.start, c.end) for c in report.conflicts] == [("WED", "09:30", "10:00")]


def test_containing_meeting_overlaps_the_inner_interval() -> None:  # AC-04.5
    report = detect(
        make_section(1, "A", [("MON", "09:00", "12:00")]),
        make_section(2, "B", [("MON", "10:00", "11:00")]),
    )
    assert [(c.start, c.end) for c in report.conflicts] == [("10:00", "11:00")]


def test_three_sections_report_exactly_the_overlapping_pair() -> None:  # AC-04.6
    report = ConflictDetector().detect([
        make_section(1, "A", [("MON", "09:00", "10:30")]),
        make_section(2, "B", [("MON", "10:00", "11:30")]),
        make_section(3, "C", [("TUE", "09:00", "10:30")]),
    ])
    assert [(c.first_code, c.second_code) for c in report.conflicts] == [("A", "B")]


@pytest.mark.parametrize(
    "meeting",
    [("MON", "09:00", None), ("MON", None, "10:00"), ("MON", None, None),
     ("MON", "10:00", "10:00"), ("MON", "11:00", "10:00"), ("MON", "9am", "10:00"),
     ("XYZ", "09:00", "10:00")],
)
def test_missing_or_invalid_time_is_incomplete_never_conflict_free(meeting) -> None:  # AC-04.7
    report = detect(make_section(1, "A", [meeting]), make_section(2, "B", [("TUE", "09:00", "10:00")]))
    assert [item.section_id for item in report.incomplete] == [1]
    assert not report.is_complete and not report.conflict_free


def test_section_without_meetings_is_incomplete() -> None:
    report = detect(make_section(1, "A", []), make_section(2, "B", [("TUE", "09:00", "10:00")]))
    assert [item.section_id for item in report.incomplete] == [1]


def test_valid_conflicts_are_still_listed_next_to_an_incomplete_check() -> None:
    report = ConflictDetector().detect([
        make_section(1, "A", [("MON", "09:00", "10:30"), ("TUE", None, None)]),
        make_section(2, "B", [("MON", "10:00", "11:30")]),
    ])
    assert len(report.conflicts) == 1 and len(report.incomplete) == 1


def test_fewer_than_two_sections_is_nothing_to_compare() -> None:
    empty = ConflictDetector().detect([])
    single = ConflictDetector().detect([make_section(1, "A", [("MON", "09:00", "10:00")])])
    assert empty.nothing_to_compare and single.nothing_to_compare
    assert not single.conflict_free  # nothing was compared, so it is not called conflict-free


def test_same_section_twice_is_counted_once() -> None:
    section = make_section(1, "A", [("MON", "09:00", "10:00")])
    report = ConflictDetector().detect([section, section])
    assert report.sections_checked == 1 and report.conflicts == ()
