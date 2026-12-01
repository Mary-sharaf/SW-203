"""Unit tests for CourseModel (FR-01 View Course Offerings)."""
import os
import shutil
from typing import List

import pytest

from models.course_model import CourseModel, CourseOffering
from models.csv_store import DataSourceError

SEED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"
)


@pytest.fixture
def model() -> CourseModel:
    return CourseModel(SEED_DIR)


def codes(offerings: List[CourseOffering]) -> List[str]:
    return [offering.code for offering in offerings]


def test_list_terms_returns_all_terms_in_order(model: CourseModel) -> None:
    names = [term.name for term in model.list_terms()]

    assert names == ["Fall 2025", "Spring 2026", "Fall 2026", "Spring 2027", "Summer 2027"]


def test_offerings_are_limited_to_the_selected_term_and_sorted_by_code(
    model: CourseModel,
) -> None:
    # AC-01.1: Spring 2027 courses are not shown for Fall 2026, and the reverse.
    fall = codes(model.get_offerings(3))
    spring = codes(model.get_offerings(4))

    assert fall == ["CSAI102", "CSAI201", "CSAI203", "CSAI204", "ENGL101", "MATH102", "PHYS101"]
    assert spring == ["CSAI202", "CSAI203", "CSAI301"]


def test_cancelled_sections_are_not_offered(model: CourseModel) -> None:
    # Section 107 (CSAI202) is CANCELLED in Fall 2026.
    assert "CSAI202" not in codes(model.get_offerings(3))


def test_term_without_offerings_returns_empty_list(model: CourseModel) -> None:
    assert model.get_offerings(5) == []


def test_offering_shows_course_and_section_details(model: CourseModel) -> None:
    # AC-01.2: code, name, credit hours, and each section with times, capacity and status.
    data_structures = next(o for o in model.get_offerings(3) if o.code == "CSAI201")

    assert data_structures.name == "Data Structures"
    assert data_structures.credit_hours == 3
    assert [s.section_number for s in data_structures.sections] == ["1", "2"]
    first, second = data_structures.sections
    assert first.max_capacity == 40 and first.enrolled_count == 35 and first.status == "OPEN"
    assert second.status == "FULL"
    assert [(m.day, m.start_time, m.end_time) for m in first.meetings] == [
        ("SUN", "09:00", "10:30"),
        ("TUE", "09:00", "10:30"),
    ]


def test_unrecorded_values_stay_empty_instead_of_defaults(model: CourseModel) -> None:
    # GR-1: no default value is substituted for missing data.
    offerings = {o.code: o for o in model.get_offerings(3)}
    databases_section = offerings["CSAI204"].sections[0]
    english_meeting = offerings["ENGL101"].sections[0].meetings[0]

    assert databases_section.max_capacity is None
    assert databases_section.enrolled_count is None
    assert english_meeting.start_time is None and english_meeting.end_time is None


@pytest.mark.parametrize(
    "keyword, expected",
    [
        ("CSAI20", ["CSAI201", "CSAI203", "CSAI204"]),
        ("csai20", ["CSAI201", "CSAI203", "CSAI204"]),
        ("english", ["ENGL101"]),
        ("  Data  ", ["CSAI201", "CSAI204"]),
        ("", ["CSAI102", "CSAI201", "CSAI203", "CSAI204", "ENGL101", "MATH102", "PHYS101"]),
        ("zzz", []),
    ],
)
def test_filter_matches_code_or_name_case_insensitively(
    model: CourseModel, keyword: str, expected: List[str]
) -> None:
    # AC-01.3: partial, case-insensitive match on course code or name.
    filtered = CourseModel.filter_offerings(model.get_offerings(3), keyword)

    assert codes(filtered) == expected


def test_missing_data_file_raises_data_source_error(tmp_path) -> None:
    with pytest.raises(DataSourceError):
        CourseModel(str(tmp_path)).get_offerings(3)


def model_with_file(tmp_path, file_name: str, content: str) -> CourseModel:
    """Copy the seed data and replace one file, to test bad or unusual data."""
    data_dir = tmp_path / "data"
    shutil.copytree(SEED_DIR, str(data_dir))
    (data_dir / file_name).write_text(content, encoding="utf-8")
    return CourseModel(str(data_dir))


@pytest.mark.parametrize(
    "file_name, content",
    [
        # credit_hours is not a number
        ("courses.csv", "course_id,code,name,credit_hours\n5,CSAI201,Data Structures,three\n"),
        # the name and credit_hours columns are missing
        ("courses.csv", "course_id,code\n5,CSAI201\n"),
        # a short row leaves name and credit_hours empty
        ("courses.csv", "course_id,code,name,credit_hours\n5,CSAI201\n"),
        # a meeting row without a day
        (
            "meeting_times.csv",
            "meeting_id,section_id,day_of_week,start_time,end_time\n1,101,,09:00,10:30\n",
        ),
    ],
)
def test_malformed_data_raises_data_source_error(tmp_path, file_name: str, content: str) -> None:
    model = model_with_file(tmp_path, file_name, content)

    with pytest.raises(DataSourceError):
        model.get_offerings(3)


def test_cancelled_status_is_matched_in_any_letter_case(tmp_path) -> None:
    model = model_with_file(
        tmp_path,
        "sections.csv",
        "section_id,course_id,term_id,section_number,max_capacity,enrolled_count,status\n"
        "101,5,3,1,40,35,cancelled\n"
        "103,7,3,1,60,52,OPEN\n",
    )

    assert codes(model.get_offerings(3)) == ["CSAI203"]
