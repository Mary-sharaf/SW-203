"""Model for course offerings (FR-01): terms, courses, sections and meeting times."""
from dataclasses import dataclass, replace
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


@dataclass(frozen=True)
class CourseSummary:
    course_id: int
    code: str
    name: str
    credit_hours: int


@dataclass(frozen=True)
class PrerequisiteInfo:
    course_id: int
    code: Optional[str]  # None when the course is missing from the catalog
    name: Optional[str]
    min_grade: Optional[str]  # None when not recorded


@dataclass(frozen=True)
class SectionDetails:
    course_id: int
    code: str
    name: str
    credit_hours: int
    term_name: str
    section: Section
    prerequisites: Tuple[PrerequisiteInfo, ...]


class CourseModel:
    """Reads the catalog CSV files. It never changes them (SRS GR-3)."""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir

    def list_terms(self) -> List[Term]:
        rows = read_rows(self._data_dir, "terms.csv")
        try:
            # term_id breaks ties so terms with the same start date keep a fixed order.
            ordered = sorted(
                rows, key=lambda row: (row["start_date"], to_int(row["term_id"], "term_id"))
            )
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

    def list_courses(self) -> List[CourseSummary]:
        """Every course in the catalog, sorted by code."""
        try:
            summaries = [
                _build_summary(course_id, row) for course_id, row in self._load_courses().items()
            ]
        except KeyError as error:
            raise DataSourceError("courses.csv is missing a column") from error
        return sorted(summaries, key=lambda course: course.code)

    def find_course(self, code: str) -> Optional[CourseSummary]:
        """The catalog course with this code (any letter case), or None."""
        wanted = code.strip().upper()
        return next((c for c in self.list_courses() if c.code.upper() == wanted), None)

    def get_prerequisites(self, course_id: int) -> Tuple[PrerequisiteInfo, ...]:
        """Prerequisite rules of a course. Empty when none are recorded."""
        try:
            return self._load_prerequisites(course_id, self._load_courses())
        except KeyError as error:
            raise DataSourceError("A data file is missing a column") from error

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

    def get_section_details(self, section_id: int) -> Optional[SectionDetails]:
        """One section with its course, term and prerequisites (FR-06), or None if unknown."""
        try:
            # Compare the raw text first, so a malformed row for another section
            # does not stop this section's details from loading.
            wanted = str(section_id)
            row = next(
                (
                    item
                    for item in read_rows(self._data_dir, "sections.csv")
                    if (item["section_id"] or "").strip() == wanted
                ),
                None,
            )
            if row is None:
                return None
            return self._build_details(row)
        except KeyError as error:
            raise DataSourceError("A data file is missing a column") from error

    def _build_details(self, row: Dict[str, str]) -> SectionDetails:
        courses = self._load_courses()
        course_id = to_int(row["course_id"], "course_id")
        term_id = to_int(row["term_id"], "term_id")
        course = courses.get(course_id)
        term = next((t for t in self.list_terms() if t.term_id == term_id), None)
        if course is None or term is None:
            raise DataSourceError("Section refers to an unknown course or term")
        return SectionDetails(
            course_id=course_id,
            code=to_required_text(course["code"], "course code"),
            name=to_required_text(course["name"], "course name"),
            credit_hours=to_int(course["credit_hours"], "credit_hours"),
            term_name=term.name,
            section=_build_section(row, self._load_meetings()),
            prerequisites=self._load_prerequisites(course_id, courses),
        )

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
            if to_int(row["term_id"], "term_id") != term_id:
                continue
            section = _build_section(row, meetings)
            if section.status == CANCELLED_STATUS:
                continue
            sections.setdefault(to_int(row["course_id"], "course_id"), []).append(section)
        return sections

    def _load_prerequisites(
        self, course_id: int, courses: Dict[int, Dict[str, str]]
    ) -> Tuple[PrerequisiteInfo, ...]:
        prerequisites: Dict[int, PrerequisiteInfo] = {}
        for row in read_rows(self._data_dir, "prerequisites.csv"):
            if to_int(row["course_id"], "course_id") != course_id:
                continue
            required_id = to_int(row["prerequisite_course_id"], "prerequisite_course_id")
            required = courses.get(required_id)
            min_grade = to_optional_text(row["min_grade"])
            existing = prerequisites.get(required_id)
            if existing is not None:
                # A repeated row is listed once. If the repeats disagree on the minimum
                # grade, the rule is unclear, so its minimum grade is treated as unrecorded.
                if existing.min_grade != min_grade:
                    prerequisites[required_id] = replace(existing, min_grade=None)
                continue
            prerequisites[required_id] = PrerequisiteInfo(
                course_id=required_id,
                # A reference to a course missing from the catalog stays visible
                # with unknown code and name instead of being dropped (GR-1).
                code=to_required_text(required["code"], "course code") if required else None,
                name=to_required_text(required["name"], "course name") if required else None,
                min_grade=min_grade,
            )
        return tuple(
            sorted(prerequisites.values(), key=lambda p: (p.code is None, p.code or "", p.course_id))
        )


def _build_summary(course_id: int, row: Dict[str, str]) -> CourseSummary:
    return CourseSummary(
        course_id=course_id,
        code=to_required_text(row["code"], "course code"),
        name=to_required_text(row["name"], "course name"),
        credit_hours=to_int(row["credit_hours"], "credit_hours"),
    )


def _build_section(row: Dict[str, str], meetings: Dict[int, List[MeetingTime]]) -> Section:
    section_id = to_int(row["section_id"], "section_id")
    status = to_optional_text(row["status"])
    return Section(
        section_id=section_id,
        section_number=to_required_text(row["section_number"], "section_number"),
        max_capacity=to_optional_int(row["max_capacity"], "max_capacity"),
        enrolled_count=to_optional_int(row["enrolled_count"], "enrolled_count"),
        status=status.upper() if status else None,
        meetings=tuple(meetings.get(section_id, [])),
    )


def _section_sort_key(section: Section) -> Tuple[int, str]:
    # Sort "2" before "10" by comparing length first.
    return len(section.section_number), section.section_number
