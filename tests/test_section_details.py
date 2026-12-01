"""Tests for viewing course/section details (FR-06, UC-06)."""
import hashlib
import os
import shutil
from typing import Dict

import pytest

from app import create_app
from models.course_model import CourseModel
from models.csv_store import DataSourceError

SEED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"
)


@pytest.fixture
def model() -> CourseModel:
    return CourseModel(SEED_DIR)


def copy_seed_with(tmp_path, file_name: str, content: str) -> str:
    data_dir = tmp_path / "data"
    shutil.copytree(SEED_DIR, str(data_dir))
    (data_dir / file_name).write_text(content, encoding="utf-8")
    return str(data_dir)


# ---------- Model ----------

def test_details_belong_to_the_selected_section(model: CourseModel) -> None:
    # AC-06.1
    details = model.get_section_details(101)

    assert details is not None
    assert (details.code, details.name, details.credit_hours) == ("CSAI201", "Data Structures", 3)
    assert details.term_name == "Fall 2026"
    assert details.section.section_id == 101
    assert details.section.section_number == "1"
    assert (details.section.enrolled_count, details.section.max_capacity) == (35, 40)
    assert [(m.day, m.start_time, m.end_time) for m in details.section.meetings] == [
        ("SUN", "09:00", "10:30"),
        ("TUE", "09:00", "10:30"),
    ]


def test_prerequisites_are_listed_with_minimum_grade(model: CourseModel) -> None:
    details = model.get_section_details(201)  # CSAI202 needs CSAI201 (C) and MATH101 (D)

    assert [(p.code, p.name, p.min_grade) for p in details.prerequisites] == [
        ("CSAI201", "Data Structures", "C"),
        ("MATH101", "Calculus I", "D"),
    ]


def test_course_without_prerequisites_has_empty_list(model: CourseModel) -> None:
    assert model.get_section_details(109).prerequisites == ()  # PHYS101


def test_unrecorded_section_values_stay_empty(model: CourseModel) -> None:
    # AC-06.2
    assert model.get_section_details(105).section.max_capacity is None
    assert model.get_section_details(106).section.meetings[0].start_time is None


def test_unknown_section_returns_none(model: CourseModel) -> None:
    assert model.get_section_details(999) is None


def test_prerequisite_missing_from_catalog_is_kept_with_unknown_code(tmp_path) -> None:
    # GR-1: a broken prerequisite reference is shown as unknown, never dropped.
    data_dir = copy_seed_with(
        tmp_path, "prerequisites.csv", "course_id,prerequisite_course_id,min_grade\n5,77,\n"
    )

    prerequisites = CourseModel(data_dir).get_section_details(101).prerequisites

    assert [(p.course_id, p.code, p.name, p.min_grade) for p in prerequisites] == [
        (77, None, None, None)
    ]


def test_malformed_unrelated_section_row_does_not_break_other_sections(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path,
        "sections.csv",
        "section_id,course_id,term_id,section_number,max_capacity,enrolled_count,status\n"
        "bad,x,y,1,,,OPEN\n"
        "101,5,3,1,40,35,OPEN\n",
    )

    assert CourseModel(data_dir).get_section_details(101).code == "CSAI201"


def test_duplicate_prerequisite_rows_are_listed_once(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path,
        "prerequisites.csv",
        "course_id,prerequisite_course_id,min_grade\n5,4,C\n5,4,C\n",
    )

    prerequisites = CourseModel(data_dir).get_section_details(101).prerequisites

    assert [p.code for p in prerequisites] == ["CSAI102"]


def test_section_with_unknown_course_raises_data_source_error(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path,
        "sections.csv",
        "section_id,course_id,term_id,section_number,max_capacity,enrolled_count,status\n"
        "101,77,3,1,40,35,OPEN\n",
    )

    with pytest.raises(DataSourceError):
        CourseModel(data_dir).get_section_details(101)


def test_missing_prerequisite_file_raises_data_source_error(tmp_path) -> None:
    data_dir = tmp_path / "data"
    shutil.copytree(SEED_DIR, str(data_dir))
    os.remove(str(data_dir / "prerequisites.csv"))

    with pytest.raises(DataSourceError):
        CourseModel(str(data_dir)).get_section_details(101)


# ---------- Controller and view ----------

def test_details_page_shows_course_section_and_prerequisites(client) -> None:
    response = client.get("/sections/101")
    page = response.data.decode()

    assert response.status_code == 200
    for text in ("CSAI201", "Data Structures", "Fall 2026", "SUN 09:00-10:30",
                 "35 / 40", "OPEN", "CSAI102", "Object-Oriented Programming"):
        assert text in page


def test_details_page_marks_unrecorded_values(client) -> None:
    # AC-06.2
    assert "not available" in client.get("/sections/105").data.decode()
    assert "SUN (time not available)" in client.get("/sections/106").data.decode()


def test_course_without_prerequisites_says_none_recorded(client) -> None:
    page = client.get("/sections/109").data.decode()

    assert "No prerequisites are recorded for this course." in page


def test_cancelled_section_details_show_its_status(client) -> None:
    # Section 107 is hidden from FR-01 results, but its recorded details stay viewable.
    page = client.get("/sections/107").data.decode()

    assert "CSAI202" in page and "CANCELLED" in page


def test_unrecorded_minimum_grade_shows_not_available(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path, "prerequisites.csv", "course_id,prerequisite_course_id,min_grade\n5,4,\n"
    )
    client = create_app({"TESTING": True, "DATA_DIR": data_dir}).test_client()

    page = client.get("/sections/101").data.decode()

    assert "CSAI102" in page and "not available" in page


def test_invalid_keyword_is_dropped_from_back_link(client) -> None:
    page = client.get('/sections/101?term_id=3&keyword=%22%3E%3Cscript%3E').data.decode()

    assert 'href="/courses?term_id=3"' in page
    assert "<script>" not in page


def test_unknown_or_invalid_section_shows_error_with_link_back(client) -> None:
    for section_id in ("999", "abc", "%C2%B2", "0"):
        response = client.get("/sections/" + section_id)
        page = response.data.decode()

        assert response.status_code == 404
        assert "could not be found" in page
        assert 'href="/courses' in page


def test_back_link_returns_to_the_same_results(client) -> None:
    page = client.get("/sections/101?term_id=3&keyword=data").data.decode()

    assert 'href="/courses?term_id=3&amp;keyword=data"' in page


def test_offerings_page_links_each_section_to_its_details(client) -> None:
    page = client.get("/courses?term_id=3").data.decode()

    assert 'href="/sections/101?term_id=3' in page


def test_data_failure_shows_error_with_retry(tmp_path) -> None:
    client = create_app({"TESTING": True, "DATA_DIR": str(tmp_path)}).test_client()

    response = client.get("/sections/101")

    assert response.status_code == 500
    assert b"Retry" in response.data
    assert b"Data Structures" not in response.data


def file_hashes() -> Dict[str, str]:
    hashes = {}
    for name in sorted(os.listdir(SEED_DIR)):
        with open(os.path.join(SEED_DIR, name), "rb") as handle:
            hashes[name] = hashlib.sha256(handle.read()).hexdigest()
    return hashes


def test_viewing_details_does_not_change_data_files(client) -> None:
    # AC-06.3 / GR-3
    before = file_hashes()

    client.get("/sections/101")

    assert file_hashes() == before
