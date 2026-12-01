"""Tests for the course offerings page (FR-01, UC-01)."""
import hashlib
import os
import shutil
from typing import Dict

from app import create_app

SEED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"
)


def test_page_without_semester_prompts_to_select_one(client) -> None:
    # AC-01.4
    response = client.get("/courses")

    assert response.status_code == 200
    assert b"Select a semester" in response.data
    assert b"Fall 2026" in response.data  # semester dropdown is filled


def test_selected_semester_lists_its_courses_and_sections(client) -> None:
    # AC-01.1 and AC-01.2
    response = client.get("/courses?term_id=3")
    page = response.data.decode()

    assert response.status_code == 200
    assert "CSAI201" in page and "Data Structures" in page
    assert "SUN 09:00-10:30" in page
    assert "35 / 40" in page
    assert "CSAI301" not in page  # Spring 2027 only


def test_unrecorded_values_are_shown_as_not_available(client) -> None:
    # AC-01.2: section 105 has no capacity, section 106 has no meeting time.
    page = client.get("/courses?term_id=3").data.decode()

    assert "not available" in page


def test_keyword_filter_shows_only_matching_courses(client) -> None:
    # AC-01.3
    page = client.get("/courses?term_id=3&keyword=csai201").data.decode()

    assert "CSAI201" in page
    assert "CSAI203" not in page


def test_keyword_without_match_shows_no_matching_courses(client) -> None:
    # AC-01.3
    page = client.get("/courses?term_id=3&keyword=biology").data.decode()

    assert "No matching courses" in page


def test_invalid_keyword_shows_validation_message(client) -> None:
    # AC-01.5
    response = client.get("/courses?term_id=3&keyword=%3Cscript%3E")
    page = response.data.decode()

    assert response.status_code == 400
    assert "Search text can contain" in page
    assert "<script>" not in page


def test_too_long_keyword_shows_validation_message(client) -> None:
    response = client.get("/courses?term_id=3&keyword=" + "a" * 51)

    assert response.status_code == 400
    assert b"Search text can contain" in response.data


def test_keyword_ending_with_newline_is_rejected(client) -> None:
    response = client.get("/courses?term_id=3&keyword=abc%0A")

    assert response.status_code == 400
    assert b"Search text can contain" in response.data


def test_unknown_semester_asks_for_a_valid_one(client) -> None:
    # "%C2%B2" is the superscript two, a digit character that int() cannot read.
    for term_id in ("99", "abc", "%C2%B2", "-1"):
        response = client.get("/courses?term_id=" + term_id)

        assert response.status_code == 400
        assert b"Select a valid semester" in response.data


def test_semester_without_offerings_shows_notice(client) -> None:
    # AC-01.6
    page = client.get("/courses?term_id=5").data.decode()

    assert "No course offerings are recorded for Summer 2027" in page


def test_data_failure_shows_error_with_retry_and_no_data(tmp_path) -> None:
    # AC-01.6 / GR-1: an error is shown, never stale data.
    client = create_app({"TESTING": True, "DATA_DIR": str(tmp_path)}).test_client()

    response = client.get("/courses?term_id=3")
    page = response.data.decode()

    assert response.status_code == 500
    assert "could not be loaded" in page
    assert "Retry" in page
    assert "CSAI201" not in page


def test_data_file_with_missing_column_shows_error_page(tmp_path) -> None:
    data_dir = tmp_path / "data"
    shutil.copytree(SEED_DIR, str(data_dir))
    (data_dir / "courses.csv").write_text("course_id,code\n5,CSAI201\n", encoding="utf-8")
    client = create_app({"TESTING": True, "DATA_DIR": str(data_dir)}).test_client()

    response = client.get("/courses?term_id=3")

    assert response.status_code == 500
    assert b"Retry" in response.data


def test_capacity_and_enrollment_are_shown_independently(tmp_path) -> None:
    data_dir = tmp_path / "data"
    shutil.copytree(SEED_DIR, str(data_dir))
    (data_dir / "sections.csv").write_text(
        "section_id,course_id,term_id,section_number,max_capacity,enrolled_count,status\n"
        "101,5,3,1,40,,OPEN\n",
        encoding="utf-8",
    )
    client = create_app({"TESTING": True, "DATA_DIR": str(data_dir)}).test_client()

    page = client.get("/courses?term_id=3").data.decode()

    assert "not available / 40" in page


def file_hashes() -> Dict[str, str]:
    hashes = {}
    for name in sorted(os.listdir(SEED_DIR)):
        with open(os.path.join(SEED_DIR, name), "rb") as handle:
            hashes[name] = hashlib.sha256(handle.read()).hexdigest()
    return hashes


def test_viewing_offerings_does_not_change_data_files(client) -> None:
    # GR-3: FR-01 is read-only.
    before = file_hashes()

    client.get("/courses?term_id=3&keyword=data")

    assert file_hashes() == before
