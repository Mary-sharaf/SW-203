"""Model for course offerings (FR-01): terms, courses, sections and meeting times."""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from models.csv_store import (
    DataSourceError,
    read_rows,
    to_int,
    to_optional_int,
    to_optional_text,
    to_required_text,
)

CANCELLED_STATUS = "CANCELLED"


@dataclass(frozen=True)
class Term:
    term_id: int
    name: str
    status: str


@dataclass(frozen=True)
class MeetingTime:
    day: str
    start_time: Optional[str]  # None when the time is not recorded
    end_time: Optional[str]


@dataclass(frozen=True)
class Section:
    section_id: int
    section_number: str
    max_capacity: Optional[int]  # None when not recorded
    enrolled_count: Optional[int]
    status: Optional[str]
    meetings: Tuple[MeetingTime, ...]


@dataclass(frozen=True)
class CourseOffering:
    course_id: int
    code: str
    name: str
    credit_hours: int
    sections: Tuple[Section, ...]


class CourseModel:
    """Reads the catalog CSV files. It never changes them (SRS GR-3)."""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir

    def list_terms(self) -> List[Term]:
        rows = read_rows(self._data_dir, "terms.csv")
        try:
            ordered = sorted(rows, key=lambda row: row["start_date"])
            return [
                Term(
                    term_id=to_int(row["term_id"], "term_id"),
                    name=to_required_text(row["name"], "term name"),
                    status=to_required_text(row["status"], "term status"),
                )
                for row in ordered
            ]
        except (KeyError, TypeError) as error:
            raise DataSourceError("terms.csv is missing a column or value") from error

    def get_offerings(self, term_id: int) -> List[CourseOffering]:
        """Courses with at least one non-cancelled section in the term, sorted by code."""
        try:
            courses = self._load_courses()
            sections_by_course = self._load_sections(term_id)
            offerings = [
                self._build_offering(course_id, courses, sections)
                for course_id, sections in sections_by_course.items()
            ]
        except KeyError as error:
            raise DataSourceError("A data file is missing a column") from error
        return sorted(offerings, key=lambda offering: offering.code)

    @staticmethod
    def filter_offerings(offerings: List[CourseOffering], keyword: str) -> List[CourseOffering]:
        """Keep courses whose code or name contains the keyword, ignoring case."""
        needle = " ".join(keyword.split()).lower()
        if not needle:
            return list(offerings)
        return [
            offering
            for offering in offerings
            if needle in offering.code.lower() or needle in offering.name.lower()
        ]

    @staticmethod
    def _build_offering(
        course_id: int, courses: Dict[int, Dict[str, str]], sections: List[Section]
    ) -> CourseOffering:
        if course_id not in courses:
            raise DataSourceError("Section refers to unknown course " + str(course_id))
        course = courses[course_id]
        return CourseOffering(
            course_id=course_id,
            code=to_required_text(course["code"], "course code"),
            name=to_required_text(course["name"], "course name"),
            credit_hours=to_int(course["credit_hours"], "credit_hours"),
            sections=tuple(sorted(sections, key=_section_sort_key)),
        )

    def _load_courses(self) -> Dict[int, Dict[str, str]]:
        return {
            to_int(row["course_id"], "course_id"): row
            for row in read_rows(self._data_dir, "courses.csv")
        }

    def _load_meetings(self) -> Dict[int, List[MeetingTime]]:
        meetings: Dict[int, List[MeetingTime]] = {}
        rows = read_rows(self._data_dir, "meeting_times.csv")
        for row in sorted(rows, key=lambda item: to_int(item["meeting_id"], "meeting_id")):
            section_id = to_int(row["section_id"], "section_id")
            meetings.setdefault(section_id, []).append(
                MeetingTime(
                    day=to_required_text(row["day_of_week"], "day_of_week"),
                    start_time=to_optional_text(row["start_time"]),
                    end_time=to_optional_text(row["end_time"]),
                )
            )
        return meetings

    def _load_sections(self, term_id: int) -> Dict[int, List[Section]]:
        meetings = self._load_meetings()
        sections: Dict[int, List[Section]] = {}
        for row in read_rows(self._data_dir, "sections.csv"):
            status = to_optional_text(row["status"])
            status = status.upper() if status else None
            if to_int(row["term_id"], "term_id") != term_id or status == CANCELLED_STATUS:
                continue
            section_id = to_int(row["section_id"], "section_id")
            sections.setdefault(to_int(row["course_id"], "course_id"), []).append(
                Section(
                    section_id=section_id,
                    section_number=to_required_text(row["section_number"], "section_number"),
                    max_capacity=to_optional_int(row["max_capacity"], "max_capacity"),
                    enrolled_count=to_optional_int(row["enrolled_count"], "enrolled_count"),
                    status=status,
                    meetings=tuple(meetings.get(section_id, [])),
                )
            )
        return sections


def _section_sort_key(section: Section) -> Tuple[int, str]:
    # Sort "2" before "10" by comparing length first.
    return len(section.section_number), section.section_number
